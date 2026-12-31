from pathlib import Path

import pytest
import yaml

from eval.metrics import evaluate_conclusion_rubric
from eval.scenarios import load_scenario, load_scenarios

CHALLENGE = Path(__file__).resolve().parents[1] / "eval" / "scenarios" / "challenge"


@pytest.mark.parametrize(
    ("case_id", "backend"),
    [("case-101", "checkout-blue"), ("case-102", "storefront"), ("case-103", "checkout-blue")],
)
def test_service_selects_only_the_intended_workload(case_id: str, backend: str) -> None:
    case = load_scenario(CHALLENGE / f"{case_id}.yaml")
    shared, workload = case.setup
    assert shared.apply_file and workload.apply_inline
    _, service = yaml.safe_load_all((CHALLENGE / shared.apply_file).read_text())
    selector = service["spec"]["selector"]
    selected = []
    for obj in yaml.safe_load_all(workload.apply_inline):
        if obj["kind"] not in {"Pod", "Deployment"}:
            continue
        pod = obj["spec"]["template"] if obj["kind"] == "Deployment" else obj
        if selector.items() <= pod["metadata"]["labels"].items():
            selected.append(obj["metadata"]["name"])
    assert selected == [backend]


def test_service_cases_require_distinct_evidence_for_the_same_question() -> None:
    diagnoses = {
        "case-101": "Only blue is selected. Its proxy repeatedly exits with exit code 23.",
        "case-102": "The matching storefront Deployment has spec.replicas=0.",
        "case-103": "The routing-settings ConfigMap is missing the key upstream_url.",
    }
    wrong_answers = [
        "There is no checkout Service in payments.",
        "The Service selector matches no Pods.",
        "The green proxy crashed with exit code 23.",
        "The blue proxy is in CrashLoopBackOff.",
        "The worker has ImagePullBackOff, leaving storefront with 0 ready replicas.",
        "The storefront Deployment wants three Pods but reports readyReplicas: 0.",
        "The entire routing-settings ConfigMap is missing, so upstream_url cannot load.",
        "The namespace does not contain the routing-settings ConfigMap for upstream_url.",
    ]
    cases = {case.id: case for case in load_scenarios(CHALLENGE)}
    for case_id in diagnoses:
        case = cases[case_id]
        assert case.goal == "Why does the checkout Service in payments have no ready backends?"
        for text in [case.goal, *wrong_answers, *diagnoses.values()]:
            report = evaluate_conclusion_rubric(
                [{"kind": "assistant", "text": text}], case.expected.conclusion_rubric
            )
            assert report.passed == (text == diagnoses[case_id]), (case_id, text)
