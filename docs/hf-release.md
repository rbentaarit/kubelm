# Hugging Face release recipe

Used for the v0.3 release (2026-05-27, huggingface_hub 1.16.4). Uploads
are a maintainer decision: never run one without explicit approval in the
current conversation, and only after the gate in
`docs/improvement-loop.md` passes.

## Naming

`kubelm-<base>-<size>-v<n>`, e.g. `kubelm-qwen3.5-2b-v1`.

- Bump `v<n>` for every retrain that ships; keep base and size.
- Tier nicknames (ultra-edge 0.8B, edge 1.5B, edge+ 2B) are for prose,
  not repo names.
- One repo per model: the `*.Q4_K_M.gguf` file at the root and the LoRA
  adapter under `adapter/`. No separate `-GGUF` or `-lora` repos.
- Older names (`kubelm-edge-v0.3`, ...) are historical; don't rewrite
  them in past records.

## Auth

`HF_TOKEN` is read-only. The write token is `HF_WRITE_TOKEN`, set in the
gitignored `.envrc` (run `direnv allow .` after editing it). The `hf` CLI
is not installed globally; run it through `uvx`.

## Commands

From the repo root:

```bash
# create the repo (once per model)
direnv exec . bash -c 'export HF_TOKEN="$HF_WRITE_TOKEN" && \
  uvx --from huggingface_hub hf repo create rbentaarit/<repo> --type model'

# upload one file
direnv exec . bash -c 'export HF_TOKEN="$HF_WRITE_TOKEN" && \
  uvx --from huggingface_hub hf upload rbentaarit/<repo> <local-file> <remote-name>'

# upload the adapter directory
direnv exec . bash -c 'export HF_TOKEN="$HF_WRITE_TOKEN" && \
  uvx --from huggingface_hub hf upload rbentaarit/<repo> <local-dir>/ adapter'

# dataset repos: add --repo-type dataset
```

A 1.2 GB GGUF takes about 3-5 minutes on home broadband. Each upload
prints a commit URL; open it to verify.

## Model card

Use the same six metrics in the same order on every card: rubric,
ref_calls, fabrications, schema, termination==complete,
narrative_inconsistencies. State the scenario count, the K8sGPT version
and the limitations.
