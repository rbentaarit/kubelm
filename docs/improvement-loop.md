# The improvement loop — Phase 7 runbook

How a kubelm improvement cycle runs, end to end. This is the
operational form of ROADMAP Phase 7: a standing, eval-gated loop that
pushes the **existing** CPU-only tiers (0.8B / 1.5B / 2B) toward the
reliability of the much larger models they're benchmarked against —
by fine-tuning, never by adding parameters (decision 2026-06-11,
PROJECT.md decisions log).

Start by reading [the handoff](loop-state.md) for the cycle, turn,
incumbent scores and pending approvals.

Non-negotiables, inherited from PROJECT.md and binding on every turn:

- **Eval-first.** No training run without a bench plan for judging it.
- **Static, version-pinned releases only.** The loop is human-in-the-
  loop; online/continuous fine-tuning is a project non-goal.
- **Never cherry-pick.** A candidate that fails the gate is published
  as a negative result, not hidden.
- **One experimental change per cycle**, so the eval delta is
  attributable.

## Alternating roles

Claude leads even cycles and Codex leads odd cycles. The other agent
reviews. Both can propose changes across the model, data and benchmark.
The lead owns implementation. Use the main checkout's `docs/loop-state.md`
as the single handoff, including when working in a separate worktree.

| Turn | Owner | What to record before handing off | Next turn |
|---|---|---|---|
| `proposal` | Lead | Failure evidence, hypothesis, one proposed change and success criteria | `critique` |
| `critique` | Reviewer | An independent explanation or alternative and a check that could disprove the proposal | `experiment` |
| `experiment` | Lead | Why one approach was chosen, fixed evaluation criteria and links to all results including errors | `audit` |
| `audit` | Reviewer | Independently check trajectories, comparability, grounding, completion and CPU latency against the gate | `decision` or return to `experiment` for corrections |
| `decision` | Lead | Both assessments and the recorded release or negative result from step 6 | Increment the cycle once and reset to `proposal` |

Only the turn owner writes. Recheck the cycle, turn and handoff before
writing. If anything changed, reread before proceeding. Preserve both
agents' evidence through the decision. Update **Turn** and **Handoff**
together, leaving a concrete next action. Escalate unresolved disagreements
to the maintainer. A review never grants permission for a gated action.

Idle checks, retries, interruptions and pending approvals keep the same
cycle and roles. Record a blocker once and resume that turn when it clears.
Only the lead may run an approved live benchmark, one at a time.

## The bar

The bar is external and fixed: the large reference models from the
Phase 3 baseline, re-measured on the current scenario library. As of
the 2026-05/06 cuts (35 scenarios, K8sGPT 0.4.32):

| tier | model | rubric | fabs | gap to qwen2.5-7b (rubric 28, fabs 8) |
|---|---|---|---|---|
| ultra-edge | kubelm-qwen3.5-0.8b-v1 | 24/35 | 14 | −4 / +6 — **the loop's priority target** |
| edge | kubelm-qwen2.5-1.5b-v1 (+prompt) | 29/35 | 21 | +1 / +13 |
| edge+ | kubelm-qwen3.5-2b-v1 | 32/35 | 3 | **clears it** on both |

The highest-value win is the *smallest* model matching the 7B — that
is the project thesis at its sharpest. The 2B already clears the bar;
its loop job is to stay above it as the scenario library hardens.

## One-time preconditions (per K8sGPT version)

- **Tools cache** for schema scoring of deployment feedback:
  `uv run python data/seed/snapshot_tools.py` (boots a throwaway kind
  cluster + `k8sgpt serve`; writes `data/seed/tools/<version>.json`).
- Models on disk and serveable — see the serving block in
  `eval/scenarios/benchmarks/tier-ladder.yaml`.

## The loop

### 1. Bench — measure the family against the bar

```bash
# serve the llama-server tiers first (see tier-ladder.yaml header)
uv run python -m eval.scenarios bench \
    --models-file eval/scenarios/benchmarks/tier-ladder.yaml
```

