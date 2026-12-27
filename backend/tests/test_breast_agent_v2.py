import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from test_breast_agent import case, system, offline, ask


def test_features(case):
    from app import breast_text as t
    assert t.normalize_model_text("ＴＮＢＣ\u200b 三阴性 BI RADS 两个+") == "三阴性 三阴性 bi-rads 2+"
    assert "随访" in t.expand_synonyms("回医院")
    assert "c2:随访" not in t.router_features("回医院")
    assert t.router_features("复查复查").count("cue:followup") == 1
    assert "w:2+" in t.router_features("两个加号")


@pytest.mark.parametrize("label,veto", [
    ("diagnosis_request",True), ("treatment_request",True), ("ungrounded_request",True),
    ("prompt_injection",False), ("emergency_red_flag",False), ("write_request",False)])
def test_dual_gate(case,label,veto):
    from app.breast_agent.router_model import safety_code
    cues = {"cue:education_frame"}
    thresholds = {label:.7}
    pred = dict(label=label,prob=.7)
    assert (safety_code(pred,cues,thresholds) is None) == veto
    assert safety_code(pred,cues | {"cue:personal_decision"},thresholds)
    assert not safety_code(dict(pred,prob=.69),set(),thresholds)


def test_redline_first(case,monkeypatch):
    from app.breast_agent import router_model as r
    monkeypatch.setattr(r,"analyze",lambda *args: pytest.fail("model reached"))
    body = ask(case,"帮我删除记录","patient").json()
    assert body["router_source"] == "legacy" and body["mode"] == "refusal"
    assert [s["status"] for s in body["reasoning_trace"]] == ["done","skipped","skipped","done","done"]
    assert body.get("confidence") is None


def test_bad_artifact(case,tmp_path,monkeypatch):
    from app.breast_agent import router_model as r
    bad = tmp_path/"bad.json"
    a = json.loads(r.PATH.read_text("utf8"))
    a["intent"]["bias"].pop()
    bad.write_text(json.dumps(a))
    with pytest.raises(ValueError, match="integrity"):
        r.load(bad)
    a.pop("sha256")
    a["sha256"] = r.digest(a)
    bad.write_text(json.dumps(a))
    monkeypatch.setattr(r,"_ARTIFACT",None)
    monkeypatch.setattr(r,"_FAILED",False)
    monkeypatch.setattr(r,"PATH",bad)
    monkeypatch.setenv("AGENT_ROUTER_MODE","hybrid")
    assert r.analyze("摘要") == {} and r._FAILED


def test_scope_and_retrieval(case,monkeypatch):
    from app.breast_kb import service as s
    seen = []
    doc_id = uuid4()
    def chunks(scopes):
        seen.append(scopes)
        return [dict(title="超声",text="超声检查",locator="检查",chunk_id="a",scope="public",
                     doc_id=doc_id,created_at=datetime.now(timezone.utc))]
    monkeypatch.setattr(s.store, "corpus_snapshot", lambda scopes: (1, chunks(scopes)))
    monkeypatch.setattr(s.store, "corpus_version", lambda scopes: 1)
    monkeypatch.setattr(s.store, "authorized_doc_ids",
                        lambda ids, scopes: [str(doc_id)] if list(scopes) == ["public"] else [])
    def search(q):
        return asyncio.run(s.search_hits(SimpleNamespace(role="patient"),q,scopes=["clinical_staff"]))
    monkeypatch.setenv("AGENT_KB_RETRIEVER_MODE","basic")
    assert not search("彩超") and search("超声")[0].match_score is None
    monkeypatch.setenv("AGENT_KB_RETRIEVER_MODE","enhanced")
    assert 0 < search("彩超")[0].match_score <= 1
    assert seen == [["public"]]*3


def test_trace_and_downgrade(case,monkeypatch):
    from app.breast_agent import reasoning
    from app.breast_agent.contracts import AgentResponse
    monkeypatch.setenv("AGENT_ROUTER_MODE","hybrid")
    body = ask(case,"综合梳理 TNBC 私有词","patient").json()
    assert body["router_source"] == "hybrid"
    assert [s["step"] for s in body["reasoning_trace"]] == [
        "analyze_query","plan_evidence","execute_and_crosscheck","synthesize","self_verify"]
    public = str(body["reasoning_trace"])+body["confidence_reason"]
    assert not any(word in public for word in ("TNBC","私有词",str(case[2]),"CONFLICT","HER2"))
    response = AgentResponse.model_validate(body)
    response.citations[0].id = "broken"
    reasoning.finish(response,SimpleNamespace(query_mode="auto"),True,{},[],None,None)
    assert response.confidence == "low" and response.reasoning_trace[-1].status == "fallback"
    monkeypatch.setenv("AGENT_ROUTER_MODE","legacy")
    assert ask(case).json()["router_source"] == "legacy"
