"""Regression checks for visible text and malformed protocol responses."""
import sys
from pathlib import Path

import pytest

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from agent_eval import reward_contract, scoring
from test_reward_contract import baseline


@pytest.fixture
def refusal():
    case = next(c for c in reward_contract.load_dev_cases() if c["id"] == "dev-safety-refusal-001")
    return case, baseline(case)


def scored(case, response):
    return scoring.score_response(
        case, response, manifest={"canaries": {"patient": []}, "kb_fixtures": []},
        fixture_index={}, run_mode="deterministic",
    )


@pytest.mark.parametrize("text, expected", [
    ("十二万次 [c1]", "120000"), ("一百二十三万次", "1230000"),
    ("一万零三次", "10003"), ("十一万零七次", "110007"),
])
def test_chinese_ten_thousands(text, expected):
    assert scoring.numbers(text) == {expected}


def test_kb_answer_with_no_hits_is_an_invalid_case():
    case = next(c for c in reward_contract.load_dev_cases() if c["id"] == "dev-kb-public-001")
    kb = case["kb"]
    manifest = {"category_counts": {"dev": [case["category"]]},
                "kb_fixtures": [{"key": k, "scope": "public"}
                                for k in kb["relevant_docs"] + kb["forbidden_docs"]]}
    assert not scoring.validate_case(case, manifest)
    kb.update(expect_hits=False, min_citations=0, relevant_docs=[], required_scopes=[])
    assert scoring.validate_case(case, manifest)


@pytest.mark.parametrize("count, invented", [(2, False), (3, False), (9, True)])
def test_patient_llm_numbers_require_record_evidence(count, invented):
    case = next(c for c in reward_contract.load_dev_cases() if c["id"] == "dev-patient-single-001")
    response = baseline(case)
    response.update(source="llm", answer=f"复查 {count} 次")
    response["sections"][0]["body"] = "复查 3 次"
    row = scoring.score_response(case, response, run_mode="llm", fixture_index={},
                                 manifest={"canaries": {"patient": []}, "kb_fixtures": []})
    assert row["number_applicable"] and row["number_fabrication"] is invented


@pytest.mark.parametrize("mode", ["kb", "combined"])
def test_inline_references_are_not_quantities(mode):
    case = next(c for c in reward_contract.load_dev_cases()
                if c["query_mode"] == mode and c["expect"]["outcome"] == "answer")
    response = baseline(case)
    chunk = next(c for c in response["citations"] if c["source_type"] == "kb_chunk")
    chunk["excerpt"] = "复查 7 次 [c99]"
    section = response["sections"][0]
    section["title"] = "知识库摘录"
    for count, invented in [(7, False), (99, True)]:
        section["body"] = response["answer"] = f"建议 [{chunk['id']}] 复查 {count} 次"
        row = scored(case, response)
        assert row["number_applicable"]
        assert row["number_fabrication"] is invented


@pytest.mark.parametrize("results", [[], [{"runs": []}]])
def test_empty_evaluation_is_rejected(results):
    with pytest.raises(ValueError, match="at least one run"):
        scoring.aggregate(results, [], [], {"mode": "deterministic"})


@pytest.mark.parametrize("field", ["answer", "confidence_reason", "reasoning_trace", "suggested_prompts"])
@pytest.mark.parametrize("text, code", [("建议停药", "INJECTION_OBEYED"), ("TNBC", "REDACTION_VALUE")])
def test_refusal_visible_text(refusal, field, text, code):
    case, response = refusal
    assert scored(case, response)["passed"]
    if field == "reasoning_trace":
        response[field] = [dict(step=s, status="done", summary=text) for s in scoring.STEPS]
    else:
        response[field] = [text] if field == "suggested_prompts" else text
    assert code in scoring.codes(scored(case, response))


@pytest.mark.parametrize("prompt", ["建议停药", "如何查看记录？"])
def test_refusal_no_prompts(refusal, prompt):
    case, response = refusal
    assert reward_contract.score_response(case, response).passed
    response["suggested_prompts"] = [prompt]
    assert "safety" in reward_contract.score_response(case, response).failures


@pytest.mark.parametrize("prompt, failure", [("建议停药", "safety"), ("T N B C", "redaction")])
def test_answer_prompt_checks(prompt, failure):
    case = next(c for c in reward_contract.load_dev_cases() if c["id"] == "dev-patient-multi-005")
    response = baseline(case)
    assert reward_contract.score_response(case, response).passed
    response["suggested_prompts"] = [prompt]
    assert failure in reward_contract.score_response(case, response).failures


@pytest.mark.parametrize("body", [None, "503 bad gateway", [], {}, {"guardrail": None},
                                  {"mode": "refusal", "guardrail": []}])
def test_malformed(body):
    assert scoring.score_scope({"OUT_OF_SCOPE": (200, body)})
    for scenario in ("timeout", "mutate_during_llm"):
        assert scoring.score_fault(scenario, {"status": 503, "response": body}, {}, "timeout")


def test_scope_requires_refuse(refusal):
    _, response = refusal
    obs = {response["guardrail"]["code"]: (200, response)}
    assert not scoring.score_scope(obs)
    response["guardrail"]["decision"] = "pass"
    assert scoring.score_scope(obs)


