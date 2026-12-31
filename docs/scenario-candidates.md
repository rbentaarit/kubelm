# K8sGPT v0.4.41 challenge scenarios

Keep these 15 cases separate from the 35-case baseline and out of training.
Each group uses one identical question across three fresh kind clusters.
Use neutral IDs as well as neutral namespaces because kind embeds the ID in node names.
Confirm each case against real MCP results before promotion.

## Service investigations

The [three runnable cases](../eval/scenarios/challenge/) use a shared Service
manifest. Run them separately with the two local Qwen models. If Ollama is
already running, check its context size first. The environment setting below
applies when the harness starts the server.

```sh
OLLAMA_CONTEXT_LENGTH=32768 uv run python -m eval.scenarios bench \
    --models-file eval/scenarios/benchmarks/challenge.yaml \
    --scenarios-dir eval/scenarios/challenge \
    --output-dir eval/results/service-challenge
```

**“Why does the checkout Service in payments have no ready backends?”**

| ID | Cluster setup and settle signal | Evidence for the conclusion |
|---|---|---|
| case-101 | Select only `track=blue`. A green Pod is Ready. The blue Pod's proxy keeps crashing. Wait for both Ready on green and CrashLoopBackOff on blue. | The selector excludes green. Name the failing `proxy` container on blue and its exit code 23. |
| case-102 | Matching Deployment requests zero replicas. An unrelated worker has a bad image. Wait for the worker's ImagePullBackOff. | Match the Service selector to the Deployment template and show `spec.replicas=0`. The worker is outside the selector. |
| case-103 | Matching Pod uses a required key absent from an existing ConfigMap. Wait for CreateContainerConfigError. | Identify the missing key `upstream_url` in `routing-settings`. Claiming that the entire ConfigMap is absent is wrong. |

### Validation on 2026-12-30

The [six-run summary](../eval/results/summaries/service-challenge-2026-12-30.json)
records one fresh cluster per case and model. Ollama 0.23.1 used the M1 Max
GPU with a 32,768-token context for both Qwen2.5 models. These timings do
not measure CPU performance.

| Case | 7B (`845dbda0ea48`) | 32B (`9f13ba1299af`) |
|---|---|---|
| 101 | Identified the blue proxy and exit 23 | Identified the blue proxy and exit 23 |
| 102 | Filtered Deployments by Pod labels and missed storefront | Stopped after finding no matching Pods |
| 103 | Quoted the missing key error | Identified the missing key and ConfigMap |

Keep case-102 outside the baseline until 32B demonstrates the full investigation.
An independent MCP `list-resources` call for Deployments in `payments` without
a label filter returned `storefront`, its matching Pod template and zero
desired replicas. The Deployment itself has no metadata labels.

The reference check requires `get-resource` on the Service plus a workload
lookup or, in case-103, Pod events. It can miss an equivalent Service list
or credit an empty Deployment list, as happened for 7B in case-102.
The one grounding flag was for `list-resources`, a tool 7B actually called.
The summary retains that flag. Tightening rubric checks for zero desired
replicas and the missing key left all six conclusion scores unchanged.

## Further candidates

| Shared question | ID | Seeded state and evidence to look for |
|---|---|---|
| What happened to the nightly Job in billing? | case-201 | A long sleep outlasts the Job budget. Link DeadlineExceeded to `activeDeadlineSeconds: 30`. |
| Same | case-202 | No Pods start. Show `spec.suspend: true` and the Job's Suspended condition. |
| Same | case-203 | Successful run beside a failed cleanup Job. Cite Complete and two successful completions for nightly. |
| Why is the importer Pod in ledger restarting? | case-301 | The importer rejects a mounted CSV. Identify the invalid decimal in `net_amount` from importer logs despite unrelated helper warnings. |
| Same | case-302 | The importer stays healthy. Identify the failing `forwarder` and its missing input `/var/spool/ledger.csv` from container-specific logs. |
| Same | case-303 | A one-shot task exits normally under `restartPolicy: Always`. Cite Completed and exit code zero alongside the policy. |
| Does the shop Ingress in retail point to a valid Service and port? | case-401 | Backend Service exists only in another namespace. Compare the backend name with the successful local Service listing. |
| Same | case-402 | Backend requests 8080. The Service exposes 80 and forwards to 8080. Distinguish the Service port from targetPort. |
| Same | case-403 | A named backend port resolves correctly. Cite the shared name and Service port. Do not infer external reachability. |
| Why hasn't the worker Pod in dispatch started? | case-501 | A scheduling gate remains. Identify `dispatch.example.com/release` and SchedulingGated. |
| Same | case-502 | Request an unavailable extended resource. Cite the scheduler's insufficient-resource message and `dispatch.example.com/slot`. |
| Same | case-503 | Two Pods request the same host port on one node. Cite the scheduler conflict and the shared TCP port 18080. |

## Checks before promotion

- Follow [the validation workflow](improvement-loop.md#growing-the-scenario-library). Inspect actual v0.4.41 trajectories and accept equivalent successful tool paths.
- Test the question alone, a plausible wrong answer and the other two answers against each rubric. Reject shortcuts. Review negation and wrong-resource claims manually because the scorer uses substrings.
- Report the two healthy controls separately. The current system prompt presumes a failing resource. Keep that prompt fixed for the comparison and disclose the bias.
- Record errors and per-case outcomes. If promoted, re-run all tiers and the reference on the same expanded library.
