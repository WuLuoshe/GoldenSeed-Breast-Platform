from uuid import uuid4


def _chunk(title, text, locator="正文", scope="public", chunk_id=None, tags=None):
    return {
        "chunk_id": chunk_id or uuid4().hex,
        "doc_id": str(uuid4()),
        "title": title,
        "filename": None,
        "scope": scope,
        "locator": locator,
        "text": text,
        "tags": tags or [],
        "source_url": None,
        "created_at": "2026-01-01T00:00:00Z",
    }


def _corpus():
    diet = _chunk(
        "化疗期间饮食安排",
        "治疗期间可少量多餐，选择清淡易消化的食物，保证蛋白质和水分摄入，具体可咨询营养师。",
        "饮食营养",
        chunk_id="diet",
    )
    her2 = _chunk(
        "HER2 阳性报告解读",
        "HER2 是病理检测指标，报告中的东西需要复核，具体怎么理解请咨询医生，什么情况下需补充检测。",
        "病理",
        chunk_id="her2",
    )
    med = _chunk(
        "靶向药服用方法",
        "怎么吃药需遵医嘱，按时服药，不要自行停药或换药，剂量调整请咨询医生。",
        "用药",
        chunk_id="med",
    )
    return diet, her2, med


def _search(chunks, query, limit=5):
    from app.breast_kb import retriever
    return retriever.enhanced_search_indexed(retriever.build_index(chunks), query, limit)


def test_colloquial_diet_queries_match_only_diet_evidence():
    diet, her2, med = _corpus()
    queries = (
        "吃东西",
        "吃饭",
        "吃的东西",
        "怎么吃",
        "吃什么",
        "吃啥",
        "化疗期间能吃点什么",
        "术后饮食要注意什么",
        "能吃海鲜吗",
        "没胃口怎么吃",
        "吃不下东西",
        "吃药期间饮食注意什么",
        "吃药期间能吃什么",
    )
    for query in queries:
        hits = _search([diet, her2, med], query)
        assert [hit.chunk_id for hit in hits] == ["diet"], query
        assert hits[0].score > 0, query


def test_missing_topic_evidence_degrades_to_empty():
    _, her2, med = _corpus()
    for query in ("吃东西", "吃饭", "怎么吃", "吃什么", "吃啥"):
        assert _search([her2, med], query) == [], query


def test_medication_queries_are_not_treated_as_diet():
    diet, her2, med = _corpus()
    for query in ("吃药", "怎么吃药", "吃什么药", "药怎么吃", "靶向药怎么吃", "吃药期间注意什么"):
        hits = _search([diet, her2, med], query)
        assert [hit.chunk_id for hit in hits] == ["med"], query
        assert _search([diet], query) == [], query


def test_diet_queries_keep_title_ranking_among_evidence_docs():
    strong = _chunk(
        "饮食营养安排",
        "饮食要清淡，注意蛋白质和维生素摄入。",
        "饮食",
        chunk_id="strong",
    )
    weak = _chunk(
        "术后生活护理",
        "术后恢复期间可记录进食和食欲变化，复诊时与医生沟通。",
        "护理",
        chunk_id="weak",
    )
    hits = _search([weak, strong], "饮食")
    assert [hit.chunk_id for hit in hits] == ["strong", "weak"]


def test_non_topic_query_order_is_unchanged():
    diet, her2, med = _corpus()
    hits = _search([diet, her2, med], "HER2 2+ 复核")
    assert [hit.chunk_id for hit in hits] == ["her2"]
    hits = _search([diet, her2, med], "靶向药服用")
    assert [hit.chunk_id for hit in hits] == ["med"]


def test_scoped_corpus_does_not_leak_or_drop_authorized_docs():
    public_her2 = _chunk(
        "HER2 阳性报告解读",
        "HER2 是病理检测指标，报告中的东西需要复核，具体怎么理解请咨询医生。",
        "病理",
        chunk_id="public-her2",
    )
    restricted_diet = _chunk(
        "饮食营养记录",
        "记录食欲、进食变化和食物种类，复诊时与营养师沟通。",
        "饮食",
        scope="clinical_staff",
        chunk_id="restricted-diet",
    )
    assert _search([public_her2], "吃东西") == []
    hits = _search([public_her2, restricted_diet], "吃东西")
    assert [hit.chunk_id for hit in hits] == ["restricted-diet"]
    assert hits[0].scope == "clinical_staff"


def test_basic_mode_uses_topic_match(monkeypatch):
    from app.breast_kb import retriever
    diet, her2, med = _corpus()
    monkeypatch.setenv("AGENT_KB_RETRIEVER_MODE", "basic")
    assert [hit.chunk_id for hit in retriever.hybrid_search([diet, her2, med], "吃东西", 5)] == ["diet"]
    assert retriever.hybrid_search([her2, med], "吃饭", 5) == []
    assert [hit.chunk_id for hit in retriever.hybrid_search([diet, her2, med], "怎么吃药", 5)] == ["med"]
