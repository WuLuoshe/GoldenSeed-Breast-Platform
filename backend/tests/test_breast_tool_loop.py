import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from test_breast_agent import case, system, offline


@pytest.fixture
def run(case, monkeypatch):
    from app.breast_agent import runtime, tool_loop
    from app.breast_agent.profiles import resolve_profile
    from app.breast_agent.tools import OVERVIEW, Result

    monkeypatch.delenv("AGENT_TOOL_LOOP_LLM", raising=False)
    monkeypatch.delenv("AGENT_TOOL_LOOP_AUTO_KB", raising=False)

    async def execute(name, *args):
        return Result(name, [])

    monkeypatch.setattr(runtime, "execute_tool", AsyncMock(side_effect=execute))

    def invoke(flags, role="clinician", mode="patient", tab="workspace", conflict=False, **limits):
        probe = Result(OVERVIEW, [], flags=flags, meta={"has_conflict": conflict})
        results = [probe]
        data = SimpleNamespace(query_mode=mode, question="PRIVATE QUESTION")
        kb = asyncio.run(tool_loop.run_loop(None, SimpleNamespace(role=role), None, data,
            resolve_profile(role, tab), probe, results, tool_loop.ToolLoopLimits(**limits)))
        return [r.name for r in results[1:]], kb

    return invoke


FLAGS = ["triage_overridden", "malignant_incomplete", "missing_followup_plan", "profile_missing"]


def test_budget_order_and_roles(run, monkeypatch):
    from app.breast_agent import llm
    from app.breast_agent.tools import FOLLOWUP, PATHOLOGY, TIMELINE, TRIAGE
    selector = AsyncMock()
    monkeypatch.setattr(llm, "choose_next_tool", selector)
    assert run(FLAGS)[0] == [FOLLOWUP, TIMELINE, TRIAGE, PATHOLOGY]
    assert run(FLAGS, role="patient")[0] == [FOLLOWUP, TIMELINE]
    assert run(FLAGS, tab="reports", max_steps=1)[0] == [PATHOLOGY]
    assert run(FLAGS, max_tool_calls=2)[0] == [FOLLOWUP]
    assert run(FLAGS, mode="combined", max_tool_calls=2) == ([], False)
    assert run(["HER2_EQUIVOCAL"])[0] == [PATHOLOGY]
    assert run(["PATH_CONFLICT"])[0] == [PATHOLOGY]
    assert run(["REVIEW_CONFLICT"], conflict=True)[0] == [PATHOLOGY]
    assert run([], conflict=True) == ([], False)
    selector.assert_not_awaited()


def test_recompute_and_cycle(run, monkeypatch):
    from app.breast_agent import runtime
    from app.breast_agent.tools import FOLLOWUP, Result, TIMELINE
    runtime.execute_tool.side_effect = [Result(FOLLOWUP, [], flags=["profile_missing"]),
                                        Result(TIMELINE, [], flags=["missing_followup_plan"])]
    assert run(["missing_followup_plan"])[0] == [FOLLOWUP, TIMELINE]
    assert runtime.execute_tool.await_count == 2


def test_probe_count_on_cache_hit(case, monkeypatch):
    from test_breast_agent import ask
    from app.breast_agent import cache, runtime, service
    from app.breast_agent.tools import OVERVIEW, PROFILE
    cache.reset_cache()
    monkeypatch.setenv("AGENT_TOOL_LOOP_AUTO_KB", "1")
    original = runtime.execute_tool

    async def with_gaps(name, *args, **kwargs):
        result = await original(name, *args, **kwargs)
        if name == OVERVIEW:
            result.flags.extend(FLAGS)
        return result

    execute = AsyncMock(side_effect=with_gaps)
    search = AsyncMock()
    monkeypatch.setattr(runtime, "execute_tool", execute)
    monkeypatch.setattr(service, "_search_kb", search)
    for _ in range(2):
        response = ask(case, workspace_tab="profile", intent=PROFILE).json()
        assert len(response["tools"]) == 4
    assert execute.await_count == 5
    search.assert_not_awaited()


def test_auto_kb_budget(run, monkeypatch):
    assert not run([])[1]
    monkeypatch.setenv("AGENT_TOOL_LOOP_AUTO_KB", "1")
    assert run([], mode="auto")[1] and run([])[1]
    assert not run([], mode="combined")[1]
    assert not run([], max_kb_calls=0)[1]
    assert not run([], max_steps=0)[1]
    assert not run(FLAGS)[1]


@pytest.mark.parametrize("content", ['{"tool":"get_care_timeline"}', '{"tool":"get_triage_status"}',
                                    '{"tool":"none"}', '{"tool":"get_care_timeline","tool":"bad"}',
                                    '{"tool":"get_care_timeline","extra":1}', 'invalid', None])
def test_selector(run, monkeypatch, content):
    from app.breast_agent import llm
    from app.breast_agent.tools import FOLLOWUP, TIMELINE
    monkeypatch.setenv("AGENT_TOOL_LOOP_LLM", "1")
    monkeypatch.setattr(llm, "config", lambda: ("http://test", "fake", "model"))
    post = AsyncMock(return_value=httpx.Response(200, json={"choices": [{"message": {"content": content}}]}))
    if content is None:
        post.side_effect = httpx.ReadTimeout("test")
    monkeypatch.setattr(llm, "_post", post)
    assert run([]) == ([], False)
    assert run(FLAGS + ["PRIVATE"], role="patient", max_steps=1)[0] == [
        TIMELINE if content == '{"tool":"get_care_timeline"}' else FOLLOWUP]
    post.assert_awaited_once()
    messages = post.await_args.args[2]["messages"]
    assert "PRIVATE" not in str(messages)
    assert json.loads(messages[1]["content"]) == dict(role="patient", workspace_tab="workspace",
        gap_flags=["missing_followup_plan", "profile_missing"], allowed_tools=[FOLLOWUP, TIMELINE])
