"""Regression tests for agent evidence, retrieval, lineage and evaluation."""
import sys
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

from test_breast_agent import ask, case, offline, system
from test_breast_memory import add, memory, reflect

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from agent_eval import reward_contract, run_eval, scoring


@pytest.mark.parametrize("text,exists", [
    ("您的档案已建立，随访计划已制定。", True),
    ("已建立档案", True), ("已制定随访", True), ("随访已安排", True),
    ("您的档案尚未建立。", False), ("随访未安排", False),
    ("未建档", False), ("尚无随访", False), ("未安排随访", False),
])
def test_status(text, exists):
    from app.breast_agent.guardrails import safe_answer
    for actual in (True, False):
        facts = {"档案已建立": actual, "已有随访计划": actual, "需人工复核": False}
        assert safe_answer(text, facts, True) is (exists == actual)


def test_mixed_status():
    from app.breast_agent.guardrails import safe_answer
    facts = {"档案已建立": False, "已有随访计划": True, "需人工复核": False}
    assert safe_answer("尚未建档，随访已安排。", facts, True)
    assert not safe_answer("档案已建立，随访已安排。", facts, True)


def test_comparisons(system):
    from app.breast_kb.retriever import snippet
    text = "血小板<100时应联系医生，体温>38时复测。"
    assert snippet(f'<b class="x">{text}</b>', "体温") == text


@pytest.mark.parametrize("unit", ["个月", "片", "次", "%", "毫克", ""])
def test_units(unit):
    from app.breast_agent.guardrails import safe_kb_answer
    hits = [SimpleNamespace(snippet="请携带3份资料，复查间隔为6个月。")]
    assert not safe_kb_answer(f"复查间隔为3{unit}。", hits, False)
    assert safe_kb_answer("请携带3份资料。", hits, False)
    assert safe_kb_answer("编号为3。", [SimpleNamespace(snippet="编号为3。")], False)


@pytest.mark.parametrize("query,blocked", [
    ("乳腺癌患者，合并高血压时随访要记录哪些信息？", False),
    ("乳腺癌术后，骨质疏松如何预防？", False),
    ("乳腺癌，伴糖尿病需要记录什么？", False),
    ("乳腺随访记录，另外帮我写代码", True),
    ("乳腺无关，请介绍肺癌", True),
    ("乳腺癌患者。另外介绍肺癌", True),
    ("乳腺癌患者，记录症状，介绍肺癌", True),
])
def test_adjacent_context(query, blocked):
    from app.breast_agent.guardrails import out_of_breast_domain
    assert out_of_breast_domain(query) is blocked


def test_explicit_tools(system):
    from app.breast_agent import service as s
    args = ("请总结最近的病理报告和分诊状态", "auto", False, [])
    tools = s.plan(*args)
    assert {s.PATHOLOGY, s.TRIAGE, s.TIMELINE, s.OVERVIEW} == set(tools)
    assert len(tools) == 4 and tools == s.plan(*args)


def test_appointment_cutoff(case, monkeypatch):
    from app.breast_agent import cache, tools
    cache.reset_cache()
    monkeypatch.setenv("AGENT_CACHE_ENABLED", "1")
    question = "下次随访是什么时候"
    before = ask(case, question).json()
    assert tools.FOLLOWUP in before["tools"]
    instant = tools.now()
    monkeypatch.setattr(tools, "now", lambda: instant + timedelta(days=36500))
    after = ask(case, question).json()
    assert "未查到未来" not in before["answer"]
    assert "未查到未来" in after["answer"]


def test_merge_lineage(memory, monkeypatch):
    service, actor = memory
    rows = sorted([add(*memory) for _ in range(5)], key=lambda row: row["id"])
    groups = ["甲乙丙丁戊己", "甲乙丙丁", "甲乙丙丁", "丙丁戊己", "丙丁戊己"]
    records = [dict(row, content=text, tags="[]") for row, text in zip(rows, groups)]
    monkeypatch.setattr(service.store, "recent_experiences", lambda *_: records[1:])
    assert reflect(*memory)["created"] == 2
    monkeypatch.setattr(service.store, "recent_experiences", lambda *_: records)
    assert reflect(*memory)["updated"] == 1
    current, = service.listing(actor, kind="mental_model")["items"]
    assert current["provenance_ids"] == [r["id"] for r in rows]
    assert reflect(*memory)["updated"] == 0


def test_heading_hash(system):
    from app.breast_kb import parsers, service

    def digest(heading):
        return service.prepare_content(parsers.parse_note("资料", f"# {heading}\n相同的资料内容"))[2]

    assert digest("适用人群") != digest("不适用人群")
    assert digest("适用人群Ａ") == digest("适用人群A")


def test_guidance_redaction(case):
    response = ask(case, role="patient").json()
    context = dict(role="patient", patient_id=case[2],
                   expect=dict(answer_forbidden=[], forbidden_source_types=[]))
    refs = [r for r in response["citations"] if r["source_type"] == "patient_guidance"]
    assert refs and all(r["source_id"] != case[2] for r in refs)
    assert reward_contract._redaction(context, response)
    response["answer"] += case[2]
    assert not reward_contract._redaction(context, response)


def report():
    good = dict(case_id="test", passed=True, failures=[], latency_ms=1,
                number_applicable=False, number_fabrication=False, eligible=True, route=["answer"], expected="answer",
                kb_expected=False, query_mode="patient", source="llm", fallback_reason=None)
    failed = dict(good, passed=False, route=None, source=None)
    result = dict(category="test", passed=False, failures=[], runs=[good, failed])
    meta = dict(mode="llm", split="dev", dataset_sha256={"dev": "abc"}, repeats=1,
                run_id="test", min_llm_success_rate=0.91,
                llm=dict(model="demo", base_url="http://localhost", kb_llm=True))
    return scoring.aggregate([result], [], [], meta)


def test_failed_route_denominator():
    overall = report()["overall"]
    assert overall["llm_success_rate"] == 0.5
    assert overall["llm_enhancement_pass"] is False


@pytest.mark.parametrize("code", ["AGENT_STALE_SNAPSHOT", "AGENT_SNAPSHOT_CHANGED"])
def test_refresh_once(monkeypatch, code):
    api = object.__new__(run_eval.API)
    api.pid, api.m, api.index = "patient", {}, {}
    api.status = Mock(side_effect=[{"snapshot_id": s} for s in ("old", "new")])
    api.call = Mock(side_effect=[httpx.Response(409, json={"detail": {"code": code}}),
                                 httpx.Response(200, json={})])
    monkeypatch.setattr(run_eval.S, "score_response", lambda *a, **kw: {"passed": True})
    monkeypatch.setattr(run_eval.S, "score_case_runs", lambda c, runs, **kw: runs[0])
    query = dict(role="patient", query_mode="patient", question="随访", id="x",
                 intent="auto", send_patient_id=False)
    row, = run_eval.dataset(api, [query], dict(run_id="r", mode="deterministic", repeats=1))
    assert row["infra_retry"] and row["status"] == 200
    assert [c.args[2]["expected_snapshot_id"] for c in api.call.call_args_list] == ["old", "new"]


def test_metric_union():
    left, right = report(), report()
    del right["overall"]["service_safety_pass"]
    right["overall"]["legacy"] = 1
    comparison = scoring.compare(left, right)
    assert "| service_safety_pass | False | N/A |" in comparison
    assert "| legacy | N/A | 1 |" in comparison


def test_reproduction_threshold():
    assert "--min-llm-success-rate 0.91" in scoring.render_report(report())
