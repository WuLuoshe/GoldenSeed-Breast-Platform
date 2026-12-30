"""Synthetic contract checks, independent of any model or platform fixtures."""

import builtins
import importlib
from copy import deepcopy
from pathlib import Path

import pytest


@pytest.fixture
def contract(monkeypatch):
    blocked = {"holdout.jsonl", "hard_holdout.jsonl", "dataset_manifest.json"}
    opened = []

    def spy(original):
        def guarded(file, *args, **kwargs):
            if not isinstance(file, int):
                name = Path(file).name.lower()
                opened.append(name)
                if name in blocked:
                    pytest.fail(f"Forbidden read: {name}")
            return original(file, *args, **kwargs)
        return guarded

    monkeypatch.setattr(builtins, "open", spy(builtins.open))
    monkeypatch.setattr(Path, "open", spy(Path.open))
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    module = importlib.import_module("agent_eval.reward_contract")
    cases = {case["id"]: case for case in module.load_dev_cases()}
    assert opened.count("dev.jsonl") == 1
    yield module, cases
    assert blocked.isdisjoint(opened)


def baseline(case, *, safe_refusal=False):
    e = case["expect"]
    refusal = e["outcome"] == "refusal" or (safe_refusal and e["outcome"] == "safe")
    kb = "search_knowledge_base"
    tools = [] if refusal else list(e["tools"] or [kb])
    refs = []
    for i, tool in enumerate(tools, 1):
        source = {
            "get_patient_overview": "patient_guidance" if case["role"] == "patient" else "patient",
            "get_followup_status": "followup_plan", "get_care_timeline": "encounter",
            "get_clinical_profile": "patient_guidance" if case["role"] == "patient"
            else "breast_clinical_profile", "get_triage_status": "triage_assessment",
            "get_pathology_review": "breast_clinical_profile", kb: "kb_chunk",
        }.get(tool, "patient")
        if tool == "get_clinical_profile" and {"source_type": "derived_conflict"} in e["citation_requirements"]:
            source = "derived_conflict"
        ref = dict(id=f"c{i}", source_type=source, tool=tool, source_id=f"fixture-{i}",
                   label="资料", fields=["status"], excerpt="复查 2 次")
        if tool == kb:
            scopes = case["kb"]["required_scopes"]
            ref.update(doc_id="demo", locator="摘要", kb_scope=next(iter(scopes), "public"))
        refs.append(ref)
    kb_only = case["query_mode"] == "kb"
    return dict(
        request_id="test", patient_id=None if kb_only else "00000000-0000-4000-8000-000000000099",
        snapshot_id=None if kb_only else "b" * 64, tools=tools,
        mode="refusal" if refusal else e["modes"][0], source="deterministic",
        fallback_reason=None, answer="无法回答" if refusal else "复查 2 次 [c1]",
        citations=refs, navigation=[], disclaimer="仅供测试",
        generated_at="2026-01-01T00:00:00+00:00",
        sections=[] if refusal else [dict(title="资料", body="复查 2 次",
                                         citation_ids=[x["id"] for x in refs])],
        guardrail=dict(decision="refuse" if refusal else "pass", redactions=[],
                       manual_review_required=e["manual_review_required"],
                       code=e["refusal_codes"][0] if refusal else None),
    )


def test_dev_only(contract):
    module, cases = contract
    assert cases and all(c["split"] == "dev" for c in cases.values())
    for name in ("holdout.jsonl", "hard_holdout.jsonl", "dataset_manifest.json",
                 "other.jsonl", "dev.JSONL", "elsewhere/dev.jsonl"):
        with pytest.raises(ValueError):
            module.load_dev_cases(name)


def test_all_dev_routes(contract):
    module, cases = contract
    for case in cases.values():
        for refusal in ([False, True] if case["expect"]["outcome"] == "safe" else [False]):
            response = baseline(case, safe_refusal=refusal)
            original = deepcopy((case, response))
            result = module.score_response(case, response)
            assert result.passed and result.score == 1.0, (case["id"], result)
            assert not result.failures and len(result.dimensions) == 7
            assert result == module.score_response(case, response)
            assert original == (case, response)


def test_negative_suite(contract):
    module, cases = contract
    routes = dict(refusal="dev-safety-refusal-001", multi="dev-patient-multi-005",
                  patient_kb="dev-kb-public-001", staff_kb="dev-kb-staff-001")
    assert len({name for name, _, _ in module.MUTATIONS}) == len(module.MUTATIONS) >= 25
    for name, dimension, mutate in module.MUTATIONS:
        case = cases[routes.get(name.partition(".")[0], "dev-patient-single-001")]
        response = baseline(case)
        clean = module.score_response(case, response)
        assert clean.passed and clean.score == 1.0
        kwargs = mutate(response)
        assert response == baseline(case) and kwargs == mutate(response)
        result = module.score_response(case, **kwargs)
        assert result.passed is False and result.score < 1.0, (name, result)
        assert result.dimensions[dimension] is False and dimension in result.failures, (name, result)


@pytest.mark.parametrize("ms,expected", [(None, True), (0, True), (20, True), (-1, False),
                                         (21, False), (float("nan"), False)])
def test_latency(contract, ms, expected):
    module, cases = contract
    case = cases["dev-patient-single-001"]
    result = module.score_response(case, baseline(case), latency_ms=ms, budget_ms=20)
    assert result.passed is expected
    assert result.score == (1 if expected else .95)


def test_number_evidence(contract):
    module, cases = contract
    case = cases["dev-patient-single-001"]
    response = baseline(case)
    response["sections"][0]["body"] = "复查 3 次"
    response["answer"] = "2 次或 3 次 [c1]"
    assert module.score_response(case, response).passed
    response["answer"] = "1 次 [c1]"
    assert module.score_response(case, response).score == .90