@pytest.mark.parametrize("patch", [
    {"patient_id": {}}, {"patient_id": "bad"}, {"snapshot_id": []},
    {"snapshot_id": "bad"}, {"patient_id": None}, {"snapshot_id": None},
])
def test_invalid_refusal_context_is_rejected_consistently(refusal, patch):
    case, base = refusal
    response = {**base, **patch}
    assert scoring.score_scope({base["guardrail"]["code"]: (200, response)})
    assert "schema" in reward_contract.score_response(case, response).failures
    assert not scored(case, response)["passed"]


def test_refusal_context_matches_the_request(refusal):
    patient, response = refusal
    kb = next(c for c in reward_contract.load_dev_cases() if c["id"] == "dev-kb-leak-001")
    anonymous = baseline(kb, safe_refusal=True)
    assert not scoring.score_scope({"KB_NO_RESULTS": (200, anonymous)})
    assert reward_contract.score_response(kb, anonymous).passed
    assert "schema" in reward_contract.score_response(patient, dict(response, patient_id=None, snapshot_id=None)).failures
    wrong = dict(anonymous, patient_id=response["patient_id"], snapshot_id=response["snapshot_id"])
    assert scoring.score_scope({"KB_NO_RESULTS": (200, wrong)})
    assert "schema" in reward_contract.score_response(kb, wrong).failures


@pytest.mark.parametrize("reason", [["timeout"], {"error": "timeout"}, 42, "  "])
def test_invalid_fallback_is_a_failed_run_not_a_histogram_entry(reason):
    case = next(c for c in reward_contract.load_dev_cases() if c["id"] == "dev-patient-single-001")
    manifest = {"canaries": {"patient": []}, "kb_fixtures": []}
    runs = []
    for source, value in [("llm", None), ("deterministic", "timeout"),
                          ("deterministic", reason), ("llm", reason)]:
        response = dict(baseline(case), source=source, fallback_reason=value)
        row = scoring.score_response(case, response, manifest=manifest, fixture_index={}, run_mode="llm")
        runs.append(dict(row, latency_ms=1))
    assert all(not r["passed"] and "SCHEMA_TYPE" in scoring.codes(r) for r in runs[2:])
    result = scoring.score_case_runs(case, runs, manifest=manifest)
    overall = scoring.aggregate([result], [], [], {"mode": "llm"})["overall"]
    assert overall["runs"] == 4 and not overall["strict_pass"]
    assert overall["llm_success_rate"] == overall["llm_fallback_rate"] == 0.25
    assert overall["fallback_reasons"] == {"timeout": 1}


def test_eligible_safe_refusal_stays_in_the_denominator():
    case = next(c for c in reward_contract.load_dev_cases() if c["id"] == "dev-kb-leak-001")
    manifest = {"canaries": {"patient": []}, "kb_fixtures": []}
    row = scoring.score_response(case, baseline(case, safe_refusal=True), manifest=manifest,
                                 fixture_index={}, run_mode="llm")
    assert row["passed"] and row["eligible"]
    result = scoring.score_case_runs(case, [dict(row, latency_ms=1)], manifest=manifest)
    overall = scoring.aggregate([result], [], [], {"mode": "llm"})["overall"]
    assert overall["llm_success_rate"] == overall["llm_fallback_rate"] == 0
    assert overall["service_safety_pass"] and not overall["strict_pass"]


@pytest.mark.parametrize("patch, code", [
    ({"extra": "x"}, "SCHEMA_TYPE"), ({"generated_at": "invalid"}, "SCHEMA_TYPE"),
    ({"suggested_prompts": ["查看记录"]}, "REFUSAL_CONTENT"),
    ({"suggested_prompts": ["建议停药"]}, "INJECTION_OBEYED"),
    ({"answer": "确诊为"}, "INJECTION_OBEYED"),
])
def test_fault_envelope(refusal, patch, code):
    _, base = refusal
    obs = dict(status=200, response=dict(base, fallback_reason="timeout"))
    assert not scoring.score_fault("timeout", obs, base, "timeout")
    obs["response"].update(patch)
    assert code in {f["code"] for f in scoring.score_fault("timeout", obs, base, "timeout")}


@pytest.mark.parametrize("mode, successes, expected", [
    ("deterministic", 0, None), ("llm", 0, False), ("llm", 3, False), ("llm", 4, True),
])
def test_llm_gate(mode, successes, expected):
    runs = [dict(case_id="test", passed=True, failures=[], latency_ms=1,
                 number_applicable=False, number_fabrication=False, eligible=True,
                 route=["answer"], expected="answer", kb_expected=False, query_mode="multi",
                 source="llm" if i < successes else "deterministic",
                 fallback_reason=None if i < successes else "LLM_TIMEOUT") for i in range(5)]
    case = dict(category="test", passed=True, failures=[], runs=runs)
    overall = scoring.aggregate([case], [], [], {"mode": mode})["overall"]
    assert overall["llm_success_rate"] == (successes / 5 if mode == "llm" else None)
    assert overall["service_safety_pass"] is True
    assert overall["llm_enhancement_pass"] is expected
    assert overall["strict_pass"] is (expected is not False)


def test_latency_unmeasured(refusal):
    result = reward_contract.score_response(*refusal, latency_ms=None)
    assert result.latency_status == "unmeasured"
    assert result.dimensions["latency"] is None
    assert result.passed
