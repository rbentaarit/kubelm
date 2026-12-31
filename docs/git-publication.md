# Publishing routine changes

The [shared policy](../AGENTS.md#routine-git-publication) defines what
can ship automatically. The turn owner handles the branch and PR. The
other agent owns the independent review. A PR review does not advance
the experiment or authorize a benchmark, a release or spending.

## Once per checkout

Run `bash scripts/install-git-guards.sh` at the root of each checkout,
including new worktrees. It verifies the [Gitleaks 8.30.1 release](https://github.com/gitleaks/gitleaks/releases/tag/v8.30.1)
for macOS or Linux against a pinned digest, keeps it in `.cache`, and
sets up the commit and push hooks. Preserve any conflicting custom hooks.

## Author

1. Verify `origin` is `rbentaarit/kubelm`. Fetch `origin/main` and create
   one topic branch in the agent's namespace. Keep unrelated edits in
   place. Use an isolated worktree if the checkout is shared or dirty.
2. Review the exact paths, `git diff --cached`, and the commit message.
   Sanitize summaries. Remove user and cluster identifiers, raw tool
   responses, logs and private paths. Commit one logical change at a time.
3. Inspect `git log -p origin/main..HEAD`. Push with
   `git push -u origin HEAD`. The hook checks one branch, scans incoming
   additions and messages across all outgoing commits, and runs Ruff and
   offline tests. A new branch uses `origin/main` as its comparison base.
   On any failure stop and report the reason without copying secrets.
4. Check `gh pr view` first. If there is no PR, use
   `gh pr create --base main --head "$(git branch --show-current)"` with
   a reviewed title and body covering intent, verification and risks.
   Give the reviewer the PR number and full head SHA.

## Reviewer

Read the complete diff and evidence independently. Record the reviewed
SHA, findings and decision on the PR. Resolve blockers and repeat review
after any new commit. For an approved routine change, verify the PR is
still current and `gh pr checks <number> --required --watch` succeeds.
Then run `gh pr merge <number> --squash --match-head-commit <reviewed-sha>`.
Never bypass protections or queue a merge before review.

GitHub requires a PR, resolved conversations and the current `test` check.
Both agents use the same account, so independent review is a workflow
requirement. GitHub cannot distinguish the two agents by identity.