Wall-clock is real: a fresh kind cluster per (model × scenario) pair,
serially — 4 models × 35 scenarios ≈ 2 h on an M1 Max. Budget for it;
don't shrink the matrix to save time (a partial matrix can't be
compared against prior cuts).

Digest the bench's `eval/results/benchmarks/<bench_id>/summary.json`
into `eval/results/summaries/` next to the prior cuts, and check the
`errored` column **before** reading any other number: errored runs are
unscored and silently flatter the result (the `-c` context-window trap
— see the tier-ladder.yaml header).

### 2. Surface — find the weakness to attack

Four inputs, in the order they usually pay off:

1. **Eval-surfaced failures.** Read the failing runs' trajectories
   (`eval/results/<run_id>/<scenario_id>/trajectory.jsonl`), not just
   the counts. This was the discovery engine for every cycle so far
   (v0.1 → v0.3, the 0.8B epoch probes).
2. **Deployment feedback.** Real investigations from a deployed agent
   (chart: `agent.trajectories.enabled: true`, agent image ≥ 0.2.0):

   ```bash
   kubectl cp <ns>/<agent-pod>:/trajectories ./harvested/
   uv run python -m data.seed.ingest_deployed \
       --trajectories harvested/ \
       --out data/feedback/<date>-deployed.jsonl \
       --scenario-stubs-dir data/feedback/stubs/
   ```

   The records carry offline-scored termination/grounding (and schema,
   when the tools cache exists); triage on `termination_label` and
   `grounding_v2_has_fabrication`. A weak run becomes (a) a new eval
   scenario — finish the emitted stub per "Growing the scenario
   library" below — and/or (b) a training row after review
   (`data/seed/FORMAT.md`, "deployed_agent" rows; data/feedback/ is
   gitignored because it holds real cluster data).
3. **Base-model re-survey** — *within the existing sizes only*. The
   best base at a given size drifts (the v0.3 Qwen3.5-2B pivot is the
   precedent). Method is fixed and cheap-first: untrained bake-off on
   the full library, then no-think confirmation, **before** any GPU
   spend.
4. **K8sGPT version drift.** A new MCP surface re-pins the dataset
   (re-run `snapshot_tools.py`), refreshes scenarios, and triggers a
   versioned retrain of every tier.

**Audit the metric before declaring a capability limit.** Three times
so far (grounding v1, the gpt-5.4 "outlier", ref_pass) the metric was
the problem, not the model. Read failing outputs and re-grade a
reference model before concluding a ceiling exists.

### 3. Lever — pick ONE change

| lever | when | current state per tier |
|---|---|---|
| data (add/repair rows, new scenarios) | failure clusters on a scenario family | the default lever for all tiers |
| recipe (LR, epochs) | loss curve + bench disagree | 0.8B: epochs exhausted (1/1.5/2 all probed); next is **lr 1e-4 @ 1 epoch** — config ready at `training/configs/kubelm-qwen3.5-0.8b-lowlr.yaml` |
| base swap (same size) | re-survey shows a better base | 2B pivot shipped as v0.3; 0.8B/1.5B stable |

Homogeneity is the default: same corpus + recipe across tiers; diverge
only when the eval delta justifies it. The 1.5B line retrains only for
a specific measurable improvement, not speculatively.

### 4. Retrain — single rented GPU, per the Phase 5 recipe

Provisioning, monitoring and teardown: `docs/runpod-training.md`.

```bash
# on the GPU box (RunPod; see training/README.md + runpod_setup.sh)
uv run python training/sft.py \
    --config training/configs/<tier-config>.yaml \
    --out runs/<name>/
```

- Qwen3.5 tiers need H100-class FLOPS (the flash-linear-attention fast
  path is a dead end on Unsloth/Triton-3.4; pure-torch fallback only).
  ~$3 / run at $1.49–2.99/hr. Preflight before paying: config dry-run,
  then the Tier-1 box checks in the config header (render fix, masking
  ratio) — silent-corruption risks first.
