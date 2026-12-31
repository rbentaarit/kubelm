# RunPod training recipe

CLI-driven training on a rented GPU, proven on the v0.1 run (2026-05-20,
runpodctl 2.3.0) and extended by the 0.8B runs (2026-05-29). **Every run
costs money: get explicit approval first**, and preflight per AGENTS.md
"Effort policy". Prices and stock below are from those dates; re-check.

## Rules that save money

- **Create pods with `--template-id`, never raw `--image`.** Raw-image
  pods never become reachable over SSH.
- **Use the torch 2.8 template** (`runpod-torch-v280`). Torch 2.4 breaks
  the Unsloth import (`torch._inductor` has no attribute `config`).
- **Use `--cloud-type SECURE`.** Community nodes can sit at "pod not
  ready" for 15-20 minutes; secure was ~$0.03/hr more.
- **Qwen3.5 bases need an H100.** Their linear-attention layers run on
  the pure-torch fallback: ~90 s/step on H100, 347 on A40, 270 on RTX
  2000 Ada. Qwen2.5 bases run fine on an RTX 6000 Ada (~24 s/step).
- **Do not install `flash-linear-attention` or `causal-conv1d`.** The
  build succeeds, then the binary is broken (Ada) or crashes mid-train
  (Hopper). If present: `uv pip uninstall flash-linear-attention fla-core
  causal-conv1d`.
- **Check the balance first** (`runpodctl user`, `clientBalance`).
  "Exited by Runpod" mid-run means the credit ran out.
- **Set `--terminate-after` generously at creation.** It cannot be
  extended later, and a stopped pod often cannot restart.

## Steps

```bash
# 0. The pod clones origin/main, so the config must be pushed
#    (needs its own approval).
git fetch origin && git cat-file -e origin/main:training/configs/<config>.yaml

# 1. Check template and GPU availability.
runpodctl template list --type official
runpodctl gpu list

# 2. Create the pod. If TERM_AT is empty the pod has NO auto-terminate.
#    macOS date: use separate flags (-v+3H -v+30M), not -v+3H30M.
TERM_AT=$(date -u -v+4H +%Y-%m-%dT%H:%M:%SZ); echo "$TERM_AT"
runpodctl pod create \
  --name <run-name> \
  --template-id runpod-torch-v280 \
  --gpu-id "<gpu id from step 1>" \
  --container-disk-in-gb 60 --volume-in-gb 20 \
  --cloud-type SECURE \
  --terminate-after "$TERM_AT"
runpodctl pod list          # note the pod id
PID=<pod-id>

# 3. Wait for SSH, then read the IP and port.
until runpodctl ssh info "$PID" 2>/dev/null | grep -q '"port"'; do sleep 5; done
runpodctl ssh info "$PID"
IP=<ip>; PORT=<port>
pod() { ssh -i ~/.runpod/ssh/runpodctl-ssh-key -o StrictHostKeyChecking=no "root@$IP" -p "$PORT" "$@"; }

# 4. Clone (the repo is public, no token needed).
pod "cd /workspace && git clone -q https://github.com/rbentaarit/kubelm.git && cd kubelm && git log --oneline -1"

# 5. runpod_setup.sh hardcodes the v0 base model and config. Retarget both.
pod "cd /workspace/kubelm && sed -i -e 's|^BASE_MODEL=.*|BASE_MODEL=\"<hf-base-model>\"|' \
  -e 's|kubelm-edge-v0\.yaml|<config>.yaml|g' training/runpod_setup.sh"

# 6. Setup. GH_TOKEN is a dummy because the clone is done.
pod "cd /workspace/kubelm && GH_TOKEN=x HF_TOKEN=$HF_TOKEN nohup bash training/runpod_setup.sh > /workspace/setup.log 2>&1 &"
pod "grep -aE 'bootstrap complete|smoke-test:|Traceback' /workspace/setup.log"   # want: smoke-test: PASS

# 7. Smoke-test the real config, and do the box checks in its header.
pod "cd /workspace/kubelm && uv run python training/sft.py \
  --config training/configs/<config>.yaml --out /workspace/runs/smoke --smoke-test"

# 8. Train.
pod "cd /workspace/kubelm && nohup uv run python training/sft.py \
  --config training/configs/<config>.yaml --out /workspace/runs/<run-name> > /workspace/train.log 2>&1 &"

# 9. Convert and quantize.
pod "cd /workspace/kubelm && bash training/runpod_finalize.sh /workspace/runs/<run-name>"

# 10. Download, and check the files before deleting anything.
mkdir -p ~/<run-name>-artifacts
scp -i ~/.runpod/ssh/runpodctl-ssh-key -P "$PORT" \
  "root@$IP:/workspace/runs/<run-name>/kubelm-edge.Q4_K_M.gguf" ~/<run-name>-artifacts/
scp -i ~/.runpod/ssh/runpodctl-ssh-key -P "$PORT" -r \
  "root@$IP:/workspace/runs/<run-name>/adapter" ~/<run-name>-artifacts/

# 11. Delete the pod and confirm it is gone.
runpodctl pod delete "$PID"
runpodctl pod list
```

Then bench the GGUF **locally**: RunPod cannot run kind. Serving flags are
in the header of `eval/scenarios/benchmarks/tier-ladder.yaml`.

## Monitoring

Report progress about every 5 minutes, and say when a milestone finishes.
Watch for failure as well as progress:

- Grep for `Traceback|Error|OOM|Killed|FAIL|error:` alongside the step
  counter.
- Use `pgrep -f sft.py` to detect completion. Python `print()` output is
  buffered under `nohup`, so the last lines can appear late.

## Several configs on one pod

Run train and finalize for each config in sequence from one `nohup`
script, printing a marker line after each phase. llama.cpp is built only
once. Copy each GGUF before the next run if output directories are shared.
