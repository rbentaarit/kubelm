"""First-move probe: does showing the tool definitions change the calls?

Asks a llama-server model for its first turn on every scenario question,
once with the K8sGPT tool definitions in the prompt (as at inference) and
once without (as `training/sft.py` rendered them up to v1). No cluster and
no K8sGPT needed. Output is raw: llama-server's argument checking, which
real runs go through, is bypassed.

    llama-server -m <model>.gguf --port 8189 --jinja -c 32768 -np 4
    PYTHONPATH=. uv run python eval/results/summaries/probe_first_move.py 8189
"""

from __future__ import annotations

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

import requests

from eval.runner.loop import DEFAULT_SYSTEM_PROMPT
from eval.scenarios import Scenario, load_scenarios

KINDS = {"pod", "pods", "deployment", "service", "job", "cronjob", "statefulset", "daemonset"}
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": t["name"],
            "description": t["description"],
            "parameters": t["input_schema"],
        },
    }
    for t in json.loads(Path("data/seed/tools/0.4.41.json").read_text())
]


def first_calls(url: str, show_tools: bool, scenario: Scenario) -> list[tuple[str, dict[str, str]]]:
    body = {
        "messages": [
            {"role": "system", "content": DEFAULT_SYSTEM_PROMPT},
            {"role": "user", "content": scenario.goal},
        ],
        "chat_template_kwargs": {"enable_thinking": False},
    }
    if show_tools:
        body["tools"] = TOOLS
    prompt = requests.post(f"{url}/apply-template", json=body, timeout=60).json()["prompt"]
    request = {"prompt": prompt, "temperature": 0, "n_predict": 700}
    text = requests.post(f"{url}/completion", json=request, timeout=300).json()["content"]
    return [
        (name, dict(re.findall(r"<parameter=(\w+)>\s*(.*?)\s*</parameter>", args, re.S)))
        for name, args in re.findall(r"<function=([\w-]+)>(.*?)</function>", text, re.S)
    ]


def main() -> None:
    url = f"http://127.0.0.1:{sys.argv[1]}"
    scenarios = load_scenarios(Path("eval/scenarios/specs"))
    for show_tools in (True, False):
        with ThreadPoolExecutor(4) as pool:
            per_scenario = pool.map(partial(first_calls, url, show_tools), scenarios)
            calls = [c for cs in per_scenario for c in cs]
        events = [args for name, args in calls if name == "list-events"]
        result = {
            "tools_shown": show_tools,
            "calls": len(calls),
            "list_events": len(events),
            "kind_in_name_slot": sum(
                a.get("involvedObjectName", "").lower() in KINDS for a in events
            ),
            "analyze_explain_true": sum(
                name == "analyze" and args.get("explain", "").lower() == "true"
                for name, args in calls
            ),
        }
        print(json.dumps(result))


if __name__ == "__main__":
    main()
