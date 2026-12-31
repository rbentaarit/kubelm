"""First-move probe: who does a model look up when it asks for events?

Asks a llama-server model for its first turn on every scenario question,
once with the K8sGPT tool definitions in the prompt (as at inference) and
once without (as `training/sft.py` rendered them up to v1). No cluster and
no K8sGPT needed. Output is raw: llama-server's argument checking, which
real runs go through, is bypassed.

Each scenario gets one label, from its first `list-events` call:

    correct    names an object the scenario creates, or one of its Pods
    wrong      names anything else, so the lookup comes back empty
    malformed  arguments break the tool's schema
    broad      no name given
    skipped    no event lookup

    llama-server -m <model>.gguf --port 8189 --jinja -c 32768 -np 4
    PYTHONPATH=. uv run python eval/results/summaries/probe_first_move.py 8189 out.json
"""

from __future__ import annotations

import contextlib
import json
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any

import requests
import yaml
from jsonschema import Draft202012Validator

from eval.client import Tool
from eval.runner.loop import DEFAULT_SYSTEM_PROMPT
from eval.runner.openai_backend import _tool_to_openai
from eval.scenarios import Scenario, load_scenarios

TOOLS = [Tool(**t) for t in json.loads(Path("data/seed/tools/0.4.41.json").read_text())]
SCHEMAS = {t.name: t.input_schema for t in TOOLS}
# Controllers whose children are named <name>-<suffix>.
CHILD_KINDS = {
    "Deployment": {"ReplicaSet", "Pod"},
    "StatefulSet": {"Pod"},
    "DaemonSet": {"Pod"},
    "Job": {"Pod"},
    "CronJob": {"Job", "Pod"},
}


def _created_objects(scenario: Scenario) -> set[tuple[str, str, str]]:
    """(namespace, kind, name) of everything the scenario applies."""
    docs = [d for s in scenario.setup if s.apply_inline for d in yaml.safe_load_all(s.apply_inline)]
    return {
        (d["metadata"].get("namespace", "default"), d["kind"], d["metadata"]["name"])
        for d in docs
        if d and d["kind"] != "Namespace"
    }


def classify_lookup(args: dict[str, Any], scenario: Scenario) -> str:
    schema = SCHEMAS["list-events"]
    if set(args) - set(schema["properties"]) or not Draft202012Validator(schema).is_valid(args):
        return "malformed"
    name, kind = args.get("involvedObjectName"), args.get("involvedObjectKind")
    if not name:
        return "broad"
    for obj_namespace, obj_kind, obj_name in _created_objects(scenario):
        if args.get("namespace") not in (None, "", obj_namespace):
            continue
        # Kubernetes matches the kind exactly: "pod" finds nothing.
        if name == obj_name and kind in (None, "", obj_kind):
            return "correct"
        children = CHILD_KINDS.get(obj_kind, set())
        if name.startswith(f"{obj_name}-") and (not kind and children or kind in children):
            return "correct"
    return "wrong"


def first_lookup(calls: list[tuple[str, dict[str, Any]]], scenario: Scenario) -> str:
    args = next((a for name, a in calls if name == "list-events"), None)
    return "skipped" if args is None else classify_lookup(args, scenario)


def parse_calls(text: str) -> list[tuple[str, dict[str, Any]]]:
    """Read Qwen3.5's XML tool calls, typing each value as its schema says."""
    calls = []
    for name, body in re.findall(r"<function=([\w-]+)>(.*?)</function>", text, re.S):
        types = {k: v.get("type") for k, v in SCHEMAS.get(name, {}).get("properties", {}).items()}
        args: dict[str, Any] = {}
        for key, value in re.findall(r"<parameter=(\w+)>\n?(.*?)\n?</parameter>", body, re.S):
            args[key] = value
            if types.get(key, "string") != "string":
                # Bad JSON stays a string, which the schema check rejects.
                with contextlib.suppress(json.JSONDecodeError):
                    args[key] = json.loads(value)
        calls.append((name, args))
    return calls


def first_turn(url: str, show_tools: bool, scenario: Scenario) -> str:
    body: dict[str, Any] = {
        "messages": [
            {"role": "system", "content": DEFAULT_SYSTEM_PROMPT},
            {"role": "user", "content": scenario.goal},
        ],
        "chat_template_kwargs": {"enable_thinking": False},
    }
    if show_tools:
        body["tools"] = [_tool_to_openai(t) for t in TOOLS]
    prompt = requests.post(f"{url}/apply-template", json=body, timeout=60).json()["prompt"]
    request = {"prompt": prompt, "temperature": 0, "n_predict": 700}
    return requests.post(f"{url}/completion", json=request, timeout=300).json()["content"]


def main() -> None:
    url, out = f"http://127.0.0.1:{sys.argv[1]}", Path(sys.argv[2])
    scenarios = load_scenarios(Path("eval/scenarios/specs"))
    results = {}
    for mode, show_tools in (("tools_shown", True), ("tools_hidden", False)):
        with ThreadPoolExecutor(4) as pool:
            turns = list(pool.map(partial(first_turn, url, show_tools), scenarios))
        results[mode] = {
            s.id: {"label": first_lookup(parse_calls(t), s), "calls": parse_calls(t)}
            for s, t in zip(scenarios, turns, strict=True)
        }
        print(mode, dict(Counter(r["label"] for r in results[mode].values())))
    out.write_text(json.dumps(results, indent=1) + "\n")


if __name__ == "__main__":
    main()
