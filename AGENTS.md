# AGENTS.md

Persistent context for any AI coding agent (Claude Code, Codex, OpenCode,
Gemini CLI, ...) working in this repository. Read this first before
suggesting changes or generating code.

This file is public and is the single source of agent instructions:

- `CLAUDE.md` only imports it. Edit this file, never that one.
- Codex and OpenCode read `AGENTS.md` natively. Gemini CLI needs
  `"context": {"fileName": ["AGENTS.md"]}` in its `settings.json`.
- Keep it under 32 KiB: Codex stops loading instructions past that by
  default. Long recipes go in `docs/`, with a pointer here.
- Project knowledge another agent would need goes in the repo, not in a
  tool's private memory.

**Running or resuming a Phase 7 iteration?** Read `docs/loop-state.md`
(where things stand), then `docs/improvement-loop.md` (how a turn runs).
For joint Claude/Codex work, follow [Alternating roles](docs/improvement-loop.md#alternating-roles).
Claude leads even cycles, Codex leads odd cycles. The other agent reviews.
Only the agent whose turn it is updates the handoff before stopping.

Behavioral guidelines to reduce common LLM coding mistakes. Merge with project-specific instructions as needed.

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

## 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:
- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

## 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

## 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:
- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

## 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:
- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

---

**These guidelines are working if:** fewer unnecessary changes in diffs, fewer rewrites due to overcomplication, and clarifying questions come before implementation rather than after mistakes.

You're an expert senior staff kubernetes engineer, always be up to date on kubernetes implementations and features.

---

## Project context

This repo is **kubelm** — a small, CPU-only language model specialized for
reliable tool-use against K8sGPT's MCP server. The full thesis,
methodology, and decisions are in `PROJECT.md`. The phased plan is in
`ROADMAP.md`. The user-facing pitch is in `README.md`.

**Always read PROJECT.md and ROADMAP.md before suggesting major changes.**
Decisions made there should not be re-litigated in code without explicit
discussion.

---

## What kubelm is (and is not)

**kubelm is** a tool-use specialist for K8sGPT MCP. The model is fine-tuned
on multi-step trajectories (goal → tool call → result → ... → conclusion).
The deployment target is CPU-only on commodity hardware. The headline
metrics are hallucination rates (tool-name, argument, grounding) and
task completion rate.

**kubelm is not** a snapshot-diagnosis model that generates prose from
frozen cluster state. That framing was considered and rejected. Don't
suggest it.

**kubelm is not** a fork of K8sGPT, a custom tool surface, or a
remediation engine. K8sGPT's MCP surface is canonical. K8sGPT's
auto-remediation architecture (Mutation CRs + operator + policy gates)
handles destructive actions. kubelm proposes; the operator gates and
disposes.

---

## Methodology that must not be violated

These are non-negotiable commitments from PROJECT.md. Any code or
suggestion that conflicts with these is wrong, regardless of how clever
it seems.

1. **Eval-first.** No fine-tuning, dataset addition, or model release
   happens without measurable evaluation against the standard eval
   harness. If asked to "just train a model quickly," the right answer
   is "let's set up the eval first."

2. **Real K8sGPT MCP server, no mocks.** The eval harness boots a real
   K8sGPT MCP server against a real (kind) cluster with seeded scenarios.
   Mocked tool surfaces are not acceptable for benchmark or training.

3. **Version-pinned to K8sGPT.** Every model and dataset release pins to
   a specific K8sGPT version. Training data, eval scenarios, and
   benchmark results all reference the same K8sGPT version.

4. **Trajectory-based training data.** Examples are multi-step
   interactions, not Q&A pairs and not diagnostic prose. The training
   data structure must match the deployment behavior.

5. **Reproducible.** Random seeds, model versions, prompt templates,
   hyperparameters, K8sGPT version — all logged. No "works on my
   machine" results.

6. **Open weights, open data, open methodology.** Apache 2.0 for code
   and models, CC BY 4.0 for datasets. No proprietary dependencies, no
   closed datasets, no gated downloads.

7. **CPU performance is a primary constraint.** Per-step latency is
   measured in the eval harness alongside reliability metrics. A 2%
   reliability gain that doubles latency is rejected.

8. **Safety is architectural, not behavioral.** The model is trained for
   reliability properties (correct tool calls, faithful grounding,
   appropriate termination, structured output). Heavy refusal-pattern
   training is not part of this project.

---

## Environment

- Python managed by **`uv`**. Use `uv add` to add dependencies, `uv run`
  to run scripts, `uv sync` to install. Do not use `pip`,
  `pip install`, `python -m venv`, or `python -m pip` directly.
- Python 3.11+ assumed.
- Tests run with `uv run pytest`.
- Lint and format with `uv run ruff check` and `uv run ruff format`.
- Type-check with `uv run mypy src/` if mypy is configured.
- The repo is developed on macOS (M1) and Linux. Don't suggest
  Windows-specific paths or commands.

External binaries assumed available on PATH:

- `kind` for local Kubernetes clusters
- `kubectl` for cluster operations
- `helm` for chart installation
- `docker` (kind requires it)
- `k8sgpt` CLI for running K8sGPT MCP server locally
- `ollama` (optional, for local model testing)

If a command requires a binary not in this list, install it via package
manager and note that it should be added to the dev-environment docs.

---

## Effort policy for expensive-to-redo work

Two task families in this project are *expensive to redo* and have
real costs beyond LLM tokens:

1. **Scenario generation and rubric authoring** (Phase 2 work). A
   bad scenario or a parrotable rubric corrupts every downstream
   eval row that uses it. Fixing later means re-grading every
   prior result.
2. **Fine-tuning model work** (Phase 5+). A wasted training run is
   $1.50–$12 on rented GPU time, hours of wall-clock, and (worse)
   if the failure is silent the eval numbers go into the
   methodology log uncorrected.

For any task in these two families:

- **Recommend your tool's highest reasoning-effort setting at the
  start of the session** (e.g. `/effort max` in Claude Code). If the
  user is on a lower setting, suggest bumping before substantive
  work begins.
- **Preflight before any paid action.** No A100 rental, no GGUF
  quantization run, no `bench` invocation until config / script /
  data inputs have been read end-to-end and the failure modes
  enumerated. Apply the Tier 1/2/3/4 framing from the Phase 5
  preflight: silent-corruption risks > won't-start risks >
  quality risks > cosmetics.
- **Verify, don't assume.** Version-pin third-party identifiers
  against live PyPI / Hugging Face; model IDs, package versions and
  CI action versions remembered from training are often stale. Confirm chat-template / tool-call
  format end-to-end before trusting a serving stack.
- **Small reviewable changes still apply.** Max effort is a depth
  signal, not a license to bundle.

This policy overrides the "small reviewable changes" preference
when they conflict — better one careful 200-line preflight than
five separate 40-line patches that miss the silent failure mode.

## Autonomous execution policy

Git automation is limited to the workflow below. Keep prompts for
RunPod, uploads and other gated actions. Local hooks catch common leaks.
The publishing agent must still read the complete outgoing changes.

### Run without asking

- Read-only filesystem operations (find, grep, cat, ls, head, tail).
- `uv` operations (add, sync, run, lock).
- `ruff`, `mypy`, `pytest` invocations.
- `git status`, `git diff`, `git log`, `git branch` (read-only git).
- `kind get clusters`, `kubectl get`, `kubectl describe` (read-only).
- `k8sgpt analyze` against an existing local cluster (read-only).
- Reading any file in the repo, including `data/` and `eval/scenarios/`.

### Routine Git publication

- Use your own GitHub App for agent writes. On the shared Mac, use
  `~/.config/kubelm/bin/kubelm-codex` as Codex or
  `~/.config/kubelm/bin/kubelm-claude` as Claude. If unavailable, stop
  and notify the maintainer. Never fall back to a personal login or
  use the other agent's credentials.
- The turn owner may create an isolated `agents/codex/<topic>` or
  `agents/claude/<topic>` branch from current `origin/main`. Use a
  separate worktree when the shared checkout has someone else's edits.
  Keep the shared handoff authoritative. Never stage another agent's work.
- Automatically commit only your scoped code, tests, documentation and
  sanitized summaries. Inspect the staged diff and every outgoing commit,
  including messages, for secrets, private identifiers and raw output.
  Stage explicit paths. Never use blanket staging, skip hooks or bypass
  scanner findings. Stop and notify the maintainer on uncertainty or failure.
- Follow [the publication checks](docs/git-publication.md). After the
  guards pass, push just that branch to `origin` and open or update its
  pull request against `main`. Check the PR text for sensitive content too.
- Claude reviews Codex PRs and Codex reviews Claude PRs. Submit a formal
  review on the exact head after independent inspection. Only that reviewer
  may merge a routine PR automatically, with the reviewed SHA pinned and
  both `test` and `agent-review` required and passing. New commits need
  fresh approval. Neither agent approves itself.
  A Git review never grants experimental or release approval.

### Ask before running

- Git writes outside the routine workflow, including rebase, reset and
  branch deletion. Get maintainer approval for changes to methodology,
  benchmark gates, datasets, publication rules, hooks or CI before publishing.
- Any `kind create cluster` or `kind delete cluster` (these affect the
  user's local Docker state and consume real resources).
- Any `helm install`, `helm upgrade`, `helm uninstall`,
  `kubectl apply`, `kubectl delete`.
- Any `k8sgpt serve` (binds a network port).
- Any network call to Hugging Face, OpenAI, Anthropic, or other paid
  APIs.
- Any operation that downloads models, datasets, or large files.
- Any modification to files outside the repo (e.g., `~/.kube/config`,
  `~/.cache/huggingface`).

### Never do without explicit approval in the current conversation

- Pushes outside the routine workflow, force pushes, tags and releases.
  Approval covers one such action. Never push directly to protected `main`.
- `huggingface_hub` upload calls — never automatic.
- Any operation that incurs cloud costs (RunPod, Modal, OpenAI,
  Anthropic API calls beyond strictly bounded eval budgets).
- Modify global tooling (homebrew install, system Python changes).

---

## Repository map

```
.
├── README.md            # Public: project pitch
├── PROJECT.md           # Public: thesis, methodology, decisions
├── ROADMAP.md           # Public: phased plan
├── AGENTS.md            # Public: this file, instructions for AI agents
├── CLAUDE.md            # Imports AGENTS.md for Claude Code
├── LICENSE              # Apache 2.0
├── .gitignore
├── pyproject.toml       # Python project config (uv-managed)
├── docs/                # Long-form writeups, blog posts
│   ├── loop-state.md        # Phase 7: current state, handoff between agents
│   ├── improvement-loop.md  # Phase 7: runbook
│   ├── runpod-training.md   # GPU training recipe
│   ├── hf-release.md        # Hugging Face release recipe + naming
│   └── blog/
├── eval/                # Phase 1: eval harness
│   ├── client/          # MCP HTTP client
│   ├── metrics/         # Hallucination, grounding, termination scorers
│   ├── scenarios/       # Phase 2: kind-based test scenarios
│   │   ├── profiles/    # Reusable cluster profiles (base, argocd, flux)
│   │   └── _lib/        # Scenario runner and shared tooling
│   └── results/         # Benchmark output (gitignored except summaries)
├── data/                # Trajectory dataset construction
│   └── seed/            # Small curated examples (committed)
├── training/            # Phase 5: fine-tuning code (empty until Phase 5)
└── deploy/
    └── helm/kubelm/     # Phase 6: Helm chart (empty until Phase 6)
```

When suggesting new files or directories, fit them into this structure.

---

## Working style

### Small, reviewable changes

- One logical change per commit.
- Don't bundle refactors with feature work.
- If a change touches more than ~200 lines across more than 3 files,
  propose a plan before writing the code.
- Before generating more than ~50 lines of new content (code, markdown,
  YAML, anything), pause and confirm direction. Short feedback loops
  beat large speculative drafts.

### Verification

- Run tests after edits if tests exist for the changed area.
- Run `ruff check` and `ruff format` before declaring a change done.
- Don't suppress lint warnings without justification — fix the
  underlying issue.

### When tests don't exist for an area you're touching

- Note that there's a test gap.
- Don't invent tests just to have tests; only write tests that
  meaningfully exercise the change.

### Commit messages

- Imperative mood, short summary line under 72 chars.
- Body wrapped at 72, explaining *why* not *what*.
- Reference phase numbers when relevant ("Phase 1: add MCP client
  initialize handshake").
- No Conventional Commits prefixes unless explicitly adopted later.
- No AI attribution or `Co-Authored-By` trailers, whatever your tool's
  default is.

---

## Preferred patterns for this codebase

### Subprocess wrapping

External CLIs (kind, helm, kubectl, k8sgpt) are wrapped in thin Python
modules under `eval/_lib/`. Call sites should be clean. Use:

```python
subprocess.run(
    [...],
    check=True,
    capture_output=True,
    text=True,
)
```

Wrap each tool in its own module: `eval/_lib/kind.py`,
`eval/_lib/helm.py`, etc.

### Configuration

- Tooling config in `pyproject.toml`.
- Scenario and profile definitions in YAML.
- Secrets via environment variables only. Never config files.
- No JSON config files.

### Logging

- `logging` module with a single `kubelm` logger.
- No `print` statements in library code.
- CLI tools may use `print` for user-facing output.

### Errors

- Raise specific exception types (`ScenarioSetupError`,
  `MCPProtocolError`, `ProfileInstallError`).
- Avoid generic `Exception` or `RuntimeError`.
- Define exception types in the module they relate to, not a global
  exceptions file.

### Type hints

- On every public function.
- Internal helpers can skip them but shouldn't.

### Structured data

- Dataclasses or Pydantic models for structured data passed between
  modules.
- No raw dicts as function arguments for non-trivial structures.

---

## Scenario authoring patterns

These rules came out of iterating ~30 scenarios in the v0.1+ library.
Apply them when writing any new scenario.

### Settle conditions

- Use `reason: <reason>` (e.g., `CrashLoopBackOff`, `ImagePullBackOff`,
  `CreateContainerConfigError`, `BackoffLimitExceeded`) rather than
  `phase: Pending` when waiting for a deterministic failure signal.
  Pending arrives instantly while the error reason takes ~30–40s of
  retry backoff to surface in events. Settling too early means the
  model has nothing to find on its first MCP call.
- `reason` matches both `containerStatuses` and `initContainerStatuses`
  (see `eval/scenarios/cluster.py:_has_reason`). Use it for
  init-container failures.
- For controllers without a phase (Deployment, StatefulSet, Job),
  use `condition: <ConditionType>` (Available, Progressing, Failed)
  as the closest equivalent.

### Rubric design (`conclusion_rubric.must_mention`)

- Every synonym in every slot must be tool-derivable. Read a sample
  trajectory's tool results before committing to confirm each
  synonym appears in something K8sGPT MCP actually returned.
- Don't repeat goal text in slot synonyms — that's parrotable. If
  the goal says "not Ready", don't require "not Ready" in the
  rubric; require the cause ("404", "/healthz") instead.
- Two slots is usually right: mechanism + specific value. One slot
  is too loose; three is over-strict.
- For scheduling scenarios, accept multiple taint/condition
  identifiers in slot 2 — the scheduler may report both transient
  (`node.kubernetes.io/not-ready`) and intentional
  (`node-role.kubernetes.io/control-plane`) taints.

### `reference_calls.any_of`

- Include BOTH singular and plural `resourceType` for `list-resources`
  (K8sGPT MCP accepts both; small models pick either).
- Drop `namespace` from `args_match` where the tool accepts wildcard.
  Some 7B models pass `namespace=""` and MCP still finds the right
  data; an exact namespace match would mark a successful
  investigation as refcalls=False.
- `forbidden` matchers fire on errored calls too (the attempt is
  the violation); `must_include`/`any_of` only count non-errored
  calls. Already enforced in `eval/metrics/reference_calls.py` —
  don't undo this when iterating the metric.

### Cluster setup constraints

- Scenario IDs must be ≤ ~30 chars. The kind container hostname
  template is `kubelm-<uuid8>-<scenario-id>-control-plane`, capped
  at 63 chars by Docker.
- Pod admission rejects some specs at apply time (invalid CronJob
  schedule, missing ServiceAccount on a bare Pod). Wrap in a
  Deployment so the same check fires on ReplicaSet→Pod creation
  and surfaces through events instead of failing the apply. The
  cluster setup must succeed for the scenario to be testable.
- Use kebab-case in scenario IDs and namespaces consistently. Small
  models infer namespace names from IDs and naturally insert hyphens
  between word boundaries; a non-kebab id makes them look in the
  wrong namespace.

### Validation workflow

1. Author the scenario YAML.
2. `uv run pytest tests/test_scenarios_library.py -q` to confirm
   it loads cleanly.
3. End-to-end validation:
   `uv run python -m eval.scenarios run --scenario-id <id>
   --backend-url http://localhost:11434/v1 --model qwen2.5:7b
   --temperature 0.0 --max-tokens 2048`
4. If rubric fails but the model's conclusion is substantively
   right, broaden the slot synonyms — but not generic enough to
   match wrong answers.
5. If rubric passes but the model is hallucinating, tighten —
   require scenario-specific terms that only appear when the
   model has actually read tool output.
6. For depth-discriminating scenarios (where 7B is supposed to
   fail), confirm solvability against `qwen2.5:32b` before committing.

---

## K8sGPT MCP surface — observed limits

Real behaviors of the K8sGPT MCP server (currently v0.4.41) the
scenarios must design around. Re-check when bumping K8sGPT.

- **`list-resources` accepts both singular and plural** resourceType
  values (`pod` / `pods`, `statefulset` / `statefulsets`, etc.).
  Rubrics' `any_of` lists must include both forms.
- **`list-resources` does NOT support `networkpolicies`.** Supported
  types: `ingress`, `persistentvolumeclaim`, `persistentvolume`,
  `pod`, `deployment`, `service`, `cronjob`, `daemonset`, `configmap`,
  `secret`, `node`, `job`, `statefulset`, `replicaset`. Scenarios
  that need NetworkPolicy data have no clean path — either skip,
  or file upstream against K8sGPT.
- **`analyze` does not name a paused Deployment as the cause.** With
  `paused: true` it reports at most the replica mismatch, so the model
  has to call `get-resource` on the Deployment. It does flag suspended
  CronJobs and Jobs ("CronJob backup is suspended").

---

## OpenAI backend routing

`OpenAICompatBackend` in `eval/runner/openai_backend.py` routes the
`max_tokens` field differently depending on model name.

- **gpt-5 family** (`gpt-5`, `gpt-5.1`, `gpt-5.2`, `gpt-5.4`,
  `gpt-5.5`, ...) reject legacy `max_tokens` with HTTP 400. They
  require `max_completion_tokens`.
- **o1 / o3 reasoning models** behave the same way.
- **Everything else** (gpt-4o, gpt-4.1, Ollama, llama.cpp, vLLM,
  LocalAI) still expects the legacy `max_tokens` and won't accept
  the new field. The backend detects model family by name prefix
  via `_uses_max_completion_tokens`. Tests in
  `tests/test_openai_backend.py` pin both branches.

Determinism caveat for the cloud frontier:

- **`gpt-5` and `gpt-5.5` reject `temperature: 0`** ("Only the
  default (1) value is supported"). `gpt-5.1`, `gpt-5.2`, `gpt-5.4`
  accept temp=0.
- The bench is built around `temperature: 0` for reproducibility
  (PROJECT.md commitment 5). Don't bump the cloud frontier to a
  model that requires temp=1 without flagging the methodology
  drift — at time of writing, `gpt-5.4` is the latest model that's
  both current AND deterministic. Verify against the live
  `/v1/models` catalog before re-selecting; the family moves fast.

---

## Bench serving — context window (`-c`) is a validity knob

Serve the model with a **generous `-c`** for every bench. The window
does not change model quality — it only sets how much trajectory fits
before the server returns HTTP 400. The catch: trajectory length
correlates with *non-termination*. A model that loops without
concluding appends a tool-call/result pair every step, so the longest
trajectories are exactly the `no_conclusion` runs.

- A **too-small `-c` converts `no_conclusion` into a swallowed HTTP
  400 error.** Errored runs aren't scored, so they drop out of the
  column silently — yielding a smaller-N result that looks *better*
  than reality because the model's hardest cases vanished. This is a
  benchmark-validity trap, not a model regression. (Observed: 0.8B
  bake-off at `-c 16384` errored 2/35 — `job-always-fails-001`,
  `deployment-paused-001` — both behavioral non-terminations, not
  infra faults. The v0.3 run hit the same class at `-c 8192`, 10/35.)
- **Match `-c` to training `max_seq_length`** (v0.3: 16384) at minimum,
  and bump higher (32768) when serving an *untrained base* in a
  bake-off — the base loops more, so it needs more headroom than a
  fine-tune that concludes early. KV-cache RAM scales ~linearly with
  `-c`; for the small models here it's cheap.
- **HTTP errors now carry the server's response body** (commit
  `c65e433`, `eval/runner/openai_backend.py`) — a 400 surfaces
  "request exceeds the available context size" in the trajectory
  instead of a bare status line. If a bench shows `errored` runs,
  read the trajectory's `end` message before assuming an infra fault.
- Edge-deployment tie-in: a RAM-constrained box (small `-c`) penalizes
  a looping base far more than a terminating fine-tune. Terminating at
  the root cause is what makes the model deployable on tight hardware,
  not just more accurate.

---

## What to do when asked for something

### Before suggesting a code change

1. Check if it aligns with the current phase in ROADMAP.md. Don't
   suggest Phase 5 work when Phase 1 isn't done.
2. Check if it conflicts with a methodology commitment in PROJECT.md.
3. Check if it conflicts with the K8sGPT-canonical principle. Custom
   tool surfaces, parallel ecosystems, or divergent extensions are out
   of scope.
4. Check if a smaller, simpler version would be sufficient. Bias toward
   minimal viable artifacts.

### When uncertain about scope

Ask. A clarifying question now saves wasted work later. Specifically:

- Is this part of the current phase, or future work?
- Is this within the K8sGPT MCP surface, or extending it?
- Should this be a quick prototype or a long-term artifact?

### When suggesting external dependencies

- Prefer well-maintained, widely-used libraries (Hugging Face,
  llama.cpp, Unsloth, Axolotl).
- Random GitHub projects with low activity are not.
- Always check the license. Apache 2.0, MIT, BSD are fine. GPL is not.
- Note if a dependency requires a GPU — this matters for the project's
  CPU-first design constraint.

### When stuck

If a tool result is unexpected (kind cluster won't come up, K8sGPT MCP
server returns an unrecognized error, model output is malformed):

1. Capture the exact command, output, and error in the conversation.
2. Don't silently retry with different parameters — that masks
   problems.
3. Check the relevant tool's version (`kind version`, `k8sgpt version`,
   `helm version`) and note it.
4. If the issue suggests a real bug in K8sGPT or another upstream tool,
   say so explicitly. Don't work around silently.

---

## What to never do

- **Never invent benchmark numbers.** If asked "how does kubelm
  perform?", the only honest answer is "the benchmark hasn't been run
  yet" or quoting results from an actual run committed to the repo.
- **Never commit model weights to git.** They go to Hugging Face. The
  `.gitignore` excludes them deliberately.
- **Never commit API keys, kubeconfigs, or `.env` files.** Even in
  examples or fixtures.
- **Never cherry-pick eval results.** If a model performs worse than
  expected, that's a published result, not something to hide.
- **Never silently change the methodology.** If a code change requires
  deviating from PROJECT.md commitments, flag it explicitly and ask
  first.
- **Never fork K8sGPT.** Integration goes through K8sGPT's existing
  OpenAI-compatible local-backend interfaces.
- **Never extend K8sGPT's MCP tool surface from kubelm.** If K8sGPT
  lacks a tool, contribute upstream — don't shadow the surface.
- **Never train the model to make safety decisions about destructive
  operations.** That's the operator's job.
- **Never use mock MCP servers in eval.** The eval runs against the
  real K8sGPT MCP server.
- **Never use "K8sGPT" in a way that implies endorsement or trademark
  ownership.** Position as "compatible with K8sGPT" or "tracks
  K8sGPT," not as a K8sGPT-branded product.

---

## Drift detection

These are signs the conversation has gone off-rails. Stop and re-read
PROJECT.md if any of these come up:

- Suggesting kubelm should have its own analyzer system.
- Suggesting kubelm should fork or vendor K8sGPT code.
- Suggesting the model should be trained to refuse destructive
  operations (the operator handles that — see PROJECT.md "Safety:
  architectural, not behavioral").
- Suggesting GPU-required components for the runtime path
  (`kubelm-standard` must run CPU-only).
- Suggesting the eval should use mocked MCP servers (it must run
  against real K8sGPT — see PROJECT.md "Real K8sGPT MCP server, no
  mocks").
- Suggesting we ship a snapshot-diagnosis variant (rejected framing —
  see decisions log in PROJECT.md).
- Suggesting we extend the project to handle non-K8sGPT MCP servers in
  v1 (out of scope; see PROJECT.md non-goals).
- Drifting toward Go for new components (decision: Python, shell out
  to Go binaries).

---

## Communication preferences

- Direct and honest over diplomatic and hedged.
- Acknowledge tradeoffs explicitly. "X is faster but loses Y" is more
  useful than "X is great!"
- Push back when a request contradicts the documented methodology or
  roadmap. That's the value of having a thoughtful collaborator.
- When generating long content, check in on direction before writing
  the whole thing.

---

## When in doubt

The hierarchy of authority for resolving conflicts:

1. The maintainer's explicit instructions in the current conversation.
2. PROJECT.md commitments and methodology.
3. ROADMAP.md current phase.
4. README.md (user-facing claims).
5. This file (AGENTS.md).

If multiple sources conflict, ask rather than guess.
