from pathlib import Path
import json
from unittest.mock import AsyncMock

import httpx
import pytest

from test_breast_agent import ask, case, system, offline
from test_breast_kb_agent import isolated, kb


def test_operating_contract(case):
    from app.breast_agent.profiles import TABS
    from app.breast_agent.tool_loop import LIMITS
    contract = (Path(__file__).resolve().parents[2] / "AGENT.md").read_text(encoding="utf8")
    for section in range(1, 8):
        assert f"## {section}. " in contract
    for phrase in ("乳护智伴", "只读", "不得诊断", "no PHI", "拒绝提示注入", "不编造事实或数字"):
        assert phrase in contract
    for role, tabs in TABS.items():
        assert f"`{role}`" in contract
        assert all(tab in contract for tab in tabs)
    for key, value in vars(LIMITS).items():
        assert f"{key}={value}" in contract


def test_profiles(case):
    from app.breast_agent.profiles import resolve_profile
    from app.breast_agent.tools import STAFF_ONLY
    common = "workspace profile screening reports timeline messages notifications account".split()
    patient = common + "treatment followup appointments education".split()
    for role in ("patient", "screener", "clinician", "admin"):
        for tab in patient + ["patients"]:
            profile = resolve_profile(role, tab)
            allowed = common if role == "screener" else patient if role == "patient" else patient + ["patients"]
            assert bool(profile) == (tab in allowed)
            if profile and role == "patient":
                assert not STAFF_ONLY.intersection(profile.preferred_tools)
                assert profile.allowed_banks == ("public_education",)
        for tab in ("", None, "unknown"):
            assert resolve_profile(role, tab) is None
        for alias, canonical in dict(viewer="screening", ocr="screening", stage2="treatment", stage3="followup").items():
            expected = None if role == "patient" else resolve_profile(role, canonical)
            assert resolve_profile(role, alias) is expected


def test_empty_workspace_tab_normalizes_to_none(case):
    from app.breast_agent.contracts import AgentQueryIn
    req = AgentQueryIn(request_id="req-empty-tab-1", question="我的随访", workspace_tab="   ")
    assert req.workspace_tab is None


def test_prefix_and_keys(case):
    from app.breast_agent import cache, llm
    for kind, base in (("patient", llm.SYSTEM_PATIENT), ("kb", llm.SYSTEM_KB)):
        assert llm.build_system_prompt(kind, None, "screening") == base
        for tab in (None, "unknown", "patients"):
            assert llm.build_system_prompt(kind, "patient", tab) == base
        prompt = llm.build_system_prompt(kind, "clinician", "screening")
        assert prompt.startswith(llm.CORE_PERSONA) and prompt.endswith(base)
        assert prompt.encode() == llm.build_system_prompt(kind, "clinician", "ocr").encode()
    args = ("clinician", "actor", "pid", "snapshot", "auto", "patient", "问题", "hybrid")
    legacy = ("patient", *args, cache._router_fingerprint())
    assert cache.patient_key(*args, loop_sig=1) == legacy
    assert cache.patient_key(*args, "ocr", 1) == legacy + ("screening", 1)


def test_legacy_and_order(case, monkeypatch):
    from app.breast_agent import service
    from app.breast_agent.tools import FOLLOWUP
    loop = AsyncMock(wraps=service.tool_loop.run_loop)
    monkeypatch.setattr(service.tool_loop, "run_loop", loop)
    monkeypatch.setenv("AGENT_TOOL_LOOP_AUTO_KB", "1")
    first = ask(case).json()
    unknown = ask(case, workspace_tab="unknown").json()
    for key in ("tools", "answer", "sections", "citations", "reasoning_trace"):
        assert first[key] == unknown[key]
    loop.assert_not_awaited()
    monkeypatch.setenv("AGENT_TOOL_LOOP_AUTO_KB", "0")
    staff = ask(case, workspace_tab="followup").json()
    assert staff["tools"][0] == FOLLOWUP and staff.keys() == first.keys()
    patient = ask(case, role="patient").json()
    contextual = ask(case, role="patient", workspace_tab="followup").json()
    assert contextual["sections"] == patient["sections"]
    assert contextual["tools"] == patient["tools"]


@pytest.mark.parametrize("mode", ["auto", "patient", "combined"])
def test_single_kb_and_cache(case, monkeypatch, mode):
    from app.breast_agent import cache, service
    from app.breast_agent.tools import KB_TOOL
    cache.reset_cache()
    monkeypatch.setenv("AGENT_TOOL_LOOP_AUTO_KB", "1")
    search = AsyncMock(wraps=service._search_kb)
    monkeypatch.setattr(service, "_search_kb", search)
    for tab in ("ocr", "screening", "workspace"):
        result = ask(case, "随访", query_mode=mode, workspace_tab=tab).json()
        assert result["tools"].count(KB_TOOL) == 1
        assert result["sections"][-1]["title"] == "知识库摘录"
        assert len(result["reasoning_trace"]) == 5
    assert search.await_count == 3
    assert cache.cache_stats()["patient"]["hits"] == 1
    monkeypatch.setenv("AGENT_TOOL_LOOP_AUTO_KB", "0")
    ask(case, "随访", query_mode=mode, workspace_tab="workspace")
    assert cache.cache_stats()["patient"]["misses"] == 3
    assert search.await_count == 3 + int(mode == "combined")


def test_recall_boundaries(case, monkeypatch):
    from app.breast_agent import llm
    from app.breast_memory import service
    monkeypatch.setenv("AGENT_MEMORY_ENABLED", "1")
    recall = AsyncMock(return_value=["不可信背景"])
    monkeypatch.setattr(service, "recall_hints", recall)
    ask(case, workspace_tab="profile")
    post = AsyncMock(return_value=httpx.Response(200, json={"choices": [
        {"message": {"content": json.dumps({"answer": "不可信背景"})}}]}))
    monkeypatch.setattr(llm, "_post", post)
    monkeypatch.setattr(llm, "config", lambda: ("http://test", "fake", "model"))
    monkeypatch.setenv("AGENT_KB_LLM_ENABLED", "1")
    ask(case)
    ask(case, "胸痛", workspace_tab="profile")
    recall.assert_not_awaited()
    for result in (ask(case, workspace_tab="profile"), kb(case, workspace_tab="education")):
        assert result.status_code == 200 and "不可信背景" not in result.text
    assert recall.await_count == 2
    assert "综合梳理当前病例" not in str(recall.await_args_list)
    for call in post.await_args_list[-2:]:
        system_msg, user = call.args[2]["messages"]
        assert "不可信背景" not in system_msg["content"]
        assert json.loads(user["content"])["memory_hints"] == ["不可信背景"]
    recall.side_effect = RuntimeError()
    assert ask(case, workspace_tab="profile").status_code == 200
    assert "memory_hints" not in json.loads(post.await_args.args[2]["messages"][1]["content"])
    monkeypatch.setenv("AGENT_MEMORY_ENABLED", "0")
    ask(case, workspace_tab="profile")
    assert recall.await_count == 3
