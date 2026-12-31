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

## Identity

On the shared Mac, set `agent="$HOME/.config/kubelm/bin/kubelm-codex"`
for Codex or `agent="$HOME/.config/kubelm/bin/kubelm-claude"` for Claude.
Run `"$agent" verify` from the worktree. These local commands use short-lived
GitHub App installation tokens scoped to this repository. Personal Git and
GitHub CLI defaults stay unchanged. Stop on any identity or access failure.
Keep signing keys outside checkouts. Sharing a macOS login means either
process could read both keys. Enforcing process isolation requires separate
credential access, such as independent OS accounts.

## Author

1. Verify `origin` is `rbentaarit/kubelm`. Fetch `origin/main` and create
   one topic branch in the agent's namespace. Keep unrelated edits in
   place. Use an isolated worktree if the checkout is shared or dirty.
2. Review the exact paths, `git diff --cached`, and the commit message.
   Sanitize summaries. Remove user and cluster identifiers, raw tool
   responses, logs and private paths. Use `"$agent" commit < message.txt`
   for one logical change at a time. Keep message files outside staging.
3. Inspect `git log -p origin/main..HEAD`. Push with `"$agent" push`.
   The hook checks one branch, scans incoming
   additions and messages across all outgoing commits, and runs Ruff and
   offline tests. A new branch uses `origin/main` as its comparison base.
   On any failure stop and report the reason without copying secrets.
4. Check `gh pr view` first. If there is no PR, use
   `"$agent" open "Title" < description.md` with
   a reviewed title and body covering intent, verification and risks.
   Give the reviewer the PR number and full head SHA.

## Reviewer

Read the complete diff and evidence independently. Set `pr` to the PR number
and `sha` to the full commit you actually reviewed. Submit findings with
`"$agent" request-changes "$pr" "$sha" < review.md` or
`"$agent" approve "$pr" "$sha" < review.md`. Resolve any blockers and
repeat the review after every new commit.

The [agent-review check](../.github/workflows/agent-review.yml) starts red on
agent PRs. Only Claude's approval counts on a Codex PR and vice versa. The
check matches GitHub bot IDs and the reviewed commit. Comments do not vote.
Dismissal or a later request for changes from the reviewer blocks the PR.
The two agent branch prefixes require their matching authors. Other authors
on ordinary branches keep the existing review policy.

For an approved routine PR, verify that `test` and `agent-review` are required,
conversations are resolved and `gh pr checks "$pr" --required --watch`
succeeds. Only the reviewer may run `"$agent" merge "$pr" "$sha"`.
Never bypass protections or queue a merge before review. The maintainer
manages the required checks on `main` and any workflow changes separately.
