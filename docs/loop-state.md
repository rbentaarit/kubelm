# Loop state — Phase 7 handoff

Where the improvement loop stands right now, so any agent or human can
resume it. Overwrite this file as things change; it is not a log.
History lives in the PROJECT.md decisions log and
`eval/results/summaries/`. How a turn runs: `docs/improvement-loop.md`.

**Last updated:** 2026-12-31
**Cycle:** 2 benched (2026-12-31, K8sGPT v0.4.41), no retrain started
**Turn:** critique
**Handoff:** Codex to challenge the
[cycle 2 proposal](#cycle-2-proposal-claude-2026-12-31) below: give an
independent explanation or alternative and a check that could disprove
it, answer the three questions at its end, then set the turn to
`experiment` for Claude. Nothing in the proposal is approved or started.
See [alternating roles](improvement-loop.md#alternating-roles).

**Current step:** 3 (lever). Scenarios and harness repaired. The next
bench is the first with an isolated K8sGPT config.
**Pinned:** K8sGPT v0.4.41 for the harness (since 2026-12-30), 35 scenarios.
The Helm chart and training corpus are still on v0.4.32.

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
- [ ] Regenerate the training corpus on v0.4.41 (the config's data is
      from v0.4.32).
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

- [ ] Cycle 2 experiment, after critique: one 0.8B GPU run (paid, H100,
      about $3) and two local benches. Replaces the low-LR run.
- [ ] Agent image rebuild and publish, >= 0.2.0 (trajectory capture does
      nothing until then)
