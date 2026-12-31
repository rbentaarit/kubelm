from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from eval.scenarios.cluster import (
    CommandError,
    helm_install,
    helm_repo_add,
    k8sgpt_mcp_server,
    kind_create_cluster,
    kind_delete_cluster,
    kind_list_clusters,
    kubectl_apply,
    kubectl_apply_file,
    kubectl_delete_namespace,
    kubectl_get,
    kubectl_taint_nodes,
    wait_for_status,
)


class _FakeRun:
    """Replaces subprocess.run for tests; records calls, returns scripted output."""

    def __init__(
        self,
        responses: list[tuple[int, str, str]] | None = None,
        *,
        responder: Callable[[list[str]], tuple[int, str, str]] | None = None,
    ) -> None:
        self._responses = list(responses or [])
        self._responder = responder
        self.calls: list[dict[str, Any]] = []

    def __call__(self, cmd, **kwargs) -> subprocess.CompletedProcess[str]:  # noqa: ARG002
        self.calls.append(
            {
                "cmd": cmd,
                "env": kwargs.get("env"),
                "input": kwargs.get("input"),
                "timeout": kwargs.get("timeout"),
            }
        )
        if self._responder is not None:
            rc, stdout, stderr = self._responder(cmd)
        elif self._responses:
            rc, stdout, stderr = self._responses.pop(0)
        else:
            rc, stdout, stderr = 0, "", ""
        return subprocess.CompletedProcess(cmd, rc, stdout, stderr)


@pytest.fixture
def fake_run(monkeypatch: pytest.MonkeyPatch) -> _FakeRun:
    fake = _FakeRun()
    monkeypatch.setattr(subprocess, "run", fake)
    return fake


# ---------- kind ----------


def test_kind_create_cluster_constructs_command(fake_run: _FakeRun, tmp_path: Path) -> None:
    kc_path = tmp_path / "kc"
    kc = kind_create_cluster("kubelm-x", kubeconfig_path=kc_path, image="kindest/node:v1")

    cmd = fake_run.calls[0]["cmd"]
    assert cmd[:3] == ["kind", "create", "cluster"]
    assert "--name" in cmd and "kubelm-x" in cmd
    assert "--kubeconfig" in cmd and str(kc_path) in cmd
    assert "--image" in cmd and "kindest/node:v1" in cmd
    assert "--wait" in cmd  # block until node Ready (sheds not-ready taint)
    assert kc.name == "kubelm-x"
    assert kc.kubeconfig_path == kc_path


def test_kind_create_cluster_omits_image_when_none(fake_run: _FakeRun, tmp_path: Path) -> None:
    kind_create_cluster("foo", kubeconfig_path=tmp_path / "kc")
    assert "--image" not in fake_run.calls[0]["cmd"]


def test_kind_create_cluster_raises_command_error_on_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(subprocess, "run", _FakeRun([(1, "", "boom")]))
    with pytest.raises(CommandError) as excinfo:
        kind_create_cluster("foo", kubeconfig_path=tmp_path / "kc")
    assert "boom" in str(excinfo.value)
    assert excinfo.value.returncode == 1


def test_kind_delete_cluster(fake_run: _FakeRun) -> None:
    kind_delete_cluster("kubelm-x")
    assert fake_run.calls[0]["cmd"] == ["kind", "delete", "cluster", "--name", "kubelm-x"]


