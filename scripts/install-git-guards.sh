#!/usr/bin/env bash
set -euo pipefail
hooks=$(git rev-parse --path-format=absolute --git-common-dir)/hooks
if [[ "$(git rev-parse --path-format=absolute --git-path hooks)" != "$hooks" ]]; then
    echo "Custom hooks directory detected. Preserve it and review installation." >&2
    exit 1
fi
bash scripts/install-gitleaks.sh
if [[ ! -x "$hooks/pre-commit" ]]; then
    uv run --locked pre-commit install
elif ! grep -q 'pre-commit.com' "$hooks/pre-commit"; then
    echo "Existing pre-commit hook needs manual integration." >&2
    exit 1
fi
if [[ ! -e "$hooks/pre-push" ]]; then
    cp -n scripts/pre-push "$hooks/pre-push"
fi
cmp scripts/pre-push "$hooks/pre-push"
chmod +x "$hooks/pre-push"
