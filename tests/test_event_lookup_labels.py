"""Labels used by the cycle 2 gates (eval/results/summaries/probe_first_move.py)."""

from __future__ import annotations

from typing import Any

import pytest

from eval.results.summaries.probe_first_move import classify_lookup, first_lookup, parse_calls
from eval.scenarios import Scenario
from eval.scenarios.spec import SetupStep

MANIFEST = """
apiVersion: apps/v1
kind: Deployment
metadata: {name: api, namespace: shop}
---
apiVersion: v1
kind: Pod
metadata: {name: db-pod, namespace: shop}
"""
SCENARIO = Scenario(id="s", profile="base", setup=[SetupStep(apply_inline=MANIFEST)])


@pytest.mark.parametrize(
    ("args", "label"),
    [
        ({"involvedObjectName": "db-pod"}, "correct"),
        ({"involvedObjectName": "db-pod", "involvedObjectKind": "Pod"}, "correct"),
        ({"involvedObjectName": "api-7d9f-x2x", "involvedObjectKind": "Pod"}, "correct"),
        ({"involvedObjectName": "api", "involvedObjectKind": "Pod"}, "wrong"),
        ({"involvedObjectName": "db-pod", "involvedObjectKind": "pod"}, "wrong"),
        ({"involvedObjectName": "db-pod", "namespace": "other"}, "wrong"),
        ({"involvedObjectName": "Pod"}, "wrong"),
        ({"involvedObjectName": "PVC"}, "wrong"),
        ({"namespace": "shop"}, "broad"),
        ({"involvedObjectName": "db-pod", "limit": "ten"}, "malformed"),
        ({"name": "db-pod"}, "malformed"),
    ],
)
def test_classify_lookup(args: dict[str, Any], label: str) -> None:
    assert classify_lookup(args, SCENARIO) == label


def test_first_lookup_reads_the_first_event_call() -> None:
    text = (
        "<function=get-resource>\n<parameter=name>\ndb-pod\n</parameter>\n</function>"
        "<function=list-events>\n<parameter=involvedObjectName>\ndb-pod\n</parameter>\n"
        "<parameter=limit>\n20\n</parameter>\n</function>"
        "<function=list-events>\n</function>"
    )
    calls = parse_calls(text)
    assert calls[1][1] == {"involvedObjectName": "db-pod", "limit": 20}
    assert first_lookup(calls, SCENARIO) == "correct"
    assert first_lookup(calls[:1], SCENARIO) == "skipped"
