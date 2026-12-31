# Loop state — Phase 7 handoff

Where the improvement loop stands right now, so any agent or human can
resume it. Overwrite this file as things change; it is not a log.
History lives in the PROJECT.md decisions log and
`eval/results/summaries/`. How a turn runs: `docs/improvement-loop.md`.

**Last updated:** 2026-12-30
**Cycle:** 1 benched (2026-06-11), no retrain started
**Current step:** between 3 (lever) and 4 (retrain) for the 0.8B
**Pinned:** K8sGPT v0.4.32, 35 scenarios

## Incumbents

From `eval/results/summaries/tier-ladder-2026-06-11.json`:

| model | rubric | ref | fabs | schema | complete |
|---|---|---|---|---|---|
| qwen2.5-7b (reference) | 27 | 28 | 4 | 35 | 33 |
| kubelm-qwen3.5-0.8b-v1 (34 scored, 1 errored) | 25 | 34 | 6 | 34 | 33 |
| kubelm-qwen2.5-1.5b-v1 | 27 | 27 | 20 | 32 | 33 |
| kubelm-qwen3.5-2b-v1 | 33 | 32 | 6 | 35 | 35 |

## Next step

0.8B retrain at lr 1e-4, 1 epoch:
`training/configs/kubelm-qwen3.5-0.8b-lowlr.yaml`. Known target: the 0.8B
never terminates on `hpa-no-metrics-001` (>65k tokens).

Before paying for it:

- [ ] Check for K8sGPT releases after v0.4.32 and newer base models at
      our sizes. Not checked since 2026-06; a version bump re-pins the
      dataset and changes what is worth training.
- [ ] Push `main`. The GPU box clones `origin/main`, and the low-LR
      config is only in unpushed commits.
- [ ] Settle the gate baseline (open decision below).

## Open decisions (maintainer)

- **0.8B gate baseline.** The config header says beat rubric 24 / fabs
  14 (2026-05-29 release bench). The same model scored 25 / 6 in the
  2026-06-11 cut. The runbook compares against the incumbent, which
  suggests re-benching it in the same cut as the candidate.

## Waiting for approval

- [ ] Push `main` to origin
- [ ] 0.8B low-LR GPU run (paid, H100)
- [ ] Tools snapshot for K8sGPT 0.4.32 (`data/seed/snapshot_tools.py`;
      boots kind + `k8sgpt serve`)
- [ ] Agent image rebuild and publish, >= 0.2.0 (trajectory capture does
      nothing until then)
