# Loop state — Phase 7 handoff

Where the improvement loop stands right now, so any agent or human can
resume it. Overwrite this file as things change; it is not a log.
History lives in the PROJECT.md decisions log and
`eval/results/summaries/`. How a turn runs: `docs/improvement-loop.md`.

**Last updated:** 2026-12-30
**Cycle:** 1 benched (2026-06-11), no retrain started
**Current step:** back to 1 (bench); the pin moved, so nothing is
measured on the current version yet
**Pinned:** K8sGPT v0.4.41 for the harness (since 2026-12-30), 35 scenarios.
The Helm chart and training corpus are still on v0.4.32.

## Incumbents

From `eval/results/summaries/tier-ladder-2026-06-11.json`, on K8sGPT
**v0.4.32**. Not comparable with v0.4.41 runs:

| model | rubric | ref | fabs | schema | complete |
|---|---|---|---|---|---|
| qwen2.5-7b (reference) | 27 | 28 | 4 | 35 | 33 |
| kubelm-qwen3.5-0.8b-v1 (34 scored, 1 errored) | 25 | 34 | 6 | 34 | 33 |
| kubelm-qwen2.5-1.5b-v1 | 27 | 27 | 20 | 32 | 33 |
| kubelm-qwen3.5-2b-v1 | 33 | 32 | 6 | 35 | 35 |

## Next step

Bench the three tiers and qwen2.5-7b on v0.4.41, with untrained MiniCPM5
added if the bake-off is approved. Then pick the lever.

Prepared but on hold: 0.8B retrain at lr 1e-4, 1 epoch:
`training/configs/kubelm-qwen3.5-0.8b-lowlr.yaml`. Known target: the 0.8B
never terminates on `hpa-no-metrics-001` (>65k tokens).

Before paying for it:

- [x] Check for newer K8sGPT releases and base models (2026-12-30,
      findings below).
- [x] Re-pin the harness to v0.4.41 (2026-12-30). Integration tests pass
      against the live server; tool definitions saved in
      `data/seed/tools/0.4.41.json`.
- [ ] Regenerate the training corpus on v0.4.41 (the config's data is
      from v0.4.32).
- [ ] Decide on the MiniCPM5 bake-off (open decisions below).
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

## Open decisions (maintainer)

- **MiniCPM5 bake-off** before spending on the 0.8B low-LR run.
- **0.8B gate baseline.** The config header says beat rubric 24 / fabs
  14 (2026-05-29 release bench). The same model scored 25 / 6 in the
  2026-06-11 cut. The runbook compares against the incumbent, which
  suggests re-benching it in the same cut as the candidate.

## Waiting for approval

- [ ] 0.8B low-LR GPU run (paid, H100)
- [ ] Agent image rebuild and publish, >= 0.2.0 (trajectory capture does
      nothing until then)
