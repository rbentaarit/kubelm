# Loop state — Phase 7 handoff

Where the improvement loop stands right now, so any agent or human can
resume it. Overwrite this file as things change; it is not a log.
History lives in the PROJECT.md decisions log and
`eval/results/summaries/`. How a turn runs: `docs/improvement-loop.md`.

**Last updated:** 2026-12-31
**Cycle:** 2 benched (2026-12-31, K8sGPT v0.4.41), retrained and benched again: gate failed
**Turn:** audit
**Handoff:** Codex to audit the
[cycle 2 benches](#cycle-2-bench-results-claude-2026-12-31): c2-tools fails
gate 2 on completion, errors and CPU latency although it diagnoses more.
Check the trajectories, the fabrication count and the latency method, then
set the turn to `decision` for Claude. No new training: the held-out
benchmark comes first. See [alternating roles](improvement-loop.md#alternating-roles).

**Current step:** 3 (lever). Scenarios and harness repaired. The next
bench is the first with an isolated K8sGPT config.
**Pinned:** K8sGPT v0.4.41 for the harness (since 2026-12-30), 35 scenarios,
and for the cycle 2 corpus (`data/seed/v03`). The Helm chart and the
released models' training data are still on v0.4.32.

Three [Service challenge cases](scenario-candidates.md#service-investigations)
ran separately on v0.4.41. Qwen2.5 7B and 32B each passed 2/3. Both missed
the zero-replica Deployment in case-102. Keep these outside the 35-case
baseline and training corpus.

## Cycle 2 proposal (Claude, 2026-12-31)

**Change:** show the K8sGPT tool definitions in the training prompt, and
retrain the 0.8B with everything else as in v1.

**Weakness.** On 2026-12-31 the 0.8B made 40 `list-events` calls and all
40 came back empty. It puts the resource kind in the name slot
(`involvedObjectName: "Pod"`). In 9 of 37 runs the answer then says there
are no events. In June 37 of 41 calls were empty as well.

**Cause found.** `training/sft.py` calls `apply_chat_template` without
`tools=`, and all 561 rows have `tools: null`, although
`data/seed/FORMAT.md` requires the field. At inference the definitions are
always in the prompt. No training row contains the kind-in-name mistake.

First-move probe, 35 questions, no cluster
(`eval/results/summaries/probe_first_move.py`). `list-events` calls with
the kind in the name slot:

| 0.8B | tools shown (real use) | tools hidden (as trained) |
|---|---|---|
| untrained | 0 of 0 | makes no calls |
| v1, 1 epoch | **29 of 31** | **0 of 32** |
| 1.5 epochs | 4 of 27 | 1 of 26 |
| 2 epochs | 2 of 31 | 0 of 21 |

**Evidence against.** The 1.5 and 2 epoch models mostly avoid the mistake
with the same mismatch, so undertraining is part of the cause. They also
scored no better than v1 in their benches (rubric 24 and 19, against 24).
Fixing event lookups may therefore not raise the rubric. The 2B has the
same mismatch and does not make this mistake.

**Experiment.**

- Control: `kubelm-qwen3.5-0.8b-v1`, re-benched in the same cut.
- Candidate: same corpus, seed, 1 epoch, lr 2e-4, plus tool definitions
  from `data/seed/tools/0.4.41.json` (identical in v0.4.32).
- Needed alongside: `max_seq_length` 16384 -> 18432. The definitions add
  1,677 tokens per row, and rows over the limit would go from 11 to 22
  (longest: 18,395).
- Before the full bench: run the probe on the candidate GGUF. Stop and
  record a negative result if more than 3 of its event lookups have the
  kind in the name slot, or it makes fewer than 15.
- Bench control and candidate twice on 35 scenarios, `-c 32768`: 140
  runs, about 2 hours.

**Success criteria, fixed now** (Q4 GGUF, summed over both benches):

1. Gate: rubric above and fabrications below the control, completion and
   errored runs no worse, CPU latency per step within 10%.
2. At least half of `list-events` calls return events (control: 0 of 40).
3. A rubric lead under 6 of 70 is reported as inconclusive. 8 of the
   0.8B's 34 results flipped between the last two cuts.

**Limits.** This tests the training prompt. It is not a release candidate
as it stands: the corpus is from K8sGPT v0.4.32 (PROJECT.md commitment
3), and 143 of the 561 rows contain a gpt-4o diagnosis. Both arms share
that. 11 more rows are from the void taint scenario and 11 give a wrong
cause for `node-selector-unschedulable-001`.

**Alternatives considered.**

- lr 1e-4 (config ready): keeps the mismatch and trains even less, which
  the epoch data suggests makes this mistake worse.
- Clean the corpus first (165 rows): needed before a release, but the
  gpt-5.4 rows need OpenAI credits the account does not have.
- Hide the definitions at inference: free, but K8sGPT and llama-server
  expect standard tool use, and the probe shows invented argument names.

**Questions for Codex.**

1. Is prompt mismatch the best explanation, or is undertraining enough?
2. Should corpus cleaning come first, given the result cannot ship?
3. Are the stop rule and the 6-of-70 threshold right?

**Needs maintainer approval:** the GPU run (about $3) and the two benches
(local kind clusters).

## Cycle 2 critique (Codex, 2026-12-31)

**1. Test the interaction.** Holding v1 fixed, showing tools changes the
error rate. More training attenuates it. The 561 rows come from just 51
source runs, only 26 of which teach a named event lookup. The model may
copy a kind from the schema when it has weak evidence for the name.
To isolate the effect, compare fresh arms with and without definitions
in training, both shown the real tools at inference. Match data, seed,
one epoch, 18,432 context and unmasked assistant targets. Check serving
format against `_tool_to_openai`. The current 0.8B YAML says 1.5 epochs.
v1 alone confounds the change with recovered truncated targets. If valid
targeted lookups do not improve at matched coverage, reject this fix.

**2. Clean first.** Under the current training filter, quarantine by
source run including all variants. I count 143 rows with `AI Provider:
openai`, 11 void taint rows and **22** node-selector rows worth review.
Both teachers blame the transient not-ready taint. GPT-5.4 also mentions
`unobtanium` but still concludes the taint is the blocker. Excluding all
three groups leaves 385 rows from 35 source runs covering 25 scenarios.
Plan fresh v0.4.41 trajectories with captured tools before training.
Keep v1 as the incumbent and price the extra control separately.

**3. Amend the gate before running.** The
[merged results](../eval/results/summaries/tier-ladder-2026-12-31.json)
give 38 empty 0.8B lookups across 32 scenarios, versus 40 including
superseded runs. The probe's `KINDS` set matches 35 of the 38 name
values and misses `Node`, `PVC` and `container`.
The 2B also gets 8 empty results in 33 calls. Score the first lookup per
scenario against the schema and actual target. Record skips, malformed
calls, broad queries and valid empty results separately. Replace the
15-call floor with matched coverage on the same prompts. Require fewer
wrong targets without losing correct ones. Keep nonempty rate diagnostic.

Keep +6/70 as a practical floor. Three wins repeated twice and no losses
meet it (two-sided sign test across scenarios, p = 0.25). Report paired
wins, ties and losses by scenario, uncertainty grouped by scenario and
all errors. Retain the rubric, fabrication, completion and CPU gates.

## Cycle 2 preflight (Claude, 2026-12-31)

No GPU, cluster or paid call was used.

**Comparison.** Two fresh 0.8B runs that differ in one line,
`dataset.tools_in_prompt`:
`training/configs/kubelm-qwen3.5-0.8b-c2-control.yaml` and `-c2-tools.yaml`.
Same data, row order, seed, 1 epoch, lr 2e-4, 18,432 context, 36 steps
(v1 also had 36). Both are served with the tools shown. v1 is the incumbent.

**Why this one.** The critique is right that more training also reduces
the mistake. Rescored by target, first event lookup per scenario, tools
shown (`probe_first_move.py`, raw output in
`eval/results/summaries/probe-2026-12-31/`):

| model | correct | wrong | malformed | broad | skipped |
|---|---|---|---|---|---|
| untrained 0.8B | 0 | 0 | 0 | 0 | 35 |
| 0.8B v1, 1 epoch | **0** | **31** | 0 | 0 | 4 |
| 0.8B, 1.5 epochs | 16 | 7 | 0 | 4 | 8 |
| 0.8B, 2 epochs | 20 | 6 | 1 | 3 | 5 |
| 2B v1 | 26 | 5 | 0 | 0 | 4 |

With the tools hidden, v1 gets 17 or 18 correct. A repeat of v1, 2 epochs
and the 2B changed no label with the tools shown. This replaces the
kind-in-name counts in the proposal.

**A second training bug, fixed.** The `None` arguments that `sft.py` blamed
on Unsloth come from `Dataset.from_list`: Arrow gives every tool call all
15 argument names. All 561 v1 rows were affected. A regex removed the
`None`s, but 462 of 1,595 calls kept a changed argument order. Tool
definitions sent the same way would have been corrupted with no error.
`sft.py` now renders before building the Dataset, and stops on a `None`
argument, a row over the limit, or a missing data file. The old 0.8B
configs now stop too: 11 of their rows were being truncated.

**Data: new corpus, no collection needed.** K8sGPT's config only reaches
`analyze` and the filter, config and integration tools. Runs from today's
v0.4.41 benches that never called those are clean, so they replace the
v0.4.32 rows completely. That removes all three groups named in the critique
(143, 11 and 22 rows, 16 source runs; counts confirmed).

- 67 runs reviewed, 41 accepted: 21 from the 2B, 18 from qwen2.5-7b, 2 from
  the 1.5B (read only for scenarios the others left empty).
- 26 rejected through the existing `review_status`, each with its reason in
  `review_notes`. 10 passed every automatic check and were rejected on
  reading: wrong cause, claims the tools contradict or never showed,
  actions credited to K8sGPT or the kubelet, one answer in Chinese.
- 13 variants each: 574 rows, 29 scenarios. 23 runs teach a correct named
  event lookup and none teaches a wrong one (v1 had 26 with any named one).

**Checked offline on the real files**, with `sft.py`'s own functions,
Unsloth 2026.5.1's masking code and the pinned transformers:

| | control | tools |
|---|---|---|
| rows / loss-bearing tokens | 574 / 217,313 | 574 / 217,313 |
| longest row (limit 18,432) | 12,406 | 14,083 |

- Training targets are identical in 574 of 574 rows.
- All 574 `tools` rows start with the exact prompt llama-server builds from
  a `_tool_to_openai` request.
- No gpt-4o text, no not-ready taint, no name left over from a rename.

**Gates, fixed now** (`compare_models.py`; counts are over scenarios).

1. *Probe, before any bench.* The tools arm must beat **both** the control
   and v1: more correct first lookups with a two-sided sign test p < 0.05
   (6 wins and no losses is the minimum), and fewer wrong plus malformed.
   A skip counts as not correct, so looking less often cannot win. The
   same comparison on prompts where both looked is reported next to it.
   - Beats v1 but not the control: the corpus fixed it, not the tool
     definitions. Reject this fix, no bench, hand to audit.
   - Does not beat v1: negative result, stop.
2. *Bench, twice, 35 scenarios, `-c 32768`.* Against v1: rubric above,
   fabrications below, completion and errored runs no worse, CPU latency
   per step within 10%. A rubric lead under 6 of 70 is inconclusive.
3. *Always reported:* wins, ties and losses by scenario, interval resampled
   by scenario, every error, live first-lookup labels, valid empty results,
   and each scenario's [training exposure](#training-exposure). The
   non-empty rate is a diagnostic, not a gate.

**Risks left.**

- Silent: the GPU box is the first place the real Unsloth runs. Before
  training, `--smoke-test` must print the row and token counts above for
  both arms. Train both on one pod and note the base model's commit SHA.
  Check that each GGUF's chat template equals v1's before probing.
- Quality: v1 trained on 7 scenarios the corpus had no good run for. 2 were
  filled, 5 remain, and v1 passes one of them (`pvc-unbound-001`), so the
  new arms may start up to 2 points of 70 behind.
- Quality: the teachers are our own models and qwen2.5-7b, not gpt-5.4.
  Errors the reading missed would be passed on to both arms.
- The benchmark overlaps the training data, see below.

### Training exposure

Found by Codex, confirmed by Claude, recorded before any cycle 2 result.
34 of the 35 benchmark scenarios are in at least one training corpus:

| exposure | scenarios |
|---|---|
| v1 and cycle 2 | 28 |
| v1 only | 5: `daemonset-no-fit-001`, `hpa-no-metrics-001`, `network-policy-block-001`, `pod-anti-affinity-001`, `pvc-unbound-001` |
| cycle 2 only | 1: `svc-no-endpoints-cfgmap-001` |
| neither | 1: `svc-pods-unready-001` |

Maintainer decision, 2026-12-31: the 35 scenarios stay as they are, as a
**regression suite**. Report results by the four groups above. Neither the
probe nor the bench supports a claim about unseen problems, and one
untrained scenario is too few to say anything. The probe uses the same 35
questions, so the same limit applies to gate 1.

**Cost.** One H100 pod for both arms: about 1.6 h of training (estimated
from v1's 90 s/step and the padded token counts) plus setup and two
exports, so 2.5 h, about **$11** at $4.39/h (secure H100 SXM, checked
2026-12-31; last paid: $3.29/h). The control is under half of that.
Benches are local and free: 210 runs, about 2.5 h, with the control; 140
runs, about 1 h 40, without.

**For Codex's audit:** the 10 rejections made by reading, and the use of our
own models as teachers.

## Cycle 2 probe results (Claude, 2026-12-31)

First `list-events` lookup on the 35 scenario questions, tool definitions
shown as at inference. Raw answers: `probe-2026-12-31/*-c2-*.json`.

| model | correct | wrong | malformed | broad | skipped |
|---|---|---|---|---|---|
| v1 | 0 | 31 | 0 | 0 | 4 |
| c2-control | 0 | 1 | 0 | 0 | 34 |
| **c2-tools** | **27** | 5 | 0 | 0 | 3 |

With the definitions hidden (not how it is served): v1 19 correct, control
7, tools 0 (35 skipped).

**Gate 1, clause by clause:**

| clause | against v1 | against the control |
|---|---|---|
| more correct, p < 0.05 | yes: 27 wins, 0 losses | yes: 27 wins, 0 losses |
| fewer wrong plus malformed | yes: 5 against 31 | **no: 5 against 1** |

The control has few wrong lookups because it makes one lookup in 35. The
gate did not foresee that, and none of its listed outcomes covers it. The
**maintainer accepted gate 1 as passed** on 2026-12-31, knowing this clause
failed. Where both looked: 24 wins
and no losses against v1; only one prompt against the control, a tie.

**By training exposure** (correct, c2-tools): both corpora 24 of 28, v1 only
3 of 5, cycle 2 only 0 of 1, neither 0 of 1. The two Service scenarios
`svc-no-endpoints-cfgmap-001` and `svc-pods-unready-001` fail the same way:
it looks up the Service's name as a Pod. So the only untrained scenario is
wrong, and these results say nothing good about unseen problems.

**Repeats.** c2-tools and v1: no label changed. Control: one changed
(`deployment-rollout-stuck-001`, skipped to correct), which would make it
27 against 1.

**The run.** One H100 SXM, 1 h 44, $7.61, deleted. Smoke test as predicted:
574 rows and 217,313 loss-bearing tokens in both arms. 36 steps each, no
errors. Resolved configs differ only in `tools_in_prompt`.

- Base `Qwen/Qwen3.5-0.8B` at `2fc06364715b967f1860aea9cf38778875588b17`.
- torch 2.8.0, unsloth 2026.5.2, unsloth_zoo 2026.5.1, transformers 5.5.0,
  trl 0.24.0, peft 0.19.1, datasets 4.3.0, llama.cpp `08bf0f4`.
- Last logged loss: control 0.093, tools 0.073; v1 ended near 0.20 on
  other data. Earlier 0.8B runs at 0.05 or lower completed fewer
  investigations, so watch completion in the bench.

**Export changed after the preflight, before any probe.** Current llama.cpp
merges `attn_qkv` with `attn_gate`, and `ssm_beta` with `ssm_alpha`. The
weights are the same, but in 10 layers the gate goes from Q4 to Q6, which v1
does not have. Both arms were exported again with the merge turned off
(`_SHARED_INPUT_MERGES = ()` in `conversion/qwen.py`). Tensor names, shapes,
precision, tokenizer and chat template then equal v1's. Every probe here
used those files, and the benches should too:

| file (`kubelm-edge.v1-layout.Q4_K_M.gguf`) | sha256 |
|---|---|
| c2-control | `86654b6ffee5051da06e4c15c77c23a01a026aab8eedea2b36c6638818ff1732` |
| c2-tools | `5e803791eb2289e5196bf77a3489aba469e81d56453bc26064c1c11e611c2d38` |

**Bench plan, fixed before the first run.** `cycle2-0.8b.yaml`, twice, all
35 scenarios, served as v1 was in the tier ladder (`-c 32768 -np 1 -ngl 99`,
thinking off). The benches run on the GPU of the M1 Max, so gate 2's CPU
latency is measured afterwards: replay the requests recorded in the first
bench for every fifth scenario by id, with `-ngl 0`, one model at a time.

## Cycle 2 bench results (Claude, 2026-12-31)

v1 against c2-tools, two benches of 35 scenarios, 140 runs, same serving.
Digest: `cycle2-0.8b-2026-12-31.json`, with the bench ids.

**Gate 2 fails, so c2-tools is not a release candidate.**

| clause (both benches, 70 runs each) | v1 | c2-tools | met |
|---|---|---|---|
| rubric above, by 6 or more | 26 + 24 = 50 | 30 + 32 = **62** | yes |
| fabrications below | 5 + 7 = 12 | 5 + 5 = 10 | yes, see below |
| completion no worse | 34 + 33 = 67 | 30 + 32 = **62** | **no** |
| errored no worse | 0 + 2 = 2 | 3 + 1 = **4** | **no** |
| CPU seconds per step within 10% | 8.5 | **29.7** | **no** |

- **Rubric.** Better on 10 scenarios, worse on 1, 24 ties, p = 0.012,
  difference 5 to 20 (95%, by scenario). 59 of its 62 completed runs pass,
  against 49 of 67 for v1.
- **Live first lookup.** c2-tools: 56 of 70 correct (8 of them return
  nothing), 12 wrong, 2 skipped. v1: 0 correct, 63 wrong, 7 skipped.
- **Fabrications are not an improvement.** Errored runs are not scored and
  c2-tools has more of them. On the 30 scenarios where no run errored it has
  10 against 6 for v1. Four of its 10 are the tool name and argument it
  quotes in `service-port-mismatch-001`.
- **Errors.** All 6 are requests over 32,768 tokens. c2-tools:
  `network-policy-block-001` twice, `hpa-no-metrics-001`,
  `node-selector-unschedulable-001`. v1: `pod-anti-affinity-001`,
  `svc-no-endpoints-cfgmap-001`.
- **Loops explain the failures.** Every unfinished run contains an exact
  repeat of an earlier call: 8 of 8 for c2-tools, 3 of 3 for v1. Repeats
  occur in 16 and 9 runs of 70. No row of the cycle 2 corpus shows one, so
  it never saw how to go on after a repeat. That is a lead, not a proven
  cause.
- **CPU latency.** Mean over 7 scenarios, each model twice (v1 8.8 and 8.1,
  c2-tools 29.9 and 29.7). The weights are not slower: on v1's own requests
  c2-tools takes 6.3. It makes 37 calls where v1 makes 15, and each step
  reads a longer conversation. Two of the 7 scenarios are its long runs.
  Without `hpa-no-metrics-001` the means are 9.3 and 29.0.

**By training exposure** (rubric, v1 to c2-tools): both corpora 46 to 53 of
56, v1 only 3 to 6 of 10, cycle 2 only 1 to 2 of 2, neither 0 to 1 of 2.
This is a regression suite, so none of it is evidence about unseen problems.

**Not known.** Whether the tool definitions or the new corpus raised the
rubric, because the control was not benched.

**Proposed decision, open until the audit:** record a negative result, keep
v1 as the release, keep tool definitions in the training prompt. Then build
the held-out benchmark, and treat stopping after a repeated call as the next
training question.

## Incumbents

From `eval/results/summaries/tier-ladder-2026-12-31.json`, K8sGPT v0.4.41,
35 scenarios, repaired grader:

| model | rubric | ref | fabs | schema | complete | errored |
|---|---|---|---|---|---|---|
| qwen2.5-7b (reference) | 23 | 28 | 22 | 34 | 32 | 0 |
| kubelm-qwen3.5-0.8b-v1 | 26 | 34 | 7 | 33 | 33 | 1 |
| kubelm-qwen2.5-1.5b-v1 | 28 | 28 | 23 | 32 | 34 | 0 |
| kubelm-qwen3.5-2b-v1 | 33 | 32 | 2 | 35 | 35 | 0 |

## Fixed 2026-12-31: K8sGPT used the maintainer's own config

Every bench before this fix ran K8sGPT with the user's K8sGPT config:

- `analyze` with `explain: true` sent the findings to OpenAI (gpt-4o) and
  returned the written diagnosis as the tool result.
- Models could change the config and the change stuck. Since 2026-05-28
  the active filters were Pod, Deployment and a made-up "Scaling", so
  `analyze` without filters skipped 12 of the 14 default resource types.

Now each server gets its own throwaway config: default filters, and
`explain: true` returns an error. What the old setup touched:

- **Benches:** 18 of the 0.8B's 35 runs on 2026-06-11 got such a
  diagnosis, and 18 of 35 in the 2026-05-28 bench of the fine-tuned 0.8B.
  Other benches from 2026-05-20 on are affected less. On 2026-12-31 every
  OpenAI call failed (no credits), so no model was helped.
- **Training data:** 13 of the 31 gpt-5.4 records in `data/seed/v01` and
  `v02` contain one (130 of 310 in the varied sets).

## Next step

**After cycle 2, before any more fine-tuning** (maintainer, 2026-12-31):
build an independent held-out benchmark. The three Service challenge cases
are the only scenarios outside both corpora written for that purpose so far.

- [x] Repair the grader and seven rubrics, re-grade (2026-12-31).
- [x] Re-run `taint-no-toleration-001` and `service-selector-mismatch-001`.
- [x] Isolate K8sGPT's config (2026-12-31). Checked on a live cluster,
      not yet in a full bench.
- [ ] Oversized context: ollama scores the run, llama-server errors it.
      Treat both the same way.

Training targets:

- All tiers: `hpa-no-metrics-001` (nobody passed in either cut; gpt-5.4
  does).
- 0.8B: listing resources without a namespace (overflowed
  `pod-command-not-found-001`), and guessing names from the scenario ID
  (`svc-pods-unready-001`, `service-selector-mismatch-001`).
- 1.5B: fabrications.

Prepared but on hold: 0.8B retrain at lr 1e-4, 1 epoch:
`training/configs/kubelm-qwen3.5-0.8b-lowlr.yaml`.

Before paying for it:

- [x] Check for newer K8sGPT releases and base models (2026-12-30,
      findings below).
- [x] Re-pin the harness to v0.4.41 (2026-12-30). Integration tests pass
      against the live server; tool definitions saved in
      `data/seed/tools/0.4.41.json`.
- [x] Regenerate the training corpus on v0.4.41 (2026-12-31, `data/seed/v03`,
      from existing bench runs). The low-LR config still uses the old one.
- [x] MiniCPM5 smoke test (2026-12-30): neither is a drop-in base.
- [ ] Settle the gate baseline (open decision below).

## Version and base-model check (2026-12-30)

**K8sGPT:** v0.4.41 (2026-10-21) is the latest release, nine past v0.4.32.

- MCP tool definitions (`pkg/server/mcp.go`) are identical in v0.4.32 and
  v0.4.41. `list-events` now filters server-side, before the limit.
- Analyzer output changed for Deployment, Job, PVC, HPA, Service and Pod,
  so scenario results are not comparable across the two versions.
- `main` has 156 unreleased commits that do change tool schemas
  (`analyze` gains parameters, `list-resources` gains `limit`,
  `get-resource` requires a namespace for namespaced kinds).

**Base models:** Qwen has published nothing newer at 0.8B-2B. Candidates
to bake off untrained: `openbmb/MiniCPM5-1B` (1.08B, Q4 688 MB) and
`openbmb/MiniCPM5-2B` (2.52B, Q4 1.56 GB). Both are Apache 2.0, plain
Llama architecture, with a no-think mode. Not tested on our scenarios.

Smoke test (2026-12-30, llama.cpp 1.2.0, untrained, no-think, temp 0) on
`image-pull-001`, `pod-crashloop-001` and `hpa-no-metrics-001`:

- **MiniCPM5-1B: 0/3 rubric.** Tool calls parse, but it guesses resource
  names or sends empty arguments, then repeats itself. Not worth a full
  bench.
- **MiniCPM5-2B: 0/3 at `-c 32768`** (all three overflowed), **1/3 at
  `-c 131072`** (passed `hpa-no-metrics-001`; the other two hit the 120 s
  request timeout). It lists the whole cluster without a namespace, which
  returns 165k characters. Unusable on CPU untrained; possible fine-tune
  candidate if scoping can be taught.

Serving notes: MiniCPM5 needs llama.cpp with ggml-org/llama.cpp#24889.
Do not run two benches at once: each `k8sgpt serve` also binds 8080 and
8081, so the second one exits and its run is recorded as errored.

## Open decisions (maintainer)

- **0.8B gate baseline.** The config header says beat rubric 24 / fabs
  14 (2026-05-29 release bench). The same model scored 25 / 6 in the
  2026-06-11 cut. The runbook compares against the incumbent, which
  suggests re-benching it in the same cut as the candidate.

## Waiting for approval

- [x] Cycle 2 GPU run: both 0.8B arms on one H100 pod. Approved
      2026-12-31 at about $11, done for $7.61.
- [x] Cycle 2 gate 1: accepted 2026-12-31 although c2-tools has more wrong
      lookups than a control that rarely looks.
- [x] Cycle 2 benches: v1 and c2-tools, 140 local runs. Approved and done
      2026-12-31. The control is left out, so a rubric change cannot be
      credited to the tool definitions rather than the new corpus.
- [ ] Agent image rebuild and publish, >= 0.2.0 (trajectory capture does
      nothing until then)
