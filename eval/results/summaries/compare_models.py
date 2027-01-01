"""Paired comparison of two models, scenario by scenario.

The two runs of one scenario are not independent, so wins, losses and the
interval are all counted over scenarios, never over runs. A run that errored
counts as a failure and is listed.

Totals are also split by which training corpora contain the scenario. Almost
all of them are in at least one, so read the results as a regression check,
not as evidence about unseen problems.

    PYTHONPATH=. uv run python eval/results/summaries/compare_models.py probe OLD.json NEW.json
    PYTHONPATH=. uv run python eval/results/summaries/compare_models.py bench OLD NEW BENCH_ID...
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from math import comb
from pathlib import Path
from typing import Any

from eval.results.summaries.probe_first_move import classify_lookup
from eval.scenarios import load_scenarios
from training.sft import _load_config, _load_trajectory_dataset

CORPORA = {
    "v1": Path("training/configs/kubelm-qwen3.5-0.8b-lowlr.yaml"),  # same data as v1
    "cycle 2": Path("training/configs/kubelm-qwen3.5-0.8b-c2-tools.yaml"),
}


def sign_test(wins: int, losses: int) -> float:
    """Two-sided exact sign test. Ties carry no information."""
    n = wins + losses
    return min(1.0, 2 * sum(comb(n, k) for k in range(max(wins, losses), n + 1)) / 2**n)


def paired(old: dict[str, int], new: dict[str, int]) -> dict[str, Any]:
    diffs = {s: new[s] - old[s] for s in old}
    wins = sorted(s for s, d in diffs.items() if d > 0)
    losses = sorted(s for s, d in diffs.items() if d < 0)
    rng, values = random.Random(0), list(diffs.values())
    totals = sorted(sum(rng.choices(values, k=len(values))) for _ in range(10_000))
    return {
        "old": sum(old.values()),
        "new": sum(new.values()),
        "wins": wins,
        "losses": losses,
        "ties": len(diffs) - len(wins) - len(losses),
        "sign_test_p": round(sign_test(len(wins), len(losses)), 3),
        "difference_95ci": [totals[250], totals[9749]],
    }


def exposure() -> dict[str, str]:
    """Scenario id -> the corpora that train on it."""
    trained = {
        name: {r["scenario_id"] for r in _load_trajectory_dataset(_load_config(config))}
        for name, config in CORPORA.items()
    }
    return {
        s.id: " and ".join(n for n in CORPORA if s.id in trained[n]) or "neither"
        for s in load_scenarios(Path("eval/scenarios/specs"))
    }


def by_exposure(old: dict[str, int], new: dict[str, int]) -> dict[str, dict[str, int]]:
    groups: dict[str, dict[str, int]] = {}
    for scenario, group in exposure().items():
        if scenario in old:
            g = groups.setdefault(group, {"scenarios": 0, "old": 0, "new": 0})
            g["scenarios"] += 1
            g["old"] += old[scenario]
            g["new"] += new[scenario]
    return groups


def compare_probe(old_path: str, new_path: str) -> dict[str, Any]:
    old, new = (json.loads(Path(p).read_text())["tools_shown"] for p in (old_path, new_path))
    correct = [{s: int(d[s]["label"] == "correct") for s in old} for d in (old, new)]
    both = [s for s in old if "skipped" not in (old[s]["label"], new[s]["label"])]
    return {
        "labels": {
            k: Counter(r["label"] for r in d.values()) for k, d in (("old", old), ("new", new))
        },
        "correct": paired(*correct),
        "correct_by_training_exposure": by_exposure(*correct),
        "correct_where_both_looked": paired(
            *({s: int(d[s]["label"] == "correct") for s in both} for d in (old, new))
        ),
    }


def _bench_rows(model: str, bench_ids: list[str]) -> list[dict[str, Any]]:
    scenarios = {s.id: s for s in load_scenarios(Path("eval/scenarios/specs"))}
    rows = []
    for bench_id in bench_ids:
        summary = json.loads(Path(f"eval/results/benchmarks/{bench_id}/summary.json").read_text())
        for run in summary["runs"]:
            if run["model"] != model:
                continue
            row = {
                "scenario": run["scenario"],
                "rubric": int(not run["error"] and bool(run["conclusion_rubric_passed"])),
                "complete": int(not run["error"] and run["termination_label"] == "complete"),
                "fabrications": run["fabrications"] or 0,
                "error": run["error"],
                "lookup": "skipped",
                "empty": None,
            }
            trajectory = Path(f"eval/results/{run['run_id']}/{run['scenario']}/trajectory.jsonl")
            events = map(json.loads, trajectory.read_text().splitlines())
            call_id = None
            for e in events:
                for c in e.get("tool_calls") or []:
                    if c["name"] == "list-events" and call_id is None:
                        call_id = c["id"]
                        row["lookup"] = classify_lookup(c["arguments"], scenarios[run["scenario"]])
                if e["kind"] == "tool_result" and e["tool_call_id"] == call_id:
                    row["empty"] = '"text": "null"' in json.dumps(e["content"])
            rows.append(row)
    return rows


def compare_bench(old: str, new: str, bench_ids: list[str]) -> dict[str, Any]:
    rows = {"old": _bench_rows(old, bench_ids), "new": _bench_rows(new, bench_ids)}

    def by_scenario(arm: str, key: str) -> dict[str, int]:
        totals: Counter[str] = Counter()
        for r in rows[arm]:
            totals[r["scenario"]] += r[key]
        return dict(totals)

    out: dict[str, Any] = {
        key: paired(by_scenario("old", key), by_scenario("new", key))
        for key in ("rubric", "fabrications", "complete")
    }
    out["rubric_by_training_exposure"] = by_exposure(
        by_scenario("old", "rubric"), by_scenario("new", "rubric")
    )
    for arm, rs in rows.items():
        out[f"{arm}_first_lookup"] = Counter(
            f"{r['lookup']}, {'empty' if r['empty'] else 'events'}"
            if r["empty"] is not None
            else r["lookup"]
            for r in rs
        )
        out[f"{arm}_errors"] = [(r["scenario"], r["error"][:200]) for r in rs if r["error"]]
    return out


if __name__ == "__main__":
    mode, old_arg, new_arg, *ids = sys.argv[1:]
    result = (
        compare_probe(old_arg, new_arg) if mode == "probe" else compare_bench(old_arg, new_arg, ids)
    )
    print(json.dumps(result, indent=1))
