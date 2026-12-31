"""Run the exact read-only workflow step against GitHub review event fixtures."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/agent-review.yml"
CONFIG = yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)
POLICY = CONFIG["jobs"]["agent-review"]["steps"][0]["run"]
CODEX, CLAUDE, OWNER = 376109924, 376110004, 1
HEAD = "a" * 40


def test_review_rechecks_new_commits_and_withdrawn_approvals() -> None:
    triggers = CONFIG["on"]
    assert {"opened", "reopened", "synchronize"} <= set(triggers["pull_request"]["types"])
    assert {"submitted", "dismissed"} <= set(triggers["pull_request_review"]["types"])
    assert CONFIG["permissions"] == {"pull-requests": "read"}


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
            "GITHUB_REPOSITORY": "rbentaarit/kubelm",
            "GITHUB_EVENT_PATH": str(event),
        },
        capture_output=True,
        text=True,
    )
    assert (result.returncode == 0) == allowed, result.stderr
    if not allowed and pages is not None:
        assert "Waiting for" in result.stderr or "agent branch" in result.stderr
