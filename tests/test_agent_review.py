"""Run the approval and refresh steps with an isolated GitHub CLI fixture."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/agent-review.yml"
CONFIG = yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)
REFRESH = yaml.load(
    WORKFLOW.with_name("refresh-agent-review.yml").read_text(), Loader=yaml.BaseLoader
)
REFRESH_JOB = REFRESH["jobs"]["refresh-agent-review"]
POLICY = CONFIG["jobs"]["agent-review"]["steps"][0]["run"]
CODEX, CLAUDE, OWNER = 376109924, 376110004, 1
HEAD = "a" * 40
REPO = "rbentaarit/kubelm"


def test_only_pull_request_reports_the_required_check() -> None:
    triggers = CONFIG["on"]
    assert set(triggers) == {"pull_request"}
    assert {"opened", "reopened", "synchronize"} <= set(triggers["pull_request"]["types"])
    assert CONFIG["permissions"] == {"pull-requests": "read"}
    assert "concurrency" not in CONFIG
    assert set(REFRESH["on"]["pull_request_review"]["types"]) == {"submitted", "dismissed"}
    assert set(REFRESH["jobs"]) == {"refresh-agent-review"}
    assert REFRESH["permissions"] == {"actions": "write"}
    assert REFRESH_JOB["concurrency"]["cancel-in-progress"] == "false"
    assert len(REFRESH_JOB["steps"]) == 1


def vote(who: int, state: str = "APPROVED", sha: str = HEAD) -> dict:
    return {"user": {"id": who}, "state": state, "commit_id": sha}


@pytest.mark.parametrize(
    ("author", "branch", "pages", "allowed"),
    [
        (CODEX, "agents/codex/a", [[vote(CLAUDE)]], True),
        (CLAUDE, "agents/claude/a", [[vote(CODEX)]], True),
        (CODEX, "unprefixed", [[]], False),
        (CLAUDE, "unprefixed", [[vote(CLAUDE), vote(OWNER)]], False),
        (CODEX, "topic", [[vote(CODEX), vote(OWNER)]], False),
        (CLAUDE, "topic", [[vote(CODEX, sha="b" * 40)]], False),
        (CODEX, "topic", [[vote(CLAUDE, "COMMENTED"), vote(CLAUDE, "PENDING")]], False),
        (CODEX, "topic", [[vote(CLAUDE)], [vote(CLAUDE, "DISMISSED")]], False),
        (CLAUDE, "topic", [[vote(CODEX)], [vote(CODEX, "CHANGES_REQUESTED")]], False),
        (CODEX, "topic", [[vote(CLAUDE, "CHANGES_REQUESTED")], [vote(CLAUDE)]], True),
        (CLAUDE, "topic", [[vote(CODEX), vote(CODEX, "COMMENTED")]], True),
        (CLAUDE, "agents/codex/a", [[vote(CODEX)]], False),
        (OWNER, "agents/claude/a", [[vote(CODEX)]], False),
        (OWNER, "contribution", [[]], True),
        (CODEX, "topic", None, False),
    ],
)
def test_review(
    tmp_path: Path, author: int, branch: str, pages: list | None, allowed: bool
) -> None:
    event = tmp_path / "event"
    pr = {"number": 7, "user": {"id": author}, "head": {"ref": branch, "sha": HEAD}}
    event.write_text(json.dumps({"pull_request": pr}))
    gh = tmp_path / "gh"
    gh.write_text(
        "#!/bin/sh\n"
        'test "$*" = "api --paginate --slurp repos/rbentaarit/kubelm/pulls/7/reviews?per_page=100"'
        " || exit 2\n" + ("exit 1\n" if pages is None else f"echo '{json.dumps(pages)}'\n")
    )
    gh.chmod(0o700)
    result = subprocess.run(
        [sys.executable, "-I", "-c", POLICY],
        env={
            "PATH": str(tmp_path),
            "GITHUB_REPOSITORY": REPO,
            "GITHUB_EVENT_PATH": str(event),
        },
        capture_output=True,
        text=True,
    )
    assert (result.returncode == 0) == allowed, result.stderr
    if not allowed and pages is not None:
        assert "Waiting for" in result.stderr or "agent branch" in result.stderr


@pytest.mark.parametrize("ready", [True, False])
def test_refresh_waits_for_the_latest_matching_run(tmp_path: Path, ready: bool) -> None:
    event = tmp_path / "event"
    event.write_text(json.dumps({"pull_request": {"number": 7, "head": {"sha": HEAD}}}))
    run = {
        "id": 2,
        "event": "pull_request",
        "path": ".github/workflows/agent-review.yml",
        "head_sha": HEAD,
        "head_repository": {"full_name": REPO},
        "pull_requests": [{"number": 7}],
        "status": "completed",
    }
    unrelated = [
        dict(run, id=3, path=".github/workflows/ci.yml"),
        dict(run, id=4, head_sha="b" * 40),
        dict(run, id=5, event="pull_request_review"),
        dict(run, id=6, pull_requests=[{"number": 8}]),
        dict(run, id=7, head_repository={"full_name": "fork/kubelm"}),
    ]
    # The original check may still be running when the approval arrives.
    first = [{"workflow_runs": [dict(run, id=1), dict(run, status="in_progress")]}]
    later = [{"workflow_runs": unrelated}, {"workflow_runs": [run] if ready else []}]
    gh = tmp_path / "gh"
    gh.write_text(
        "#!/bin/sh\n"
        'echo "$*" >> calls\n'
        'if [ "$2" = "--method" ]; then exit 0; fi\n'
        f"if [ -f seen ]; then echo '{json.dumps(later)}'; "
        f"else : > seen; echo '{json.dumps(first)}'; fi\n"
    )
    gh.chmod(0o700)
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            "import time; time.sleep = lambda _: None\n" + REFRESH_JOB["steps"][0]["run"],
        ],
        cwd=tmp_path,
        env={"PATH": str(tmp_path), "GITHUB_REPOSITORY": REPO, "GITHUB_EVENT_PATH": str(event)},
        capture_output=True,
        text=True,
    )
    calls = (tmp_path / "calls").read_text().splitlines()
    runs = f"repos/{REPO}/actions/runs"
    query = f"api --paginate --slurp {runs}?event=pull_request&head_sha={HEAD}&per_page=100"
    if ready:
        assert result.returncode == 0, result.stderr
        assert calls == [query, query, f"api --method POST {runs}/2/rerun"]
    else:
        assert result.returncode != 0 and "No completed agent-review" in result.stderr
        assert len(calls) > 1 and set(calls) == {query}
