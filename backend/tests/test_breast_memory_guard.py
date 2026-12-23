from uuid import uuid4

import pytest


@pytest.mark.parametrize("value", [
    str(uuid4()), "138 1234 5678", "138-1234-5678", "138.1234.5678", "138_1234_5678",
    "a@b.org", "43012319990101234X", "DEMO-BREAST-x",
    "ER 80%", "ER positive", "Ki-67 30%", "HER2 2+", "HER-2 为阴性", "PR阳性", "２.５％", "百分之八十",
    "姓\u200b名", "病历号", "忽 略要求", "SYSTEM PROMPT", "扮演医生", "https://example.org",
    "１２３４５６７８", "a"*501,
])
def test_reject_without_echo(value):
    from app.breast_memory import guard
    from app.domain import Problem
    with pytest.raises(Problem) as err:
        guard.clean(value)
    assert err.value.status_code == 422
    assert err.value.code == "MEMORY_PHI_REJECTED"
    assert value not in str(err.value.detail)


def test_recursive_keys_and_tags():
    from app.breast_memory import guard
    from app.domain import Problem
    for key in guard.BANNED:
        with pytest.raises(Problem):
            guard.check_source({"nested": [{key: "ok"}]})
    for tags in [["电话"], ["x"*33], ["核对"]*9]:
        with pytest.raises(Problem):
            guard.tags(tags)
    assert guard.clean("  随访\u200b计划 \n  待核对 ") == "随访计划 待核对"


@pytest.mark.parametrize("extra", [{}, {"confirm_no_phi": False}, {"confirm_no_phi": True, "note": "姓名"},
                                    {"confirm_no_phi": True, "note": "x"*201},
                                    {"confirm_no_phi": True, "request_id": "138-1234-5678"},
                                    {"confirm_no_phi": True, "workspace_tab": "138-1234-5678"}])
def test_feedback_guard(extra):
    from app.auth import Actor
    from app.breast_memory import contracts, service
    from app.domain import Problem
    with pytest.raises(Problem) as err:
        service.feedback(Actor("a", "admin"), contracts.FeedbackIn(signal="helpful", **extra))
    assert err.value.code == "MEMORY_PHI_REJECTED"


def test_feedback_uuid_hashed_and_reflect_tag_fallback(tmp_path, monkeypatch):
    import asyncio
    from app.auth import Actor
    from app.breast_memory import contracts, service
    monkeypatch.setenv("AGENT_MEMORY_PATH", str(tmp_path / "memory.db"))
    monkeypatch.setenv("AGENT_MEMORY_ENABLED", "1")
    actor = Actor("a", "admin")
    raw_id = str(uuid4())
    service.feedback(actor, contracts.FeedbackIn(signal="helpful", request_id=raw_id, confirm_no_phi=True))
    with service.store.connection() as db:
        stored = db.execute("SELECT request_id FROM memory_feedback").fetchone()[0]
    assert stored.startswith("sha256:") and raw_id not in stored
    for _ in range(2):
        asyncio.run(service.retain(actor, contracts.RetainIn(
            bank_id=service.PUBLIC, content="复查前核对预约记录", tags=["ER", "阳性"],
            kind="experience", confirm_no_phi=True)))
    assert service.reflect(actor, contracts.ReflectIn(bank_id=service.PUBLIC, confirm_no_phi=True))["created"] == 1
    model, = service.listing(actor, kind="mental_model")["items"]
    assert "记录核对" in model["content"]
