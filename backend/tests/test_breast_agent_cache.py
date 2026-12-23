from unittest.mock import AsyncMock, Mock

from test_breast_agent import ask, audits, case, system


def test_copy_ttl_lru(case, monkeypatch):
    from app.breast_agent import cache
    c = cache.BoundedTTLCache()
    monkeypatch.setenv("AGENT_CACHE_MAX_ENTRIES", "2")
    monkeypatch.setenv("AGENT_CACHE_TTL_SECONDS", "5")
    clock = Mock(return_value=0)
    monkeypatch.setattr(cache, "time", Mock(monotonic=clock))
    a, b, d = [("kb", i) for i in range(3)]
    original = [{"x": []}]
    c.set(a, original)
    original[0]["x"].append(1)
    c.set(b, original)
    c.get(a)[0]["x"].append(2)
    c.set(d, original)
    assert c.get(a) == [{"x": []}] and c.get(b) is None
    clock.return_value = 5
    assert c.get(a) is None
    monkeypatch.setenv("AGENT_CACHE_ENABLED", "0")
    c.set(b, original)
    assert c.get(b) is None


def test_key(case):
    from app.breast_agent.cache import patient_key
    params = ["patient", "actor", "pid", "snapshot", "auto", "patient", "问  题", "hybrid"]
    keys = {patient_key(*params)}
    for i in range(len(params)):
        keys.add(patient_key(*params[:i], "changed", *params[i+1:]))
    assert len(keys) == 9


def test_hit_rechecks_and_audits(case, monkeypatch):
    from app.breast_agent import cache, service
    cache.reset_cache()
    rewrite = AsyncMock(return_value=(None, None))
    check = AsyncMock(wraps=service.recheck)
    compose = Mock(wraps=service.compose)
    monkeypatch.setattr(service.llm, "rewrite", rewrite)
    monkeypatch.setattr(service, "recheck", check)
    monkeypatch.setattr(service, "compose", compose)
    first, second = [ask(case).json() for _ in range(2)]
    assert first["citations"] == second["citations"] and first["citations"]
    assert cache.cache_stats()["patient"]["hits"] == 1
    assert rewrite.await_count == compose.call_count == 2 and check.await_count == 4
    ids = {first["request_id"], second["request_id"]}
    assert len(ids) == 2 and ids <= {row["request_id"] for row in audits(case)}
    assert ask(case, "胸痛").json()["mode"] == "refusal"
    assert cache.cache_stats()["size"] == 1
    db = case[4]
    db.execute("UPDATE breast_clinical_profile SET clinical_summary='changed', updated_at=datetime('now','+1 day') WHERE patient_id=?", (case[2],))
    db.commit()
    assert ask(case).json()["snapshot_id"] != first["snapshot_id"]
    assert cache.cache_stats()["patient"]["misses"] == 2
