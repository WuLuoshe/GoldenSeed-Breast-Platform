import asyncio
from unittest.mock import create_autospec

import httpx
import pytest

from fake_sglang_server import FakeSGLangServer


@pytest.fixture
def provider(monkeypatch):
    from app.breast_agent import llm
    for k, v in dict(ENABLED="1", MODEL="demo", API_KEY="fake", STRUCTURED_MODE="json_schema").items():
        monkeypatch.setenv("AGENT_LLM_" + k, v)
    return llm


def invoke(provider, server, monkeypatch, modes=("json_schema",)):
    monkeypatch.setenv("AGENT_LLM_BASE_URL", server.base_url)
    async def run():
        try:
            for i, mode in enumerate(modes):
                monkeypatch.setenv("AGENT_LLM_STRUCTURED_MODE", mode)
                facts = {"病变性质": "", "需人工复核": False, "已有随访计划": True, "档案已建立": True}
                answer, reason = await provider.rewrite(str(i), facts, True)
                if reason:
                    return reason
                assert answer
        finally:
            await provider.close_clients()
            assert asyncio.get_running_loop() not in provider._CLIENTS
    return asyncio.run(run())


def test_prefix_pool(provider, monkeypatch):
    with FakeSGLangServer() as server:
        assert invoke(provider, server, monkeypatch, ("json_schema", "off", "json_object", "?")) is None
        assert server.prefix_variants == len(server.client_ports) == 1
        assert [r["response_format"] for r in server.requests] == ["json_schema", None, "json_object", None]
        schema = server.requests[0]["payload"]["response_format"]["json_schema"]
        assert schema["strict"] and not schema["schema"]["additionalProperties"]
        invoke(provider, server, monkeypatch)
        assert len(server.client_ports) == 2


@pytest.mark.parametrize("mode,status", [("json_schema", 400), ("json_object", 422)])
def test_retry(provider, monkeypatch, mode, status):
    with FakeSGLangServer("unsupported_"+mode) as server:
        assert invoke(provider, server, monkeypatch, (mode,)) is None
        assert [r["status"] for r in server.requests] == [status, 200]
        assert server.structured_attempts == server.plain_attempts == 1


def test_client_timeout_then_server_shutdown_cancels_pending_reply(provider, monkeypatch):
    monkeypatch.setenv("AGENT_LLM_TIMEOUT", ".15")
    with FakeSGLangServer("timeout") as server:
        # Join the handler at server_close before checking for late writes.
        server.server.daemon_threads = False
        handler = server.server.RequestHandlerClass
        send = create_autospec(handler.send_response, side_effect=handler.send_response)
        monkeypatch.setattr(handler, "send_response", send)
        assert invoke(provider, server, monkeypatch) == "LLM_TIMEOUT"
        assert server.plain_attempts == 0 and server.structured_attempts == 1
        assert server.active == 1
    send.assert_not_called()
    assert server.active == 0


@pytest.mark.parametrize("mode,reason", [
    ("http_500", "HTTP_500"), ("unsafe_answer", "GUARDRAIL_REJECTED"),
    *((m, "PROVIDER_REJECTED") for m in ("tool_calls", "function_call", "refusal")),
    *((m, "INVALID_OUTPUT") for m in ("malformed_json", "extra_key", "duplicate_key", "non_string", "oversize")),
])
def test_failure(provider, monkeypatch, mode, reason):
    with FakeSGLangServer(mode) as server:
        assert invoke(provider, server, monkeypatch) == "LLM_"+reason
        assert server.plain_attempts == 0 and server.structured_attempts == 1


@pytest.mark.parametrize("status", [400, 401, 403, 429])
def test_final_http_status(provider, monkeypatch, status):
    calls = []
    async def post(url, headers, payload):
        calls.append(payload)
        return httpx.Response(status if len(calls) == 1 else 503)
    monkeypatch.setenv("AGENT_LLM_BASE_URL", "http://localhost")
    monkeypatch.setattr(provider, "_post", post)
    _, reason = asyncio.run(provider.rewrite("q", {}, True))
    assert len(calls) == (2 if status == 400 else 1)
    assert reason == f"LLM_HTTP_{503 if status == 400 else status}"


def test_null_tool_fields_allowed(provider, monkeypatch):
    async def post(url, headers, payload):
        return httpx.Response(200, json={"choices": [{"message": {
            "content": '{"answer":"请查阅已保存的随访安排。"}',
            "tool_calls": None,
            "function_call": None,
        }}]})
    monkeypatch.setenv("AGENT_LLM_BASE_URL", "http://localhost")
    monkeypatch.setattr(provider, "_post", post)
    facts = {"病变性质": "待确认", "管理阶段": "stage1", "需人工复核": False, "已有随访计划": True, "档案已建立": True}
    answer, reason = asyncio.run(provider.rewrite("我的随访安排", facts, True))
    assert answer == "请查阅已保存的随访安排。" and reason is None
