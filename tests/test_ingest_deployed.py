"""Tests for data/seed/ingest_deployed.py — the Phase 7 deployment-feedback
intake (deployed-agent trajectory JSONL -> FORMAT.md training records +
scenario stubs)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
# data/ is a namespace package, deliberately not installed (pyproject
# packages = ["eval"]); the scripts run as `python -m data.seed.<name>`
# from the repo root, so tests import them the same way.
sys.path.insert(0, str(REPO_ROOT))

from data.seed import convert, ingest_deployed  # noqa: E402
from eval.runner.loop import DEFAULT_SYSTEM_PROMPT  # noqa: E402
from eval.scenarios.spec import load_scenario  # noqa: E402

RUN_ID = "11111111-2222-3333-4444-555555555555"
GOAL = "Why is deployment web not available in namespace shop?"
CONCLUSION = "Root cause: the image nginx:does-not-exist cannot be pulled (ImagePullBackOff)."


def _events(
    *, with_prompt: bool = True, k8sgpt_version: str = "9.9.9-test"
) -> list[dict[str, Any]]:
    meta: dict[str, Any] = {
        "kind": "meta",
        "ts": "2026-06-11T00:00:00.000+00:00",
        "schema_version": 1,
        "run_id": RUN_ID,
        "model": "kubelm-edge",
        "scenario_id": "",
        "goal": GOAL,
        "k8sgpt_version": k8sgpt_version,
        "mcp_protocol_version": "2025-03-26",
    }
    if with_prompt:
        meta.update(
            system_prompt="the prompt the pod actually served",
            backend={"base_url": "http://kubelm:8080/v1", "model": "kubelm-edge"},
            max_steps=16,
        )
    return [
        meta,
        {
            "kind": "assistant",
            "step": 0,
            "ts": "2026-06-11T00:00:01.000+00:00",
            "latency_ms": 100.0,
            "text": "",
            "tool_calls": [
                {
                    "id": "call_1",
                    "name": "list-resources",
                    "arguments": {"resourceType": "pods", "namespace": "shop"},
                }
            ],
        },
        {
            "kind": "tool_result",
            "step": 1,
            "ts": "2026-06-11T00:00:02.000+00:00",
            "latency_ms": 50.0,
            "tool_call_id": "call_1",
            "name": "list-resources",
            "content": "web-abc 0/1 ImagePullBackOff: image nginx:does-not-exist not found",
            "is_error": False,
        },
        {
            "kind": "assistant",
            "step": 2,
            "ts": "2026-06-11T00:00:03.000+00:00",
            "latency_ms": 80.0,
            "text": CONCLUSION,
            "tool_calls": [],
        },
        {
            "kind": "end",
            "ts": "2026-06-11T00:00:04.000+00:00",
            "status": "complete",
            "message": None,
            "steps": 3,
        },
    ]


def _write(path: Path, events: list[dict[str, Any]]) -> Path:
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")
    return path


def test_record_shape_and_provenance(tmp_path: Path) -> None:
    rec = ingest_deployed.ingest_one(_write(tmp_path / "t.jsonl", _events()))

    assert rec is not None
    assert rec["schema_version"] == convert.SCHEMA_VERSION
    assert rec["trajectory_id"] == RUN_ID
    assert rec["scenario_id"] is None
    assert rec["scenario_source_path"] is None
    prov = rec["provenance"]
    assert prov["source"] == "deployed_agent"
    assert prov["source_run_id"] == RUN_ID
    assert prov["source_bench_id"] is None
    assert prov["generator_model"] == "kubelm-edge"
    assert prov["generator_backend"] == "http://kubelm:8080/v1"
    assert prov["review_status"] == "unreviewed"

    # meta carried the served prompt — it must win over DEFAULT_SYSTEM_PROMPT
    assert rec["system_prompt"] == "the prompt the pod actually served"
    roles = [m["role"] for m in rec["messages"]]
    assert roles == ["system", "user", "assistant", "tool", "assistant"]
    assert rec["messages"][0]["content"] == rec["system_prompt"]
    assert rec["messages"][1]["content"] == GOAL
    # tool_call arguments are JSON-encoded strings on the wire shape
    args = rec["messages"][2]["tool_calls"][0]["function"]["arguments"]
    assert json.loads(args) == {"resourceType": "pods", "namespace": "shop"}
    assert rec["messages"][-1]["content"] == CONCLUSION


def test_quality_scored_without_tools_cache(tmp_path: Path) -> None:
    rec = ingest_deployed.ingest_one(_write(tmp_path / "t.jsonl", _events()))

    assert rec is not None
    q = rec["quality"]
    # scenario-independent metrics are scored...
    assert q["termination_label"] == "complete"
    assert isinstance(q["grounding_v2_has_fabrication"], bool)
    assert isinstance(q["grounding_v2_fabrications"], int)
    assert q["step_count"] == 2
    assert q["model_latency_ms"] == 180.0
    # ...scenario-dependent and schema-dependent ones are null
    assert q["reference_calls_passed"] is None
    assert q["conclusion_rubric_passed"] is None
    assert q["schema_passed"] is None
    assert q["schema_name_halluc"] is None
    assert rec["tools"] is None
    assert q["tools_cache_status"].startswith("missing")


def test_schema_scored_with_tools_cache(tmp_path: Path, monkeypatch: Any) -> None:
    tools_dir = tmp_path / "data" / "seed" / "tools"
    tools_dir.mkdir(parents=True)
    (tools_dir / "9.9.9-test.json").write_text(
        json.dumps(
            [
                {
                    "name": "list-resources",
                    "description": "List resources of a type.",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "resourceType": {"type": "string"},
                            "namespace": {"type": "string"},
                        },
                        "required": ["resourceType"],
                    },
                }
            ]
        )
    )
    monkeypatch.setattr(convert, "REPO_ROOT", tmp_path)

    rec = ingest_deployed.ingest_one(_write(tmp_path / "t.jsonl", _events()))

    assert rec is not None
    assert rec["tools"] is not None
    q = rec["quality"]
    assert q["tools_cache_status"] == "loaded"
    assert q["schema_passed"] is True
    assert q["schema_name_halluc"] == 0
    assert q["schema_arg_halluc"] == 0


def test_default_prompt_fallback_for_old_agents(tmp_path: Path) -> None:
    rec = ingest_deployed.ingest_one(_write(tmp_path / "t.jsonl", _events(with_prompt=False)))

    assert rec is not None
    assert rec["system_prompt"] == DEFAULT_SYSTEM_PROMPT
    assert rec["messages"][0]["content"] == DEFAULT_SYSTEM_PROMPT


def test_malformed_trajectory_is_skipped(tmp_path: Path) -> None:
    no_meta = _events()[1:]
    assert ingest_deployed.ingest_one(_write(tmp_path / "t.jsonl", no_meta)) is None

    empty_goal = _events()
    empty_goal[0]["goal"] = "  "
    assert ingest_deployed.ingest_one(_write(tmp_path / "t2.jsonl", empty_goal)) is None


def test_scenario_stub_parses_and_carries_observed_calls(tmp_path: Path) -> None:
    events = _events()
    path = _write(tmp_path / "t.jsonl", events)
    rec = ingest_deployed.ingest_one(path)
    assert rec is not None

    stub = ingest_deployed.scenario_stub(rec, events)
    stub_path = tmp_path / "stub.yaml"
    stub_path.write_text(stub, encoding="utf-8")

    scenario = load_scenario(stub_path)
    assert scenario.goal.strip() == GOAL
    # singular and plural resourceType forms both present
    matches = [
        (c.name, (c.args_match or {}).get("resourceType"))
        for c in scenario.expected.reference_calls.any_of
    ]
    assert ("list-resources", "pod") in matches
    assert ("list-resources", "pods") in matches
    # the human-authoring TODOs survive parsing
    assert "TODO" in stub
    # the deployed conclusion is quoted for rubric authoring
    assert "ImagePullBackOff" in stub


def test_stub_excludes_errored_calls(tmp_path: Path) -> None:
    events = _events()
    events[1]["tool_calls"].append(
        {"id": "call_bad", "name": "get-pod", "arguments": {"name": "web-abc"}}
    )
    events.insert(
        3,
        {
            "kind": "tool_result",
            "step": 2,
            "ts": "2026-06-11T00:00:02.500+00:00",
            "latency_ms": 10.0,
            "tool_call_id": "call_bad",
            "name": "get-pod",
            "content": "unknown tool: get-pod",
            "is_error": True,
        },
    )
    path = _write(tmp_path / "t.jsonl", events)
    rec = ingest_deployed.ingest_one(path)
    assert rec is not None

    stub = ingest_deployed.scenario_stub(rec, events)
    assert "get-pod" not in stub


def test_main_ingests_directory_and_writes_stubs(
    tmp_path: Path, monkeypatch: Any, capsys: Any
) -> None:
    traj_dir = tmp_path / "harvested"
    traj_dir.mkdir()
    _write(traj_dir / "a.jsonl", _events())
    second = _events()
    second[0]["run_id"] = "22222222-2222-3333-4444-555555555555"
    _write(traj_dir / "b.jsonl", second)

    out = tmp_path / "out" / "deployed.jsonl"
    stubs_dir = tmp_path / "stubs"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "ingest_deployed",
            "--trajectories",
            str(traj_dir),
            "--out",
            str(out),
            "--scenario-stubs-dir",
            str(stubs_dir),
        ],
    )

    assert ingest_deployed.main() == 0
    records = [json.loads(line) for line in out.read_text().splitlines()]
    assert len(records) == 2
    assert {r["trajectory_id"] for r in records} == {RUN_ID, "22222222-2222-3333-4444-555555555555"}
    assert len(list(stubs_dir.glob("*-stub.yaml"))) == 2
    assert "Wrote 2 record(s)" in capsys.readouterr().out
