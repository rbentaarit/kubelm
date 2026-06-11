# ROADMAP.md

Phased plan for kubelm. Each phase produces an independently valuable
artifact. Phase order is firm; specific deliverables within a phase may
evolve as data comes in.

This is a living document.

---

## Phase 0: Foundation (DONE)

- [x] Public GitHub repo: github.com/rbentaarit/kubelm
- [x] README.md
- [x] LICENSE (Apache 2.0)
- [x] PROJECT.md (thesis and methodology)
- [x] ROADMAP.md (this file)
- [x] .gitignore
- [x] CLAUDE.md (AI-assistant instructions)

---

## Phase 1: Eval Harness Skeleton

**Goal:** Python framework that runs a model as an MCP client against a
real K8sGPT MCP server, records the full trajectory, and computes
reliability metrics.

**Deliverable:** `eval/` directory with:

- MCP client implementation (HTTP-based against K8sGPT's MCP server, not
  stdin/stdout — easier to control and instrument)
- Trajectory recorder (full JSONL log of every model output, every tool
  call, every tool result, every conclusion)
- Metric calculators:
  - Tool-name hallucination rate
  - Argument-schema validation rate (against K8sGPT's tool schemas)
  - Grounding analyzer (does the conclusion reference state never returned
    by tools?)
  - Termination classifier
  - Per-step latency tracker
- Pluggable model backends: any OpenAI-compatible endpoint, plus direct
  Ollama and llama.cpp integrations
- CLI to run a model + scenario combination, output a results JSON

**Key design principles:**

- Tested against the real K8sGPT MCP server — never against a mock.
- Schema validation is automated against K8sGPT's actual tool schemas
  (fetched via `tools/list`).
- Results are machine-comparable JSON for diff-friendly tracking across
  model versions.

**Tooling notes:**

- Python with simple dependencies: `requests` for HTTP MCP, `jsonschema`
  for argument validation, `pytest` for harness tests.
- Avoid heavy ML frameworks at this stage — the eval doesn't need them.

### Phase 1 checklist

- [x] MCP HTTP client implementation (initialize, tools/list, tools/call)
- [x] Trajectory recorder format defined (JSONL schema)
- [x] Argument-schema validator
- [x] Grounding analyzer (rule-based; LLM-judge variant as v0.2)
- [x] Termination classifier
- [x] CLI runner
- [x] First end-to-end test: run a model against K8sGPT, record trajectory

---

## Phase 2: Seeded Scenario Library

**Goal:** a library of kind-based test scenarios paired with reference
trajectories — what tool calls should a competent SRE make for each
failure?

**Deliverable:** `eval/scenarios/` with:

- 30–50 initial scenarios covering common K8s failure modes
- For each scenario: a kind cluster setup script (or Helm chart) that
  produces the failure, plus a reference trajectory describing the
  expected investigation pattern
- A scenario runner that brings up the cluster, points K8sGPT at it, and
  runs the eval against models

**Coverage targets for v0.1:**

- Common pod-startup failures (CrashLoopBackOff, ImagePullBackOff,
  init-container failures)
- Service connectivity issues (selector mismatches, NetworkPolicy blocks)
- Resource issues (OOMKilled, resource quota blocks)
- RBAC failures
- Storage failures (PVC binding)

**Reference trajectory format per scenario:**

- Goal statement (what the user is asking)
- Expected tool calls in order, with expected argument structure
- Acceptable variations (some scenarios have multiple valid investigation
  paths)
- Conclusion rubric (what facts must appear in a correct conclusion)

### Phase 2 checklist

- [x] Scenario format documented
- [x] First 10 scenarios with kind setup scripts and reference trajectories
- [x] Scenario runner integrated with eval harness
- [x] 30–50 scenarios covering top failure modes (30 as of 2026-05-11;
      categories: pod-startup, service/networking, scheduling, storage,
      RBAC, resources, workload controllers)
- [x] Scenario library publicly committed
- [x] Blog post draft on the scenario methodology

---

## Phase 3: Public Baseline Benchmark

**Goal:** run the eval against frontier cloud models, large local models,
and small generic local models. Publish results as the foundational
artifact.

**Deliverable:** `benchmark/` directory with results, plus a public blog
post.

**Models to benchmark (initial):**

- GPT-4 / GPT-4o (cloud baseline)
- Claude (cloud baseline)
- Llama 3.3 70B via Ollama (large local — what serious K8sGPT users
  actually run today)
- Qwen 2.5 32B via Ollama (alternative large local)
- Llama 3.2 3B via Ollama (small local — a generic small model in the
  class kubelm's small tiers must beat)
- Qwen 2.5 3B (alternative small local)
- Phi-3.5 mini (alternative small local)
- Qwen 2.5 1.5B (smallest local baseline — the base for the shipped
  `kubelm-edge` v0)

**Hardware setup:**

- Cloud models: API access
- Large local models: rented GPU box (A100 or similar) for benchmarking
- Small local models: dedicated CPU box matching `kubelm-edge` target
  hardware (2-core, 2GB allocated)

**Headline result:** how do hallucination metrics scale with model size on
this surface? The expectation is a sharp falloff in tool-use reliability
below ~7B for generic models. If true, kubelm has a clear gap to fill.
If false (generic small models are already reliable), the project pivots.

**Blog post:** "Benchmarking 7+ LLMs on K8sGPT MCP tool-use: how
hallucination rates scale with model size."

### Phase 3 checklist

- [x] Benchmark plan documented (Shape A and Shape B model lineups in
      `eval/scenarios/benchmarks/`)
- [x] All benchmark runs completed (3 published cuts as of 2026-05-12:
      `shape-a-2026-05-07`, `shape-b-2026-05-11` (10 scenarios), and
      `shape-b-2026-05-12` (full 30-scenario library, post-retrofit).
      The 70B local GPU-box run was originally listed but dropped on
      2026-05-12 as not load-bearing for the decision gate — the
      qwen2.5:32b ≈ gpt-4o plateau in the 2026-05-12 cut is
      sufficient evidence that "above 7B is flat" extends to the
      frontier, so a 70B point would only confirm what's already
      visible. See PROJECT.md decisions log)
- [x] Results table with all reliability metrics + performance metrics
      (`eval/results/summaries/README.md`)
- [x] Hallucination-vs-size visualization
      (`eval/results/summaries/shape-b-2026-05-11.png`, regenerated
      via `eval/results/summaries/plot_shape_b.py`)
- [x] Blog post draft (`docs/blog/scenario-methodology.md`)
- [x] Per-scenario audit of the 2026-05-12 outlier (gpt-5.4's
      30/30 grounding failure). Audit overturned the headline
      reading: most flagged facts are present in tool output but
      rendered in YAML-path / quoted / dotted-status format the
      v1 grounding analyzer can't match. The blog and PROJECT.md
      decisions log were revised accordingly. Tracked as the
      grounding-metric-v2 followup item below.
- [ ] Blog post published
- [ ] Results announced on relevant channels

### Followups surfaced during Phase 3

- **Grounding-metric v2. [DONE 2026-05-19]** The v1 rule-based
  analyzer's substring matcher mishandled structured paraphrase
  (dotted paths, quote variants, YAML notation, string composition).
  Shipped `eval/metrics/grounding_v2.py` — a 5-label classifier
  (fabrication / structural_rephrase / composed_inference /
  scenario_fill / unsupported_tool) calibrated against a hand-graded
  set, with a rule cascade that tolerates faithful rephrasing and
  only flags genuine fabrications. RESULTS_SCHEMA / BENCH_SCHEMA
  bumped to 3; `grounding_failed` redefined as "fabrication present."
  The v2 metric inverted the v1 story (base 1.5B fabricates more than
  the fine-tunes, not less). See PROJECT.md decisions log 2026-05-19.
- **K8sGPT MCP `networkpolicies` upstream.** File against
  k8sgpt-ai/k8sgpt to add networkpolicy support to
  `list-resources`. Currently the
  `eval/scenarios/specs/network-policy-block-001.yaml` rubric
  is relaxed because the type isn't exposed. Re-tighten the
  rubric when the type lands.

**Decision gate after Phase 3:** does the data support continuing to
fine-tuning?

- If small generic models are already reliable enough: pivot to "ship a
  curated prompt template" and re-evaluate the project's value.
- If a clear hallucination gap exists between small and large: proceed to
  Phase 4 (training data construction).

---

## Phase 4: Trajectory Training Dataset

**Goal:** expert-curated multi-step training examples (trajectories)
anchored to a specific K8sGPT MCP version. Public on Hugging Face.

**Deliverable:** Hugging Face dataset with full provenance and version
pinning.

**Trajectory format per example:**

- System prompt (role + tool descriptions for the K8sGPT MCP version)
- Goal statement
- Sequence of (assistant tool call, tool result) pairs
- Final assistant conclusion
- Provenance metadata (source, K8sGPT version, scenario reference)

**Construction process:**

1. Generate seed trajectories from the Phase 2 scenarios using a strong
   model (Claude / GPT-4) with careful prompting. Manual review of each
   trajectory for correctness.
2. Hand-write trajectories for failure modes the seed model gets wrong.
3. Negative examples: trajectories where the model attempted a bad call
   (hallucinated tool name, wrong arguments) and was corrected. These
   teach the model to recover.
4. Vary surface details (namespaces, resource names, label values) to
   teach generalization rather than memorization.

**Coverage targets:**

- ~50% of examples on common failure modes from Phase 2
- ~25% on multi-step investigations (3+ tool calls before conclusion)
- ~15% on cases where the obvious first tool call is wrong (teaches
  better tool selection)
- ~10% on cases requiring synthesis of multiple tool results

**Target volume:** 500–2,000 trajectories for v0.1. Quality over volume.

### Phase 4 checklist

- [x] Trajectory format documented (`data/seed/FORMAT.md`,
      schema_version 1, OpenAI tool-use messages shape)
- [x] Seed-trajectory generation pipeline working
      (`data/seed/convert.py` takes an eval bench summary and
      emits trajectory JSONL; `data/seed/snapshot_tools.py`
      captures the K8sGPT MCP tools/list once per version).
      First seed file: `data/seed/v0/gpt-5.4-2026-05-12.jsonl`
      (29 trajectories — gpt-5.4's clean rubric runs from the
      2026-05-12 Shape B cut). Tools cache still empty until
      the snapshot script is run.
- [x] Per-trajectory review of the 29 seed trajectories. Auto-review
      via `data/seed/review.py` applied REVIEW.md's hard rules
      (schema/termination/rubric) and a token-level grounding-artifact
      heuristic. Result: 29/29 `accepted`, all with
      `grounding_failed_v1_artifact: true`. Residual unmatched facts
      across all trajectories are derived states (`NotReady`,
      `non-zero`), reasonable string compositions (`http://<pod>:80/healthz`),
      tool-name self-references (`list-resources`), or the known
      K8sGPT MCP networkpolicies gap (`default-deny`,
      `ingress-blocking`). No genuine fabrications found.
- [~] First 100 hand-reviewed trajectories. 29 reviewed seeds plus
      290 variants (10 per seed) = 319 trajectories on disk. The
      variants share their source's review_status because they are
      mechanical surface-detail substitutions, but a tightening review
      can re-stamp them. Hand-written trajectories (Phase 4 construction
      step 2) are still the gap to 100+ NEW seeds.
- [x] Generalization variation pipeline (surface-detail randomization).
      `data/seed/vary.py` substitutes namespace + primary resource
      names from curated pools, deterministically per
      (scenario_id, variant_idx), consistent across system prompt /
      goal / tool_call args / tool_result content / final
      conclusion. Output:
      `data/seed/varied/v0/gpt-5.4-2026-05-12-varied.jsonl` (10
      variants × 29 seeds = 290 trajectories, ~7.8 MB, zero
      substitution leakage).
- [x] Negative examples included.
      `data/seed/synthesize_negatives.py` produces 46 negative
      trajectories at v0 from two injection patterns:
        - wrong_resource_type (17 trajectories): injects
          `list-resources(resourceType=<typo>)` before the real
          call; the K8sGPT-shape `unsupported resource type` error
          response is reproduced verbatim from the 2026-05-12
          drill-in observation; the assistant follows with a short
          recovery message before the original trajectory runs.
        - hallucinated_tool_name (29 trajectories): injects a
          `get-pod` call (a plausible non-existent tool); MCP
          returns `unknown tool: get-pod`; recovery message names
          the real `get-resource` shape.
      All marked `provenance.source: "negative_synthetic"` and
      `review_status: "unreviewed"` — synthetic data needs a human
      pass before training, especially the recovery prose.
      Output: `data/seed/varied/v0/negatives-2026-05-12.jsonl`
      (~1.3 MB).
- [ ] Hugging Face dataset published (v0.1, pinned to a K8sGPT version).
      Upload recipe documented in `data/seed/README.md`; deliberately
      not scripted — first publication is a one-shot maintainer
      action. The corpus on disk (data/seed/v0/ + data/seed/varied/v0/)
      is ready to ship.
- [x] Dataset card with methodology, license, intended use
      (`data/seed/DATASET_CARD.md`, HF-compatible front matter,
      links to FORMAT.md / REVIEW.md / repo. Will become the HF
      dataset's README.md at upload time).
- [x] Blog post on dataset construction
      (`docs/blog/trajectory-dataset-construction.md`). Covers
      the format/shape choices, reusing eval-bench output as
      seeds, the review heuristic + grounding-artifact audit,
      the variation pipeline, negative-example synthesis, and
      honest limitations. ~400 lines, same tempo as the scenario-
      methodology blog. Includes a "How to use it" section with
      HF `datasets` snippets.

### Followups surfaced during Phase 4 prep

- **TrajectoryRecorder should persist the tools/list it saw.** The
  eval harness currently calls `client.list_tools()` at run time
  but doesn't save the result alongside the trajectory. Adding a
  `tools` field to the meta event would let Phase 4's converter
  ingest the exact tool schemas the model saw during the run, and
  would remove the need for an out-of-band `data/seed/tools/*.json`
  cache. Small change; defer to a quiet moment between bench runs
  so it doesn't perturb in-flight results.

---

## Phase 5: First Fine-Tuned Model

**Goal:** release `kubelm-edge` (1.5B) on Hugging Face, with reproducible
training pipeline.

> **Status: shipped 2026-05-14.** Originally framed as `kubelm-standard`
> (3B); retargeted to `kubelm-edge` (1.5B) on 2026-05-13 because the
> deployment story is "K8sGPT alongside a small model in a standalone
> or dev cluster", which argues for the edge tier as v0. Full rationale
> in PROJECT.md decisions log entries 2026-05-13 + 2026-05-14.
>
> **HF releases:**
> - [`rbentaarit/kubelm-edge-v0-lora`](https://huggingface.co/rbentaarit/kubelm-edge-v0-lora) — LoRA adapter (~152 MB)
> - [`rbentaarit/kubelm-edge-v0-GGUF`](https://huggingface.co/rbentaarit/kubelm-edge-v0-GGUF) — Q4_K_M (~940 MB)
>
> **Headline numbers** (full row at
> `eval/results/summaries/kubelm-edge-v0-2026-05-14.json`):
> 29/30 complete, 23/30 rubric, 21/30 ref_pass, 0 name + 0 arg
> hallucinations. Cleared the release minimum and stretch bars;
> landed within 1 point of `qwen2.5:7b` on rubric (23 vs 24) and
> complete (29 vs 30) at ~1/4 the deployment footprint.

**Deliverable:** Hugging Face model with weights, model card, and training
code in this repo.

**Approach (as executed):**

1. Pick base model based on Phase 3 results. Tool-use behavior in the
   base model matters as much as raw capability. **Chose
   `Qwen/Qwen2.5-1.5B-Instruct`** after a same-day 2026-05-13 baseline
   measurement against the 30-scenario library showed a real SFT
   foothold (8/30 complete, 10/30 rubric).
2. Supervised fine-tuning (SFT) on trajectories using QLoRA. Single A100
   per training run on RunPod or Modal. **Actual per-run cost: ~$0.20
   on community A100, ~$0.25 on secure A100 at $1.49/hr.**
3. Evaluate after each run against the Phase 1 eval harness on the
   Phase 2 scenarios. Track in a results log.
4. Quantize to GGUF (Q4_K_M baseline) using llama.cpp toolchain.
5. Release: LoRA adapter and merged GGUF formats both on Hugging Face.

**Quality bar for release** (locked in PROJECT.md 2026-05-13 against
the qwen2.5:1.5b baseline):

- Tool-name hallucination rate: lower than the base model on the eval.
- Argument hallucination rate: lower than the base model.
- Task completion rate: at least matching the base model.

If the model isn't measurably better than its base on hallucination
metrics, don't release. Iterate the data.

### Phase 5 checklist

- [x] Base model selected based on Phase 3 data + a same-day
      2026-05-13 baseline measurement of the candidate:
      `Qwen/Qwen2.5-1.5B-Instruct` for `kubelm-edge` v0. The
      original 2026-05-13 choice of `Qwen/Qwen2.5-3B-Instruct`
      (kubelm-standard v0) was revised later the same day — the
      deployment story is "standalone / dev cluster" which argues
      for the 1.5B edge tier as v0. 2026-05-13 baseline
      (`eval/results/summaries/shape-b-2026-05-13-qwen-1.5b.json`):
      8/30 complete, 10/30 rubric, 3/30 ref_pass, 0 name
      hallucinations, 2 arg hallucinations — a real SFT
      foothold. HF survey for K8s-specialized small models came
      up empty for this surface (sub-2B candidates are
      smaller-base / wrong-surface / low-adoption). Full
      rationale in PROJECT.md decisions log 2026-05-13.
- [x] Training scaffolding committed (NOT a training run):
      `training/configs/kubelm-edge-v0.yaml` (Unsloth QLoRA —
      base model Qwen 2.5 1.5B, dataset filter, LoRA rank 32,
      3 epochs, lr 2e-4, per_device_batch 8, paged AdamW 8-bit),
      `training/sft.py` (entry point; deferred heavy imports
      so `--dry-run` works without CUDA),
      `training/eval_checkpoint.py` (bench adapter — boots a
      llama_cpp server OR points at an existing OpenAI-compat
      backend, then runs the standard 30-scenario Shape B
      against it for direct comparison to the baseline rows),
      `training/README.md` (orientation + deployment footprint +
      cost model + how-to). Dry-run loads 319 records (29 seeds
      + 290 variants; negatives excluded for v0).
- [x] First training run completed end-to-end (rented A100; ~$0.25
      per run on secure cloud at $1.49/hr — community cloud at
      $0.79/hr was out of stock during the launch session).
      Two attempts at 3 epochs and 2 epochs respectively; attempt-2
      ships as v0 after the 3-epoch attempt over-trained
      (train_loss 0.01 vs 0.07).
- [x] Best checkpoint selected via eval (the 2-epoch attempt; full
      side-by-side at `eval/results/summaries/kubelm-edge-v0-attempt-1-2026-05-14.json`
      vs `eval/results/summaries/kubelm-edge-v0-2026-05-14.json`).
- [x] Quantized to GGUF — `kubelm-edge.Q4_K_M.gguf` (~940 MB).
- [x] Hugging Face release (v0, pinned to K8sGPT `0.4.32`):
      [`rbentaarit/kubelm-edge-v0-lora`](https://huggingface.co/rbentaarit/kubelm-edge-v0-lora) +
      [`rbentaarit/kubelm-edge-v0-GGUF`](https://huggingface.co/rbentaarit/kubelm-edge-v0-GGUF).
- [x] Model card with eval results, intended use, limitations
      (each HF repo has its own; the grounding-metric caveat is
      documented openly per the 2026-05-12 audit precedent).
- [x] **End-to-end integration validated**: K8sGPT operator in a
      kind cluster, with `kubelm-edge-v0` as the `localai` backend
      via host Ollama, produced a correct diagnosis of a
      `CreateContainerConfigError` pod (`Result` CR captured in
      session 2026-05-14). Validates the Phase 6 deployment story.
- [ ] Hyperparameter sweep (5–10 runs) — deferred to a later
      improvement-loop cycle (Phase 7)
- [ ] Blog post on the fine-tuning process and results

### Post-v0 iteration log (v0.1 / v0.2 / v0.3)

Iteration on the shipped `kubelm-edge` model + the eval harness, not a
new phase. Full detail in the PROJECT.md decisions log.

- **v0.1 (data diversity) — negative, not released.** Added a second
  generator (qwen2.5-7b, the reference target) to the corpus to close
  the apparent `ref_pass` gap. A recipe sweep (1-epoch, lr-1e-4) was
  also negative. The "gap" then turned out to be a metric artifact:
  after `reference_calls` v2, v0's true ref_pass is 31/33 — at parity
  with qwen2.5-7b (32). v0 already matches/beats qwen2.5-7b on every
  metric at ~1/4 the footprint; the core thesis is validated.
- **v0.2 (Qwen2.5-1.5B retrain on corrected corpus) — overfit, not
  released.** Trained on the v0.2 corpus (561 records, corrected system
  prompt baked in, pod-insufficient-cpu corrective seed added). Train
  loss bottomed at 0.024 — same overfit signal as v0.1's failed
  3-epoch run. Result: rubric 23 (regressed from v0+prompt's 29),
  schema 35/35 (perfect), fabs 4. The free corrected prompt at inference
  beats the retrain on the headline metric. Not released.
  - Corrected root-cause **system prompt** (commit `b3bb99f`) is the
    durable win from this cycle: rubric 24→29, fabs →11, narrative
    33/33 at inference on the shipped v0 GGUF — no retrain needed.
  - **Base-model pivot to Qwen3.5-2B**: bake-off then no-think
    confirmation showed Qwen3.5-2B holds up no-think (unlike
    Qwen3-1.7B, which collapsed) and beats untrained Qwen2.5-1.5B on
    every axis (ref 31 vs 6, rubric 19 vs 8, **0 fabrications vs 59**).
    Pivot blocked at the GPU gate due to a None-pollution bug in
    Unsloth's Qwen3.5 tokenizer path; fixed in v0.3.
- **v0.3 (Qwen3.5-2B QLoRA) — SHIPPED 2026-05-27.**
  [`rbentaarit/kubelm-edge-v0.3-GGUF`](https://huggingface.co/rbentaarit/kubelm-edge-v0.3-GGUF) +
  [`rbentaarit/kubelm-edge-v0.3-lora`](https://huggingface.co/rbentaarit/kubelm-edge-v0.3-lora).
  Two render-fix mitigations (restore base chat template + regex-strip
  None-param pollution) gated on `restore_base_chat_template: true`.
  1 epoch on the v0.2 corpus, train_loss 0.331 (no overfit), ~50 min
  on 1× H100 SXM (~$3). Served via `llama-server --jinja -c 16384`
  with `chat_template_kwargs: {enable_thinking: false}`.

  Full bench result (35 scenarios, K8sGPT v0.4.32, MCP 2025-03-26):

  | model | rubric | ref | fabs | schema | complete |
  |---|---|---|---|---|---|
  | qwen2.5-7b (reference) | 28/35 | 28/35 | 8 | 34/35 | 33/35 |
  | kubelm-edge-v0 + prompt | 29/35 | 27/35 | 21 | 32/35 | 33/35 |
  | **kubelm-edge-v0.3** | **32/35** | **32/35** | **3** | **35/35** | **35/35** |

  Beats qwen2.5-7b on every metric at ~1/3 the footprint. Zero
  arg/name hallucinations. Digest:
  `eval/results/summaries/shape-d-2026-05-27.json`.

  Serving constraint: ollama 0.23.1's `qwen3next` loader rejects this
  GGUF; use `llama-server`. Revisit when ollama's Qwen3.5 loader
  stabilises.
- **0.8B ultra-edge (Qwen3.5-0.8B) — RELEASED as the 1-epoch keeper**
  (`rbentaarit/kubelm-qwen3.5-0.8b-v1`, 2026-06-01). The untrained
  bake-off (`651e7952`) was schema-perfect / hallucination-free out of
  the box but rubric 19. **1 epoch** (`1f15dde3`) is the keeper —
  rubric **24**, ref **34** (beats v0.3 and qwen2.5-7b on ref),
  complete 31, fabs 14, schema 34 — at **517 MB / ~0.9 GB RAM**.
  **2 epochs** (`3f404d53`) overfit (loss 0.016): grounding improved
  (fabs 3) but rubric collapsed back to untrained (19). A **1.5-epoch
  sweet-spot** run (`67f8376d`, 2026-06-01) tested whether the
  reasoning↔grounding trade had a hump between the endpoints — it did
  **not**: fabs improved (14→9) but rubric stayed flat (24) and
  completion regressed (31→25), a monotonic slide along the same curve.
  It **failed the release gate** (must beat 1ep on both rubric and fabs)
  and was not shipped; the remaining lever for a future version is
  lower LR at 1 epoch, not more epochs. The gap to v0.3 (24 vs 32) is
  **model capacity, not recipe**; judged within its CPU bracket the
  1-epoch model is a legitimate bottom rung, not meant to rival v0.3.
  Summary `eval/results/summaries/kubelm-0.8b-finetune-2026-05-29.json`.

### Tier ladder — one CPU-only family across a resource spectrum

kubelm is **not** "one best model with weaker fallbacks." It is a
single **CPU-only** family spanning a resource spectrum: a user picks
the model that fits their hardware, from the smallest local box up to a
dev machine. Each tier is judged on **fitness for its own resource
bracket**, not against the tier above.

| tier | model | GGUF | serving RAM¹ | rubric | step @2-core x86² | serving |
|---|---|---|---|---|---|---|
| ultra-edge | `kubelm-qwen3.5-0.8b-v1` | 517 MB | **~0.9 GB** | 24/35 | ~16–32 s | llama-server |
| edge | `kubelm-qwen2.5-1.5b-v1` | 940 MB | ~1.1 GB (est) | 29/35³ | ~20–40 s (est) | ollama or llama-server |
| edge+ | `kubelm-qwen3.5-2b-v1` | 1.2 GB | **~1.6 GB** | 32/35 | ~29–55 s | llama-server |

¹ True serving footprint (`--no-mmap` RSS) at `-c 16384` on real x86
Linux — measured for 0.8B/2B, interpolated for 1.5B. The hybrid
linear-attention KV cache is compact; add ~0.5 GB compute headroom for
a ~4 K-token prompt. **The 8 GB/4 GB figures previously documented were
~5× too conservative — every tier fits a 4 GB node.**
² Per-step latency on a **dedicated** x86 Linux 2-core / 4 GB pod
(typical → heavy prompt; `llama-bench -ngl 0 -t 2`). Full investigation
~1–4 min. More cores scale ~linearly. **These are a dedicated-vCPU
reference, NOT a guarantee — host variance is ~10× and dominates the
tier choice:** two same-flavor RunPod CPU pods differed ~7–10× (fast
modern x86 vs a throttled/oversubscribed host), so burstable/contended
K8s nodes degrade sharply. RAM (host-independent) is unaffected. The
1.5B latency is **estimated** (its run landed on the throttled host).
Data: `eval/results/summaries/cpu-latency-2026-05-29.json`.
³ v0 rubric is with the corrected prompt at inference (fabs 21).

**RAM is not the gate** — all tiers fit ~2 GB. Pick by: **latency**
(0.8B fastest, ~½ the 2B's per-step), **quality** (2B best rubric), and
**serving layer** (v0/1.5B run on ollama; the Qwen3.5 tiers need
llama-server). Latency surprise: the 2B (Qwen3.5 hybrid
linear-attention) processes prompts faster *per parameter* than the
1.5B (Qwen2.5 dense), so the ladder is not strictly monotonic in
params.

The Qwen2.5-1.5B line (v0) is not actively retrained on the same
cadence as the main Qwen3.5 line — it gets a new release when there
is a specific improvement (corpus addition, prompt fix, recipe change)
that measurably moves its metrics. Don't retrain it speculatively.

---

## Phase 6: K8sGPT Integration

**Status: COMPLETE (2026-05-29).** Chart (`deploy/helm/kubelm/`)
deploys kubelm CPU-only behind an OpenAI-compatible endpoint for
K8sGPT, validated end-to-end on kind (chart-deployed model drove a real
K8sGPT-MCP investigation to a correct conclusion). Managed-cluster pass
skipped; screencast optional. **CPU+RAM envelope: DONE (2026-05-29)** —
measured on a real x86 Linux 2-core/4 GB node (not kind-on-Mac, which
was a pathological ~10× outlier). Key correction: serving RAM is ~5×
lower than documented (0.8B ~0.9 GB, 2B ~1.6 GB at `-c 16384`) — **every
tier fits a 4 GB node; CPU/latency, not RAM, is the constraint.** Real
2-core latency: 0.8B ~16–32 s/step, 2B ~29–55 s/step (full
investigation ~1–4 min). Recommended pod specs + data in
`eval/results/summaries/cpu-latency-2026-05-29.json`; chart resource
defaults right-sized to match.

**Goal:** Helm chart that deploys kubelm + inference engine alongside
K8sGPT in a real cluster.

**Deliverable:** `deploy/helm/kubelm/` chart, plus deployment guide.

**Architecture:**

- Inference server (llama.cpp server, vLLM, or Ollama) hosting the model
- Service exposing OpenAI-compatible endpoint inside the cluster
- K8sGPT configured to use this internal endpoint as its `customrest`,
  `ollama`, or `localai` backend
- Optional: NetworkPolicy restricting model access to K8sGPT only

**Sizing guidance documented** (the CPU-only resource spectrum — see the
"Tier ladder" section above; `deploy/helm/kubelm/values.yaml` carries the
presets):

- ultra-edge: Qwen3.5-0.8B, ~2–3 GB RAM — smallest/most constrained local
- edge: Qwen2.5-1.5B (v0), ~4 GB — constrained local / ollama-friendly
- edge+: Qwen3.5-2B (v0.3), ~8 GB — laptop / local dev (chart default)

**Test:** deploy to kind + a real managed K8s cluster (EKS / GKE / AKS).
Verify K8sGPT correctly routes to kubelm and the integration produces
sensible end-to-end behavior on the eval scenarios.

### Phase 6 checklist

- [x] Helm chart skeleton (`deploy/helm/kubelm/`; helm lint clean)
- [x] Inference server deployment working — verified on kind: pod Ready,
      `/v1/models` lists `kubelm-edge`, a K8sGPT-style request returns a
      valid `list-resources` tool call (`finish_reason: tool_calls`)
- [x] K8sGPT integration tested end-to-end on kind — chart-deployed
      kubelm (v0.3, CPU, no-think) drove a real K8sGPT-MCP investigation
      on a seeded `configmap-missing` scenario to a correct conclusion
      (rubric passed, refcalls passed, schema 2/2, complete; ~48 s/step
      CPU 2B — needed `--timeout` raised, see below).
- [~] Tested on a managed K8s cluster (EKS/GKE/AKS) — **skipped**
      (2026-05-29): the kind e2e proves the integration; a managed-cluster
      pass is deferred and not a Phase 6 blocker. Revisit if a real
      deployment needs it.
- [x] Sizing guidance documented (`values.yaml` tier presets + guide)
- [x] Deployment guide in `docs/deploying-kubelm-with-k8sgpt.md`
- [ ] Demo screencast (optional but high-value)
- [ ] Blog post on the integration

---

## Phase 7: Continuous Model Improvement Loop

**Goal:** make the small CPU-only models **we have already shipped**
(0.8B / 1.5B / 2B) as capable as the much larger models they're
benchmarked against — local 7B+ and frontier cloud — by fine-tuning,
**not** by adding parameters. This phase deliberately does **not** build
bigger tiers: `kubelm-standard` (3B) and `kubelm-pro` (7–8B) are dropped
(decided 2026-06-11). Instead it turns the by-hand iteration the project
already ran (v0.1 → v0.2 → v0.3, the 0.8B sweet-spot probe) into a
standing, eval-gated **improvement loop** that keeps pushing each existing
small tier up the reliability curve.

The bar to beat is fixed and external — the larger reference models in the
Phase 3 baseline. `kubelm-qwen3.5-2b-v1` already clears it (rubric 32 vs
qwen2.5-7b's 28); the loop's job is to (a) keep it there as the scenario
library gets harder, and (b) pull the smaller tiers up toward the same
standard (0.8B is rubric 24, 1.5B is 29). **The highest-value win is the
*smallest* model matching a 7B** — that is the project thesis at its
sharpest.

This is a **human-in-the-loop, static-release** cadence — never online or
continuous fine-tuning (PROJECT.md non-goal, line 288). Every turn is an
explicit, version-pinned release decision gated on measured eval results.

**Deliverable:** a repeatable runbook for the loop, plus the *improved
re-releases* of the existing tiers it produces over time, each republished
against the same large-model baseline.

**The loop (each turn):**

1. **Bench** the current family against the full scenario library *and*
   the larger reference models — eval-first (PROJECT.md commitment 1). The
   gap to the large models is the number the loop is trying to close.
2. **Surface failures** from any of four inputs:
   - **Eval-surfaced weaknesses** — failing or newly added scenarios that
     expose a gap (the v0.1 → v0.3 discovery engine).
   - **Deployment feedback** — real K8sGPT-MCP trajectories from deployed
     kubelm (Phase 6 is COMPLETE, so this input now exists), captured back
     as new eval scenarios / training rows.
   - **Base-model re-survey** — the best base *at a given small size*
     drifts as the landscape moves (the v0.3 Qwen3.5-2B pivot). Re-survey
     the 0.8B / 1.5B / 2B bases (not bigger ones); the eval-first method
     keeps it cheap (untrained bake-off + no-think confirmation **before**
     any GPU spend).
   - **K8sGPT version drift** — a new K8sGPT MCP surface re-pins the
     dataset, refreshes scenarios, and triggers a versioned retrain. (This
     is the "K8sGPT version tracking" ongoing item, wired into the loop as
     a trigger.)
3. **Pick the lever** for the weakness: add/repair training data,
   re-survey the base, or tune the recipe (LR / epochs — the 0.8B work
   showed the remaining lever there is *lower LR at 1 epoch*, not more
   epochs). Bias toward one change per turn so the eval delta is
   attributable.
4. **Retrain** the affected tier(s) — single rented GPU, per the Phase 5
   recipe and the RunPod workflow.
5. **Gate against the incumbent.** Ship a re-release only if the candidate
   beats the prior release on the locked metrics (rubric **and**
   fabrications) and stays at/above the large-model baseline; otherwise
   **publish the non-improvement as a negative result** — never hide it
   (PROJECT.md "never cherry-pick eval results").
6. **Re-release or record**, then republish the comparison against the
   larger reference models so the "small matches big" claim stays current.

**Strategy notes:**

- **Improve the models we have, don't add bigger ones.** A smaller model
  reaching the large-model bar is worth more to the CPU-only deployment
  story than a new heavier tier that needs more hardware.
- Homogeneity is the default: same dataset and training recipe across the
  existing tiers keeps maintenance manageable. The loop only diverges a
  tier's base or recipe when the eval delta justifies it (step 3).
- **Base model per size is not fixed** (but the *set of sizes* is). Re-
  survey the 0.8B / 1.5B / 2B bases before each training run; v0.3's pivot
  is the precedent.
- The smallest tier is the highest-value target: closing the 0.8B's gap to
  a 7B (currently rubric 24 vs 28) proves the thesis harder than polishing
  the 2B that already wins.
- Keep the Helm chart's tier presets (`values.yaml`) in sync as re-releases
  land.

### Phase 7 checklist

- [x] Loop documented as a repeatable runbook
      (bench → surface → lever → retrain → gate → re-release/record):
      `docs/improvement-loop.md` (2026-06-11)
- [x] Deployment-feedback intake wired: a path from Phase 6 K8sGPT-MCP
      trajectories into new scenarios / training rows (2026-06-11).
      The agent persists per-request trajectories behind
      `KUBELM_TRAJECTORY_DIR` (chart toggle `agent.trajectories.enabled`,
      emptyDir or PVC; needs an agent image rebuild ≥ 0.2.0);
      `data/seed/ingest_deployed.py` converts harvested files into
      FORMAT.md records (`provenance.source: deployed_agent`,
      offline-scored termination/grounding/schema) and emits commented
      scenario-spec stubs for the human authoring workflow.
      `data/feedback/` is gitignored — deployed trajectories hold real
      cluster data and only enter a tracked corpus through review.
- [x] Every existing tier re-benchmarked against the large-model baseline
      each cycle (the gap to 7B+ is the tracked metric; recurring —
      cycle 1 done 2026-06-11). Standing models-file:
      `eval/scenarios/benchmarks/tier-ladder.yaml`; digest
      `eval/results/summaries/tier-ladder-2026-06-11.json`. Cycle-1
      gaps (rubric, same cut, post-rubric-audit): 0.8B −2 (25 vs 27),
      1.5B 0 (27 vs 27, fabs 20 vs 4), 2B +6 (33 vs 27). The 0.8B's
      one errored run is a hard non-termination on hpa-no-metrics-001
      (>65k-token trajectory at three context windows) — a named
      training target for the next turn.
- [ ] Scenario library grown when a cycle surfaces a coverage gap: new
      specs authored from deployment-feedback stubs
      (`ingest_deployed.py --scenario-stubs-dir`) or eval-surfaced
      failure families, through the standard validation workflow
      (35 scenarios as of 2026-06-11). Methodology rule: an addition
      changes the denominator, so the full ladder AND the reference
      models are re-benched in the same cut — rubric counts are never
      compared across library versions. See "Growing the scenario
      library" in `docs/improvement-loop.md`.
- [ ] 0.8B ultra-edge pulled toward the 7B bar (current gap: rubric 24
      vs 28). Next lever prepped: lr 1e-4 @ 1 epoch
      (`training/configs/kubelm-qwen3.5-0.8b-lowlr.yaml`, dry-run clean;
      epoch axis exhausted by the 1/1.5/2-epoch probes). GPU run awaits
      maintainer approval.
- [ ] An improved re-release of a tier shipped through the gate — or the
      non-improvement published as a negative result
- [ ] Helm chart tier presets kept in sync with re-releases
- [ ] Blog post on closing the small-vs-large reliability gap

---

## Ongoing throughout all phases

These are not phases — they happen continuously.

- **K8sGPT version tracking.** When K8sGPT ships a new version with MCP
  surface changes, evaluate impact. If material, plan a versioned kubelm
  release that pins to the new K8sGPT.
- **Public shipping cadence.** Something visible at regular intervals,
  even if small.
- **Community engagement.** Participate in K8sGPT issues and discussions.
- **Conference submissions.** KubeCon / KCD CFPs. Methodology talks count.

---

## What's NOT on the roadmap

- A web dashboard / UI (Helm chart + CLI is enough)
- Multi-language support (English only)
- Continuous learning / online updates (static releases only)
- Custom tool surfaces beyond K8sGPT's MCP server
- Snapshot-diagnosis prose generation (a different project; not this one)
- Replacing or competing with K8sGPT itself
- Additional infrastructure beyond GitHub, Hugging Face, and blog posts.
  No Discord, no separate website, no newsletter.

Adding any of these would expand scope. Don't.
