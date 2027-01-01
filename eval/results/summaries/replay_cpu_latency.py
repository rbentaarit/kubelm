"""CPU latency per step, from requests recorded in a bench.

Sends each recorded turn of one model again, with the recorded history, to a
llama-server that runs on the CPU only, and times it. Every fifth scenario by
id is replayed. No cluster and no K8sGPT needed. Run nothing else meanwhile.

    llama-server -m <model>.gguf --port 8189 --jinja -c 32768 -np 1 -ngl 0 --device none
    PYTHONPATH=. uv run python eval/results/summaries/replay_cpu_latency.py 8189 BENCH_ID MODEL
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

from eval.results.summaries.probe_first_move import TOOLS
from eval.runner.backend import ToolCall
from eval.runner.loop import _serialize_tool_calls, _tool_message_content
from eval.runner.openai_backend import OpenAICompatBackend


def replay(backend: OpenAICompatBackend, trajectory: Path) -> list[float]:
    meta, *events = map(json.loads, trajectory.read_text().splitlines())
    messages = [
        {"role": "system", "content": meta["system_prompt"]},
        {"role": "user", "content": meta["goal"]},
    ]
    latencies = []
    for e in events:
        if e["kind"] == "assistant":
            latencies.append(backend.chat(messages, TOOLS).latency_ms / 1000)
            calls = [ToolCall(c["id"], c["name"], c["arguments"]) for c in e["tool_calls"]]
            messages.append(
                {
                    "role": "assistant",
                    "content": e["text"] or None,
                    "tool_calls": _serialize_tool_calls(calls),
                }
            )
        elif e["kind"] == "tool_result":
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": e["tool_call_id"],
                    "content": _tool_message_content(e["content"]),
                }
            )
    return latencies


def main(port: str, bench_id: str, model: str) -> None:
    summary = json.loads(Path(f"eval/results/benchmarks/{bench_id}/summary.json").read_text())
    runs = {r["scenario"]: r["run_id"] for r in summary["runs"] if r["model"] == model}
    backend = OpenAICompatBackend(
        base_url=f"http://127.0.0.1:{port}/v1",
        model=model,
        chat_template_kwargs={"enable_thinking": False},
        timeout=600,
    )
    steps = {
        s: replay(backend, Path(f"eval/results/{runs[s]}/{s}/trajectory.jsonl"))
        for s in sorted(runs)[::5]
    }
    every = [x for xs in steps.values() for x in xs]
    print(
        json.dumps(
            {
                "model": model,
                "steps": len(every),
                "mean_s_per_step": round(statistics.mean(every), 2),
                "median_s_per_step": round(statistics.median(every), 2),
                "seconds_by_scenario": {s: [round(x, 2) for x in xs] for s, xs in steps.items()},
            },
            indent=1,
        )
    )


if __name__ == "__main__":
    main(*sys.argv[1:4])
