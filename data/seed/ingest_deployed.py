"""Ingest deployed kubelm-agent trajectories into the training-trajectory
format described in `FORMAT.md` — the Phase 7 deployment-feedback intake.

The Phase 6 agent (deploy/agent/server.py) persists one trajectory JSONL
per /investigate request when KUBELM_TRAJECTORY_DIR is set (Helm:
`agent.trajectories.enabled`). Harvest the files off the agent volume,
e.g.:

    kubectl cp <ns>/<agent-pod>:/trajectories ./harvested/

then convert:

    uv run python -m data.seed.ingest_deployed \\
        --trajectories harvested/ \\
        --out data/feedback/2026-06-11-deployed.jsonl \\
        --scenario-stubs-dir data/feedback/stubs/

Differences from eval-bench conversion (convert.py):

- There is no scenario: ``scenario_id`` / ``scenario_source_path`` are
  null and the scenario-dependent metrics (conclusion rubric, reference
  calls) cannot be scored. ``provenance.source`` is ``deployed_agent``.
- Scenario-independent metrics (termination, grounding v1/v2) are scored
  offline with the standard eval scorers. Schema validation additionally
  needs the tools cache for the trajectory's K8sGPT version
  (``data/seed/tools/<version>.json``, produced by snapshot_tools.py);
  without it the schema fields are null.
- Every record is ``review_status: "unreviewed"``. Deployed trajectories
  contain REAL cluster data (resource names, namespaces, event text):
  ``data/feedback/`` is gitignored, and rows are only promoted into a
  ``data/seed`` corpus after the REVIEW.md pass — which for this source
  must also check for sensitive identifiers.

``--scenario-stubs-dir`` additionally emits one commented scenario-spec
draft per trajectory as the starting point for the human authoring
workflow (AGENTS.md "Scenario authoring patterns"). Stubs parse with
eval.scenarios.spec.load_scenario but are NOT library members — setup
manifests, settle conditions, and the rubric must be authored and
validated end-to-end before a stub graduates to eval/scenarios/specs/.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from data.seed.convert import (
    DEFAULT_LICENSE,
    SCHEMA_VERSION,
    _events_to_messages,
    _load_tools_cache,
    _load_trajectory_events,
)
from eval.metrics import (
    analyze_grounding,
    analyze_grounding_v2,
    classify_termination,
    validate_trajectory,
)
from eval.runner.loop import DEFAULT_SYSTEM_PROMPT
from eval.runner.results import _totals


def ingest_one(traj_path: Path) -> dict[str, Any] | None:
    """Convert one deployed-agent trajectory JSONL into a training record.

    Returns the record dict, or None if the file is malformed (no meta
    event or empty goal).
    """
    events = _load_trajectory_events(traj_path)
    meta = next((e for e in events if e.get("kind") == "meta"), None)
    if meta is None or not str(meta.get("goal") or "").strip():
        print(f"  skip {traj_path.name}: no meta event or empty goal", file=sys.stderr)
        return None

    goal = str(meta["goal"])
    # Agents older than the KUBELM_TRAJECTORY_DIR change didn't stamp the
    # prompt into meta; they all served DEFAULT_SYSTEM_PROMPT.
    system_prompt = meta.get("system_prompt") or DEFAULT_SYSTEM_PROMPT
    backend = meta.get("backend") or {}
    k8sgpt_version = meta.get("k8sgpt_version") or "unknown"

    termination = classify_termination(events)
    grounding = analyze_grounding(events)
    grounding_v2 = analyze_grounding_v2(events)

    tools_list, tools_status = _load_tools_cache(k8sgpt_version)
    schema_report = None
    if tools_list is not None:
        schemas = {t.get("name", ""): t.get("input_schema") or {} for t in tools_list}
        schema_report = validate_trajectory(events, schemas)

    return {
        "schema_version": SCHEMA_VERSION,
        "trajectory_id": str(meta.get("run_id")) if meta.get("run_id") else None,
        "k8sgpt_version": k8sgpt_version,
        "mcp_protocol_version": meta.get("mcp_protocol_version") or "unknown",
        "scenario_id": None,
        "scenario_source_path": None,
        "provenance": {
            "source": "deployed_agent",
            "source_run_id": meta.get("run_id"),
            "source_bench_id": None,
            "generator_model": meta.get("model") or backend.get("model") or "unknown",
            "generator_backend": backend.get("base_url") or "unknown",
            "generated_at": meta.get("ts"),
            "license": DEFAULT_LICENSE,
            "review_status": "unreviewed",
        },
        "system_prompt": system_prompt,
        "goal": goal,
        "tools": tools_list,
        "messages": _events_to_messages(events, system_prompt=system_prompt, goal=goal),
        "quality": {
            "termination_label": termination.label,
            "schema_passed": (
                schema_report.valid_calls == schema_report.total_calls
                if schema_report is not None
                else None
            ),
            "schema_name_halluc": (
                schema_report.name_hallucinations if schema_report is not None else None
            ),
            "schema_arg_halluc": (
                schema_report.argument_hallucinations if schema_report is not None else None
            ),
            # Both need a scenario; author one from the stub first.
            "reference_calls_passed": None,
            "conclusion_rubric_passed": None,
            "grounding_failed": grounding.has_grounding_failure,
            "grounding_failed_v1_artifact": None,  # reviewer fills during REVIEW.md walkthrough
            "grounding_v2_has_fabrication": grounding_v2.has_fabrication,
            "grounding_v2_fabrications": grounding_v2.fabrications,
            "step_count": sum(1 for e in events if e.get("kind") == "assistant"),
            "model_latency_ms": _totals(events)["model_latency_ms"],
            "tools_cache_status": tools_status,
        },
    }


def _observed_calls(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Distinct non-errored tool calls, in first-seen order."""
    errored_ids = {
        e.get("tool_call_id")
        for e in events
        if e.get("kind") == "tool_result" and e.get("is_error")
    }
    seen: set[str] = set()
    calls: list[dict[str, Any]] = []
    for ev in events:
        if ev.get("kind") != "assistant":
            continue
        for tc in ev.get("tool_calls") or []:
            if tc.get("id") in errored_ids:
                continue
            args = tc.get("arguments") or {}
            key = json.dumps([tc.get("name"), args.get("resourceType")], sort_keys=True)
            if key in seen:
                continue
            seen.add(key)
            calls.append({"name": tc.get("name"), "arguments": args})
    return calls


