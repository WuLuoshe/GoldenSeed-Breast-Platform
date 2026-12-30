import asyncio
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest


def finish(source, *, cid="c1", scope="public", fallback=None):
    from app.breast_agent import reasoning

    ref = NS(id=cid, tool="search_knowledge_base", source_type="kb_chunk", kb_scope=scope)
    response = NS(mode="kb", source=source, answer="乳腺癌", fallback_reason=None,
                  tools=[ref.tool], citations=[ref], sections=[NS(citation_ids=["c1"])],
                  navigation=["profile"], suggested_prompts=["继续"],
                  guardrail=NS(decision="pass", code=None, manual_review_required=True))
    return reasoning.finish(response, NS(query_mode="kb"), True, {}, [], None, None,
                            fallback_answer=fallback)


def test_llm_fallback_is_verified():
    result = finish("llm", fallback="请查看随访记录")
    assert result.mode == "kb" and result.answer == "请查看随访记录"
    assert result.source == "deterministic"
    assert result.fallback_reason == "SELF_VERIFY_LLM_FALLBACK"


@pytest.mark.parametrize("source,cid,scope,code", [
    ("deterministic", "c2", "public", "UNGROUNDED_REQUEST"),
    ("deterministic", "c1", "clinical_staff", "OUT_OF_SCOPE"),
    ("llm", "c1", "clinical_staff", "OUT_OF_SCOPE"),
])
def test_invalid_evidence_refused(source, cid, scope, code):
    from app.breast_agent.guardrails import REFUSALS

    result = finish(source, cid=cid, scope=scope, fallback="请查看随访记录")
    assert result.mode == "refusal" and result.answer == REFUSALS[code]
    assert result.guardrail.decision == "refuse" and result.guardrail.code == code
    assert not result.guardrail.manual_review_required
    for field in ("tools", "sections", "citations", "navigation", "suggested_prompts"):
        assert getattr(result, field) == []


FACTS = {"需人工复核": True, "档案已建立": True, "已有随访计划": True}


@pytest.mark.parametrize("answer", [
    "尚无随访计划", "没有随访计划", "未建立随访安排", "不必人工确认", "不需要再次复核",
    "尚未建立档案", "没有生成临床档案", "您已完成复查", "患者已经做完了检查", "今天是晴天", "明天天气多云",
])
def test_contradictions(answer):
    from app.breast_agent.guardrails import safe_answer

    assert not safe_answer(answer, FACTS, True)


def test_supported_and_benign_statements():
    from app.breast_agent.guardrails import safe_answer

    assert safe_answer("预防感冒，天气转凉注意保暖。", FACTS, True)
    assert safe_answer("您已完成复查", dict(FACTS, 记录="已完成复查"), True)
    for bad in ("未安排任何随访", "暂时没有随访", "尚未建档", "目前还没建档"):
        assert not safe_answer(bad, FACTS, True), bad


@pytest.fixture
def provider(monkeypatch):
    from app.breast_agent import llm

    monkeypatch.delenv("AGENT_LLM_ALLOW_EXTERNAL", raising=False)
    for key, value in dict(ENABLED="1", BASE_URL="http://127.0.0.1:11434/v1", API_KEY="test", MODEL="demo").items():
        monkeypatch.setenv("AGENT_LLM_" + key, value)
    monkeypatch.setenv("AGENT_KB_LLM_ENABLED", "1")
    monkeypatch.setattr(llm, "_post", AsyncMock())
    return llm


def test_loopback_default(provider, monkeypatch):
    for host in ("localhost", "127.0.0.1", "[::1]"):
        monkeypatch.setenv("AGENT_LLM_BASE_URL", f"http://{host}:11434/v1")
        assert provider.config()
    monkeypatch.setenv("AGENT_LLM_BASE_URL", "ftp://127.0.0.1:11434/v1")
    assert not provider.config()
    monkeypatch.setenv("AGENT_LLM_BASE_URL", "https://llm.test/v1")
    assert not provider.config()
    monkeypatch.setenv("AGENT_TOOL_LOOP_LLM", "1")
    assert asyncio.run(provider.choose_next_tool("patient", None, [], [])) is None
    provider._post.assert_not_called()
    monkeypatch.setenv("AGENT_LLM_ALLOW_EXTERNAL", "1")
    assert provider.config()


def test_phi_never_reaches_transport(provider):
    phone = "13800138000"
    card = "11010119900101123X"
    hit = NS(title="资料", locator="摘要", snippet=card)
    blocked = (None, "LLM_PHI_BLOCKED")
    assert asyncio.run(provider.rewrite(phone, FACTS, True)) == blocked
    assert asyncio.run(provider.rewrite("138\n00138000", FACTS, True)) == blocked
    for sep in ("\f", "\v", "\b"):
        assert asyncio.run(provider.rewrite(f"138{sep}0013{sep}8000", FACTS, True)) == blocked
    assert asyncio.run(provider.rewrite("记录", dict(FACTS, 备注=card), False)) == blocked
    assert asyncio.run(provider.rewrite_kb("资料", [], True, memory_hints=[phone])) == blocked
    assert asyncio.run(provider.rewrite_kb("资料", [hit], True)) == blocked
    provider._post.assert_not_called()
