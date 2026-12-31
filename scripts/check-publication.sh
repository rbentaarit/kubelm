#!/usr/bin/env bash
# Check the Git index or the complete outgoing history, including reverted additions.
set -euo pipefail

scan() {
    if [[ -e .gitleaksignore || -L .gitleaksignore ]]; then
        echo "Remove .gitleaksignore before scanning. Fingerprint suppressions are disabled." >&2
        return 1
    fi
    .cache/gitleaks "$@" --config .gitleaks.toml --redact --no-banner \
        --ignore-gitleaks-allow --gitleaks-ignore-path /dev/null
}

check_paths() {
    while IFS= read -r -d '' path; do
        case "/$path" in
            */.gitleaksignore)
                echo "Outgoing changes cannot add .gitleaksignore." >&2
                return 1 ;;
            */.env.example) ;;
            */.env|*/.env.*|*/.envrc|*/.kube/*|*/kubeconfig|*.kubeconfig|*/credentials/*|*/secrets/*|\
            *.pem|*.key|*.p12|*.pfx|*.gguf|*.safetensors|*.ckpt|*.pt|*.pth|*.bin|*.log|\
            */trajectory.jsonl|*/runs/*|*/data/feedback/*|*/.cache/*|*/.uv-cache/*)
                echo "Private file or generated artifact blocked. Review the changed paths." >&2
                return 1 ;;
            /eval/results/summaries/*.json|/eval/results/summaries/*.py|/eval/results/summaries/*.md|/data/seed/*.jsonl) ;;
            /eval/results/*|*.jsonl)
                echo "Raw results or unreviewed data blocked." >&2
                return 1 ;;
        esac
    done
}

case "$1" in
    staged)
        git diff --cached --no-renames --diff-filter=d --name-only -z | check_paths
        scan git --pre-commit --staged ;;
    range)
        git rev-parse --verify "$2^{commit}" >/dev/null
        git rev-parse --verify "$3^{commit}" >/dev/null
        range="$2..$3"
        git log --format= --diff-merges=first-parent --no-renames --diff-filter=d --name-only -z "$range" | check_paths
        git log --format=%B "$range" | scan stdin
        scan git --log-opts="--diff-merges=first-parent --no-renames $range" ;;
    push)
        # Git passes one line per ref. Validate the actual destination and object ID.
        read -r local_ref tip remote_ref old || exit 0
        if read -r _ || [[ "$remote_ref" != refs/heads/* || "$remote_ref" == refs/heads/main ||
            "$remote_ref" != "$(git symbolic-ref HEAD)" || "$local_ref" == "(delete)" ||
            "$tip" != "$(git rev-parse HEAD)" ]]; then
            echo "Push one checked-out feature branch. No main, tags or deletions." >&2
            exit 1
        fi
        if [[ "$old" =~ ^0+$ ]]; then
            old=$(git rev-parse --verify refs/remotes/origin/main)
        else
            git merge-base --is-ancestor "$old" "$tip" || { echo "Non-fast-forward push blocked." >&2; exit 1; }
        fi
        bash scripts/check-publication.sh range "$old" "$tip"
        git diff --quiet HEAD || { echo "Commit or isolate outstanding changes before testing." >&2; exit 1; }
        uv run --locked ruff check
        uv run --locked ruff format --check
        uv run --locked pytest -q ;;
    *) exit 2 ;;
esac