def test_kind_list_clusters_parses_lines(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(subprocess, "run", _FakeRun([(0, "alpha\nbeta\n\n", "")]))
    assert kind_list_clusters() == ["alpha", "beta"]


# ---------- kubectl ----------


def test_kubectl_apply_pipes_manifest_to_stdin(fake_run: _FakeRun, tmp_path: Path) -> None:
    kubectl_apply("kind: Pod\n", kubeconfig_path=tmp_path / "kc")
    call = fake_run.calls[0]
    assert call["cmd"][:5] == ["kubectl", "--kubeconfig", str(tmp_path / "kc"), "apply", "-f"]
    assert call["cmd"][5] == "-"
    assert call["input"] == "kind: Pod\n"


def test_kubectl_apply_retries_on_default_sa_not_found(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The namespace default SA race: kubelet can take ~1s to create it."""
    seq: list[tuple[int, str, str]] = [
        (1, "namespace/x created\n", 'serviceaccount "default" not found'),
        (1, "namespace/x created\n", 'serviceaccount "default" not found'),
        (0, "pod/p created\n", ""),
    ]
    monkeypatch.setattr(subprocess, "run", _FakeRun(responder=lambda _cmd: seq.pop(0)))
    sleeps: list[float] = []
    monkeypatch.setattr("eval.scenarios.cluster.time.sleep", lambda s: sleeps.append(s))

    kubectl_apply("kind: Pod\n", kubeconfig_path=tmp_path / "kc")
    assert seq == []  # consumed all three responses
    assert len(sleeps) == 2  # slept between the three attempts


def test_kubectl_apply_does_not_retry_on_real_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(subprocess, "run", _FakeRun([(1, "", "syntax error: unknown field")]))
    with pytest.raises(CommandError):
        kubectl_apply("garbage", kubeconfig_path=tmp_path / "kc")


def test_kubectl_apply_gives_up_after_retries(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        subprocess,
        "run",
        _FakeRun(responder=lambda _cmd: (1, "", 'serviceaccount "default" not found')),
    )
    monkeypatch.setattr("eval.scenarios.cluster.time.sleep", lambda _s: None)
    with pytest.raises(CommandError):
        kubectl_apply("kind: Pod\n", kubeconfig_path=tmp_path / "kc", retries=3)


def test_kubectl_apply_file_passes_path(fake_run: _FakeRun, tmp_path: Path) -> None:
    f = tmp_path / "m.yaml"
    f.write_text("kind: Pod\n")
    kubectl_apply_file(f, kubeconfig_path=tmp_path / "kc")
    cmd = fake_run.calls[0]["cmd"]
    assert cmd[-2:] == ["-f", str(f)]


def test_kubectl_get_returns_parsed_json(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    body = {"status": {"phase": "Running"}}
    monkeypatch.setattr(subprocess, "run", _FakeRun([(0, json.dumps(body), "")]))
    obj = kubectl_get("Pod", "p", "ns", kubeconfig_path=tmp_path / "kc")
    assert obj == body


def test_kubectl_delete_namespace_uses_ignore_not_found(fake_run: _FakeRun, tmp_path: Path) -> None:
    kubectl_delete_namespace("scenario-x", kubeconfig_path=tmp_path / "kc")
    cmd = fake_run.calls[0]["cmd"]
    assert "delete" in cmd and "namespace" in cmd and "scenario-x" in cmd
    assert "--ignore-not-found" in cmd


# ---------- wait_for_status ----------


class _Clock:
    """Deterministic clock that advances `step` per `now()` call."""

    def __init__(self, step: float = 1.0) -> None:
        self.t = 0.0
        self.step = step
        self.sleeps: list[float] = []

    def now(self) -> float:
        self.t += self.step
        return self.t

    def sleep(self, s: float) -> None:
        self.sleeps.append(s)


def test_wait_for_status_returns_when_phase_matches(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    states = [
        json.dumps({"status": {"phase": "Pending"}}),
        json.dumps({"status": {"phase": "Pending"}}),
        json.dumps({"status": {"phase": "Running"}}),
    ]
    monkeypatch.setattr(subprocess, "run", _FakeRun(responder=lambda _cmd: (0, states.pop(0), "")))
    clock = _Clock(step=1.0)
    wait_for_status(
        kind="Pod",
        name="p",
        namespace="ns",
        kubeconfig_path=tmp_path / "kc",
        phase="Running",
        timeout_seconds=10,
        sleep=clock.sleep,
        now=clock.now,
    )
    assert states == []  # consumed all three responses
    assert clock.sleeps  # slept between attempts


def test_wait_for_status_matches_container_reason(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    body = {
        "status": {
            "phase": "Running",
            "containerStatuses": [{"state": {"waiting": {"reason": "CrashLoopBackOff"}}}],
        }
    }
    monkeypatch.setattr(subprocess, "run", _FakeRun([(0, json.dumps(body), "")]))
    clock = _Clock()
    wait_for_status(
        kind="Pod",
        name="p",
        namespace="ns",
        kubeconfig_path=tmp_path / "kc",
        reason="CrashLoopBackOff",
        timeout_seconds=10,
        sleep=clock.sleep,
        now=clock.now,
    )


def test_wait_for_status_matches_condition_only_when_true(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    body_false = {"status": {"conditions": [{"type": "Available", "status": "False"}]}}
    body_true = {"status": {"conditions": [{"type": "Available", "status": "True"}]}}
    seq = [json.dumps(body_false), json.dumps(body_true)]
    monkeypatch.setattr(subprocess, "run", _FakeRun(responder=lambda _cmd: (0, seq.pop(0), "")))
    clock = _Clock()
    wait_for_status(
        kind="Deployment",
        name="d",
        namespace="ns",
        kubeconfig_path=tmp_path / "kc",
        condition="Available",
        timeout_seconds=10,
        sleep=clock.sleep,
        now=clock.now,
    )
    assert seq == []


def test_wait_for_status_matches_message_contains_in_condition(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Mirrors the pod-insufficient-cpu race: the scheduler first writes a
    # stale not-ready-taint verdict into the PodScheduled condition, then
    # re-evaluates against the Ready node and writes "Insufficient cpu".
    # message_contains must skip the stale message and match the second.
    stale = {
        "status": {
            "conditions": [
                {
                    "type": "PodScheduled",
                    "status": "False",
                    "message": "0/1 nodes are available: 1 node(s) had untolerated "
                    "taint {node.kubernetes.io/not-ready: }.",
                }
            ]
        }
    }
    ready = {
        "status": {
            "conditions": [
                {
                    "type": "PodScheduled",
                    "status": "False",
                    "message": "0/1 nodes are available: 1 Insufficient cpu.",
                }
            ]
        }
    }
    seq = [json.dumps(stale), json.dumps(ready)]
    monkeypatch.setattr(subprocess, "run", _FakeRun(responder=lambda _cmd: (0, seq.pop(0), "")))
    clock = _Clock()
    wait_for_status(
        kind="Pod",
        name="heavy-pod",
        namespace="ns",
        kubeconfig_path=tmp_path / "kc",
        message_contains="Insufficient cpu",
        timeout_seconds=10,
        sleep=clock.sleep,
        now=clock.now,
    )
    assert seq == []


def test_wait_for_status_times_out(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    body = json.dumps({"status": {"phase": "Pending"}})
    monkeypatch.setattr(subprocess, "run", _FakeRun(responder=lambda _cmd: (0, body, "")))
    clock = _Clock(step=2.0)  # advance 2s per now() call
    with pytest.raises(TimeoutError, match="timed out"):
        wait_for_status(
            kind="Pod",
            name="p",
            namespace="ns",
            kubeconfig_path=tmp_path / "kc",
            phase="Running",
            timeout_seconds=4,
            sleep=clock.sleep,
            now=clock.now,
        )


def test_wait_for_status_retries_on_kubectl_get_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    body = json.dumps({"status": {"phase": "Running"}})
    seq: list[tuple[int, str, str]] = [
        (1, "", "not found yet"),
        (0, body, ""),
    ]
    monkeypatch.setattr(subprocess, "run", _FakeRun(responder=lambda _cmd: seq.pop(0)))
    clock = _Clock()
    wait_for_status(
        kind="Pod",
        name="p",
        namespace="ns",
        kubeconfig_path=tmp_path / "kc",
        phase="Running",
        timeout_seconds=10,
        sleep=clock.sleep,
        now=clock.now,
    )


def test_wait_for_status_requires_at_least_one_predicate(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="at least one"):
        wait_for_status(
            kind="Pod",
            name="p",
            namespace="ns",
            kubeconfig_path=tmp_path / "kc",
            timeout_seconds=10,
        )


# ---------- helm ----------


def test_helm_repo_add_runs_add_then_update(fake_run: _FakeRun, tmp_path: Path) -> None:
    helm_repo_add("argo", "https://argoproj.github.io/argo-helm", helm_home=tmp_path / "helm")
    assert [c["cmd"][:3] for c in fake_run.calls] == [
        ["helm", "repo", "add"],
        ["helm", "repo", "update"],
    ]


def test_helm_install_uses_per_run_env(fake_run: _FakeRun, tmp_path: Path) -> None:
    helm_home = tmp_path / "helm"
    helm_install(
        name="argocd",
        chart="argo/argo-cd",
        namespace="argocd",
        kubeconfig_path=tmp_path / "kc",
        helm_home=helm_home,
        version="7.6.12",
    )
    cmd = fake_run.calls[0]["cmd"]
    env = fake_run.calls[0]["env"]
    assert cmd[:4] == ["helm", "install", "argocd", "argo/argo-cd"]
    assert "--namespace" in cmd and "argocd" in cmd
    assert "--create-namespace" in cmd
    assert "--version" in cmd and "7.6.12" in cmd
    assert env["HELM_CACHE_HOME"] == str(helm_home / "cache")
    assert env["HELM_CONFIG_HOME"] == str(helm_home / "config")
    assert env["HELM_DATA_HOME"] == str(helm_home / "data")


def test_helm_install_omits_version_when_none(fake_run: _FakeRun, tmp_path: Path) -> None:
    helm_install(
        name="x",
        chart="r/c",
        namespace="ns",
        kubeconfig_path=tmp_path / "kc",
        helm_home=tmp_path / "helm",
    )
    assert "--version" not in fake_run.calls[0]["cmd"]


def test_kubectl_taint_nodes_targets_every_node(fake_run: _FakeRun, tmp_path: Path) -> None:
    kubectl_taint_nodes("example.com/dedicated:NoSchedule", kubeconfig_path=tmp_path / "kc")
    cmd = fake_run.calls[0]["cmd"]
    assert cmd[-5:] == [
        "taint",
        "nodes",
        "--all",
        "--overwrite",
        "example.com/dedicated:NoSchedule",
    ]


def test_k8sgpt_server_is_isolated_from_user_config(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    seen: dict[str, Any] = {}

    class _FakePopen:
        def __init__(self, cmd: list[str], *, env: dict[str, str], **_: Any) -> None:
            seen["env"] = env
            seen["config"] = Path(cmd[cmd.index("--config") + 1])
            seen["body"] = seen["config"].read_text()

        def terminate(self) -> None: ...

        def wait(self, timeout: float) -> int:  # noqa: ARG002
            return 0

    monkeypatch.setenv("OPENAI_API_KEY", "real-key")
    monkeypatch.setenv("K8SGPT_PASSWORD", "real-key")
    monkeypatch.setattr(subprocess, "Popen", _FakePopen)
    monkeypatch.setattr("eval.scenarios.cluster.wait_for_port", lambda _port: None)

    with k8sgpt_mcp_server(tmp_path / "kc"):
        pass

    assert "real-key" not in seen["env"].values()
    assert seen["env"]["KUBECONFIG"] == str(tmp_path / "kc")
    assert "baseurl: http://127.0.0.1:1/v1" in seen["body"]
    assert not seen["config"].exists()
