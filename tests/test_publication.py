"""Exercise the actual secret scanner and Git range logic in a throwaway repo."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCAN = ["bash", str(ROOT / "scripts/check-publication.sh")]


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture(autouse=True)
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    scanner = ROOT / ".cache/gitleaks"
    if not scanner.is_file():
        pytest.skip("run scripts/install-git-guards.sh to install Gitleaks")
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    Path(".cache").mkdir()
    Path(".cache/gitleaks").symlink_to(scanner)
    shutil.copy(ROOT / ".gitleaks.toml", ".")

    git("init", "-q", "-b", "main")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    git("config", "commit.gpgsign", "false")
    git("config", "core.hooksPath", str(tmp_path / "no-hooks"))
    git("commit", "--allow-empty", "-qm", "Base")


def test_ignore_file_blocks_even_clean_changes() -> None:
    Path("note").write_text("safe\n")
    git("add", "note")
    Path(".gitleaksignore").write_text("# no suppressions\n")
    assert subprocess.run([*SCAN, "staged"]).returncode != 0
    git("add", ".gitleaksignore")
    assert subprocess.run([*SCAN, "staged"]).returncode != 0
    git("commit", "-qm", "Add ignore file")
    assert subprocess.run([*SCAN, "range", "HEAD^", "HEAD"]).returncode != 0
    git("rm", ".gitleaksignore")
    git("commit", "-qm", "Remove ignore file")
    assert subprocess.run([*SCAN, "range", "HEAD~2", "HEAD"]).returncode != 0


def test_private_address_exceptions_are_scoped() -> None:
    dataset = Path("data/seed/varied/v03/test.jsonl")
    dataset.parent.mkdir(parents=True)
    kind_ip = "10.244." + "0.2"
    version = "10.3." + "9.90"
    dataset.write_text(f'{{"ip":"{kind_ip}"}}\n')
    Path("uv.lock").write_text(f'version = "{version}"\n')
    git("add", str(dataset), "uv.lock")
    subprocess.run([*SCAN, "staged"], check=True)
    git("commit", "-qm", "Public data and package metadata")
    subprocess.run([*SCAN, "range", "HEAD^", "HEAD"], check=True)
    for path, value in [
        (dataset, f'{{"pod":"{kind_ip}","other":"{version}"}}'),
        (Path("uv.lock"), kind_ip),
        (Path("note"), kind_ip),
    ]:
        path.write_text(value)
        git("add", str(path))
        assert subprocess.run([*SCAN, "staged"]).returncode != 0
        git("restore", "--staged", str(path))


def test_publication_guards() -> None:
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