- Bench the checkpoint with `training/eval_checkpoint.py` against the
  same scenario library, **after GGUF quantization** (the released
  artifact is what gets judged; FP16-only numbers don't count).

### 5. Gate — candidate vs incumbent, locked before the run

Ship a re-release only if the candidate:

1. beats the incumbent release on **both** rubric **and**
   fabrications, and holds completion;
2. stays at/above the tier's standing relative to the large-model bar;
3. is within ~10% of its own FP16 numbers after quantization.

Otherwise **record the negative result** — in the bench summary
digest, the ROADMAP iteration log, and the PROJECT.md decisions log,
exactly like the v0.1 / v0.2 / 1.5-epoch entries. A published
non-improvement is a loop output, not a failure of the loop.

### 6. Re-release or record

On a ship decision (all maintainer actions, never automated):

- HF upload (`docs/hf-release.md`) under the naming convention
  `kubelm-<base>-<size>-v<n+1>`
  (LoRA adapter repo + GGUF-in-model-repo), model card with the bench
  row and limitations.
- Update `eval/results/summaries/` with the digest and regenerate the
  comparison plot (`plot_kubelm_comparison.py`) so the published
  small-vs-large claim stays current.
- Sync the Helm chart tier presets (`deploy/helm/kubelm/values.yaml`)
  and the tier-ladder tables (ROADMAP + README) if footprint or
  serving constraints changed.
- Re-pin `tier-ladder.yaml` to the new release name for the next
  cycle's bench.

## Growing the scenario library

The library (35 scenarios as of 2026-06-11) is the loop's measuring
stick, and it is supposed to get harder over time — a tier "staying
above the bar" means staying above it on a growing library, not on a
frozen one. Add a scenario when:

- a **deployed-run failure has no covering scenario** — finish the stub
  `ingest_deployed.py --scenario-stubs-dir` emitted for it;
- an **eval failure cluster** points at an uncovered failure-mode
  family (author fresh);
- a **K8sGPT surface change** adds tool behavior worth testing.

Authoring rules are established and non-optional (AGENTS.md "Scenario
authoring patterns"; public form in `docs/blog/scenario-methodology.md`):
settle on `reason:`/`condition:` rather than `phase: Pending`; rubric of
two slots (mechanism + specific value), every synonym tool-derivable,
no goal-text parroting; kebab-case id ≤ ~30 chars; both singular and
plural `resourceType` forms in `reference_calls.any_of`.

Validation before a spec lands in `eval/scenarios/specs/`:

```bash
uv run pytest tests/test_scenarios_library.py -q
uv run python -m eval.scenarios run --scenario-id <id> \
    --backend-url http://localhost:11434/v1 --model qwen2.5:7b \
    --temperature 0.0 --max-tokens 2048
```

then iterate the rubric (broaden if a substantively-right conclusion
fails; tighten if a hallucinating one passes). Depth-discriminating
scenarios must additionally be confirmed solvable on `qwen2.5:32b`
before committing.

**Methodology rule: an addition changes the denominator.** Rubric
counts are only comparable within one library version, so the cycle
that merges new scenarios re-benches the full tier ladder *and* the
reference models in the same cut (tier-ladder.yaml already includes
the reference), and the digest records the scenario count. Never quote
a 35-scenario number against a 38-scenario number.

## Cadence

Codex checks the handoff hourly on the maintainer's Mac. Claude reads it
in an active session. A check alone never advances the cycle.
Begin work when a release candidate is ready, a new failure pattern
appears in deployment feedback, a relevant base model changes, or
K8sGPT ships a tool change. Otherwise leave the handoff unchanged.

## Per-turn artifact checklist

- [ ] `docs/loop-state.md` updated (also when stopping mid-turn)
- [ ] Bench digest committed to `eval/results/summaries/`
- [ ] Decision (ship or negative result) logged in PROJECT.md
      decisions log, with the one change that was tested
- [ ] ROADMAP Phase 7 iteration note updated
- [ ] If shipped: HF release + model card + chart presets + tier
      tables + tier-ladder.yaml re-pin
- [ ] New scenarios from feedback merged through the validation
      workflow (or stubs parked in data/feedback/stubs/)
