"""Exercise the actual secret scanner and Git range logic in a throwaway repo."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCAN = ["bash", str(ROOT / "scripts/check-publication.sh")]


def test_publication_guards(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    scanner = ROOT / ".cache/gitleaks"
    if not scanner.is_file():
        pytest.skip("run scripts/install-git-guards.sh to install Gitleaks")
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    Path(".cache").mkdir()
    Path(".cache/gitleaks").symlink_to(scanner)
    shutil.copy(ROOT / ".gitleaks.toml", ".")

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], capture_output=True, text=True, check=True
        ).stdout.strip()

    git("init", "-q", "-b", "main")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    git("config", "commit.gpgsign", "false")
    git("config", "core.hooksPath", str(tmp_path / "no-hooks"))
    git("commit", "--allow-empty", "-qm", "Base")
    base = git("rev-parse", "HEAD")
    Path("note").write_text("safe\n")
    git("add", "note")
    subprocess.run([*SCAN, "staged"], check=True)
    git("commit", "-qm", "Safe")
    subprocess.run([*SCAN, "range", base, "HEAD"], check=True)

    marker = "/Users" + "/fixture/private"
    Path("note").write_text(marker)
    git("add", "note")
    Path("note").write_text("safe\n")
    result = subprocess.run([*SCAN, "staged"], capture_output=True, text=True)
    assert result.returncode != 0 and marker not in result.stdout + result.stderr
    git("commit", "-qm", "Unsafe addition")
    git("commit", "-qam", "Revert")
    assert subprocess.run([*SCAN, "range", base, "HEAD"]).returncode != 0
    Path(".env.production").write_text("harmless\n")
    git("add", "-f", ".env.production")
    assert subprocess.run([*SCAN, "staged"]).returncode != 0

    tip = git("rev-parse", "HEAD")
    ref = f"refs/heads/main {tip} refs/heads/main {base}\n"
    result = subprocess.run([*SCAN, "push"], input=ref, capture_output=True, text=True)
    assert result.returncode != 0 and "No main" in result.stderr