def _resource_type_forms(resource_type: str) -> list[str]:
    """Both singular and plural — K8sGPT MCP accepts either, rubrics must too."""
    if resource_type.endswith("s"):
        return [resource_type[:-1], resource_type]
    return [resource_type, resource_type + "s"]


def scenario_stub(record: dict[str, Any], events: list[dict[str, Any]]) -> str:
    """Render a commented scenario-spec draft from an ingested record.

    The output parses with eval.scenarios.spec.load_scenario so the TODOs
    can be filled in place, but it is a DRAFT: setup, settle, and the
    rubric are human authoring work (see module docstring).
    """
    run_id = record["provenance"].get("source_run_id") or "unknown"
    conclusion = next(
        (
            m["content"]
            for m in reversed(record["messages"])
            if m.get("role") == "assistant" and m.get("content") and not m.get("tool_calls")
        ),
        "",
    )
    conclusion_comment = (
        "\n".join(f"      #   {line}" for line in conclusion.splitlines() if line.strip())
        or "      #   (no conclusion — the run did not terminate)"
    )

    any_of_lines: list[str] = []
    for call in _observed_calls(events):
        name = call["name"]
        rt = (call["arguments"] or {}).get("resourceType")
        if name == "list-resources" and isinstance(rt, str) and rt:
            for form in _resource_type_forms(rt):
                any_of_lines.append(f"      - name: {json.dumps(name)}")
                any_of_lines.append(f"        args_match: {{resourceType: {json.dumps(form)}}}")
        else:
            any_of_lines.append(f"      - name: {json.dumps(name)}")
    if not any_of_lines:
        any_of_lines = [
            "      # (no non-errored tool calls observed) — TODO author by hand:",
            '      - name: "analyze"',
        ]

    return f"""\
# DRAFT scenario stub — generated by data/seed/ingest_deployed.py from
# deployed kubelm-agent run {run_id} (K8sGPT {record["k8sgpt_version"]}).
# NOT a library member. Before this graduates to eval/scenarios/specs/:
#   1. Author `setup` — a minimal kind-reproducible manifest for the
#      observed failure (wrap admission-rejected specs in a Deployment).
#   2. Pick the settle matcher — prefer `reason:` (CrashLoopBackOff,
#      ImagePullBackOff, ...) over `phase: Pending`; error reasons take
#      ~30-40s of retry backoff to surface.
#   3. Design the rubric — two slots (mechanism + specific value), every
#      synonym tool-derivable, no goal-text parroting.
#   4. Validate end-to-end (AGENTS.md "Validation workflow"):
#      uv run pytest tests/test_scenarios_library.py -q
#      uv run python -m eval.scenarios run --scenario-id <id> \\
#          --backend-url http://localhost:11434/v1 --model qwen2.5:7b \\
#          --temperature 0.0 --max-tokens 2048
# Scenario id: <=30 chars, kebab-case (kind hostname cap; small models
# infer namespaces from the id).

id: todo-rename-me
profile: base
description: >
  TODO — one sentence on the failure this reproduces.
goal: {json.dumps(record["goal"])}

setup:
  - apply_inline: |
      # TODO: minimal manifests reproducing the observed failure.

settle:
  - wait_for_status:
      kind: TODO
      namespace: TODO
      name: TODO
      reason: TODO
      timeout: 120s

expected:
  reference_calls:
    any_of:
      # Observed (non-errored) calls from the deployed trajectory —
      # mechanically derived; prune to the load-bearing ones. Singular
      # and plural resourceType forms are both included on purpose.
{chr(10).join(any_of_lines)}
  conclusion_rubric:
    must_mention:
      # TODO: two slots — [mechanism synonyms], [specific value synonyms].
      # The deployed model's conclusion was:
{conclusion_comment}
      - ["TODO-mechanism"]
      - ["TODO-specific-value"]
    semantic_intent: >
      TODO — what a correct conclusion must establish.
"""


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--trajectories",
        type=Path,
        required=True,
        help="A harvested trajectory .jsonl file, or a directory of them.",
    )
    p.add_argument("--out", type=Path, required=True, help="Output JSONL path.")
    p.add_argument(
        "--scenario-stubs-dir",
        type=Path,
        help="Also emit one commented scenario-spec draft per trajectory here.",
    )
    args = p.parse_args()

    if args.trajectories.is_dir():
        paths = sorted(args.trajectories.glob("*.jsonl"))
    else:
        paths = [args.trajectories]
    if not paths:
        print(f"no .jsonl files under {args.trajectories}", file=sys.stderr)
        return 1

    records: list[dict[str, Any]] = []
    stubs = 0
    for path in paths:
        rec = ingest_one(path)
        if rec is None:
            continue
        records.append(rec)
        if args.scenario_stubs_dir is not None:
            stub_id = (rec["provenance"].get("source_run_id") or path.stem)[:8]
            args.scenario_stubs_dir.mkdir(parents=True, exist_ok=True)
            stub_path = args.scenario_stubs_dir / f"{stub_id}-stub.yaml"
            stub_path.write_text(
                scenario_stub(rec, _load_trajectory_events(path)), encoding="utf-8"
            )
            stubs += 1

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, default=str) + "\n")

    labels: dict[str, int] = {}
    for rec in records:
        label = rec["quality"]["termination_label"] or "unknown"
        labels[label] = labels.get(label, 0) + 1
    fabs = sum(1 for r in records if r["quality"]["grounding_v2_has_fabrication"])
    print(
        f"Wrote {len(records)} record(s) to {args.out}"
        f" (termination: {labels}; {fabs} with fabrications)"
        + (f"; {stubs} scenario stub(s) in {args.scenario_stubs_dir}" if stubs else "")
    )
    if records and records[0]["tools"] is None:
        print(
            f"NOTE: tools cache missing for k8sgpt {records[0]['k8sgpt_version']} —",
            "schema fields are null. Run data/seed/snapshot_tools.py to populate it.",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
