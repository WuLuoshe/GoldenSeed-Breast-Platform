import json

import httpx
import pytest

from test_breast_agent import ask, case, system
from test_breast_memory_rbac import api


@pytest.fixture(scope="module", autouse=True)
def isolated_app(system):
    # Bind the test DB before the standalone memory API imports app.settings.
    return system


@pytest.mark.parametrize("key", ["DATABASE_URL", "MIGRATION_DATABASE_URL"])
def test_reject_cached_database_before_migrations(tmp_path, key, monkeypatch):
    from app import settings
    from test_system import require_test_database

    for name in ("DATABASE_URL", "MIGRATION_DATABASE_URL"):
        monkeypatch.setattr(settings, name, "sqlite+aiosqlite:///" + (tmp_path / "app.db").as_posix())
    require_test_database(tmp_path)
    monkeypatch.setattr(settings, key, "sqlite+aiosqlite:///./runtime/breastcare.db")
    with pytest.raises(RuntimeError, match="Refusing migrations"):
        require_test_database(tmp_path)


@pytest.mark.parametrize("answer", ["我是您的乳腺外科医生。", "我亲自检查过您。", "本人是乳腺癌专家。"])
def test_no_clinician_impersonation(answer):
    from app.breast_agent.guardrails import safe_answer, safe_kb_answer
    assert not safe_answer(answer, {}, True)
    assert not safe_kb_answer(answer, [], True)


@pytest.mark.parametrize("role", ["patient", "clinician", "screener", "admin"])
def test_role_library_is_read_only(api, role):
    from app.breast_agent import llm, profiles, service
    from app.breast_agent.guardrails import classify
    from app.breast_memory.specialty import practices

    client, switch = api
    switch(role)
    view = client.get("status").json()["specialty"]
    assert view["role"] == role and view["practices"]
    assert client.get("items").json()["total"] == 0
    assert "HER2" not in str(view) or role == "clinician"
    for item in practices(role):
        assert item.source.startswith("https://www.cancer.gov/")
        assert classify(item.followup) is None
        assert service.plan(item.followup, "auto", role == "patient", [])
        for tab in item.tabs:
            assert profiles.resolve_profile(role, tab)
            prompt = llm.build_system_prompt("patient", role, tab)
            assert item.guidance in prompt and view["title"] in prompt
            assert item.source not in prompt
            if role == "patient":
                assert "HER2" not in prompt and "切缘" not in prompt
    assert not practices(role, "unknown")
    assert not practices("visitor")


def test_specialty_switch_and_disabled(api, monkeypatch):
    client, switch = api
    switch("clinician")
    assert "HER2" in client.get("status").text
    switch("patient")
    assert "HER2" not in client.get("status").text
    monkeypatch.setenv("AGENT_MEMORY_ENABLED", "0")
    assert client.get("status").json()["specialty"] is None


def test_specialty_offline_and_provider(case, monkeypatch, tmp_path):
    from app.breast_agent import llm
    from app.breast_memory.specialty import practices
    monkeypatch.setenv("AGENT_MEMORY_PATH", str(tmp_path / "memory.db"))
    monkeypatch.setenv("AGENT_MEMORY_ENABLED", "1")
    monkeypatch.setenv("AGENT_LLM_ENABLED", "0")
    question = "我的随访计划"
    tab = "followup"
    item = practices("patient", tab)[0]
    baseline = ask(case, question, "patient", workspace_tab=tab).json()
    assert item.followup in baseline["suggested_prompts"]
    assert item.guidance not in str(baseline)
    assert ask(case, "胸痛", "patient", workspace_tab=tab).json()["suggested_prompts"] == []
    seen = []

    async def provider(url, headers, payload):
        seen.append(payload["messages"])
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"answer":"请核对随访记录。"}'}}]})

    monkeypatch.setattr(llm, "_post", provider)
    monkeypatch.setattr(llm, "config", lambda: ("http://test", "fake", "model"))
    reply = ask(case, question, "patient", workspace_tab=tab).json()
    assert reply["source"] == "llm"
    system_message, user = seen[-1]
    assert item.guidance in system_message["content"]
    assert "乳腺专科就诊陪伴助手" in system_message["content"]
    assert "HER2" not in system_message["content"]
    assert question == json.loads(user["content"])["question"]
    assert item.guidance not in user["content"]
    assert reply["citations"] == baseline["citations"]
