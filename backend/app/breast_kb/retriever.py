from collections import OrderedDict
import threading
import math
import os
import numpy as np
from ..breast_text import active_groups, compact_text, expand_synonyms, normalize_model_text, retrieval_tokens, SYNONYM_GROUPS
import re
from ..breast_text import normalize, tokenize
from collections import Counter
from dataclasses import dataclass
from . import embeddings
from .embeddings import EmbeddingProvider

from . import contracts as C
from .parsers import safe_source_url
from .contracts import KbSearchHit as SearchHit


def get_embedding_provider() -> EmbeddingProvider | None:
    return embeddings.get_embedding_provider()


def _hit_fields(chunk):
    row = dict(chunk)
    row.pop("embedding", None)
    row.pop("embedding_model", None)
    row["source_url"] = safe_source_url(row.get("source_url"))
    return row


# General topic constraints for colloquial queries. Medication phrases are
# removed before topic detection so "吃药/怎么吃药/吃什么药" is not diet.
_MEDICATION_RE = re.compile(
    r"药(?:物)?(?:怎么|咋|如何|该|要|能|可以|能不能|要不要|该不该)(?:吃|服|用|喝)"
    r"|(?:怎么|咋|如何)(?:吃|服|用|喝)[^，。！？,.!?\s]{0,3}?药(?:物)?"
    r"|(?:吃|服|用|喝)(?:什么|啥|哪种|哪些|哪个)[^，。！？,.!?\s]{0,3}?药(?:物)?"
    r"|(?:吃|服|用|喝)(?:完|过|了)?药(?:物)?"
)
_DIET_RE = re.compile(
    r"饮食|营养|膳食|食谱|菜谱|忌口|食欲|胃口|进食|食物|食材|三餐|"
    r"早餐|午餐|晚餐|早饭|午饭|晚饭|加餐|"
    r"吃(?:的)?东西|吃(?:的)?饭|"
    r"吃(?:什么|啥|点(?:什么|啥)|哪些|哪种|多少|几顿|几餐)|"
    r"吃(?:不下|不想|不爱)|"
    r"(?:怎么|咋|如何|该|要|能|可以|能不能|要不要)吃|"
    r"能(?:不能)?喝|可以喝|喝水|饮水|饮酒|喝酒|喝(?:什么|啥)|"
    r"补品|保健品|维生素|蛋白质|蛋白粉|膳食纤维|粗粮|低脂|高蛋白|清淡|"
    r"辛辣|海鲜|发物|油腻|油炸|烧烤|腌制|生冷|水果|蔬菜|米饭|主食|"
    r"肉类|鸡蛋|牛奶|豆浆|豆腐|鱼虾|进补"
)
_MED_EVIDENCE_RE = re.compile(r"药|剂量|处方")


@dataclass(frozen=True)
class _TopicRule:
    name: str
    query: re.Pattern
    evidence: re.Pattern


_TOPIC_RULES = (_TopicRule("diet", _DIET_RE, _DIET_RE),)


def _strip_medication(text):
    return _MEDICATION_RE.sub(" ", normalize_model_text(text))


def _query_topics(query):
    text = _strip_medication(query)
    if any(rule.query.search(text) for rule in _TOPIC_RULES):
        return tuple(rule.name for rule in _TOPIC_RULES if rule.query.search(text))
    if text != normalize_model_text(query):
        return ("medication",)
    return ()


def _groups_for(query):
    groups = active_groups(query)
    if "diet" in _query_topics(query) or _strip_medication(query) == normalize_model_text(query):
        return groups
    diet = SYNONYM_GROUPS["diet"][0]
    return [group for group in groups if group != diet]


def _expand_query(query):
    text = normalize_model_text(query)
    return " ".join([text, *dict.fromkeys(
        term for group in _groups_for(query) for term in group if term not in text)])


def _chunk_topics(chunk):
    tags = chunk.get("tags")
    if isinstance(tags, (list, tuple)):
        tags = " ".join(map(str, tags))
    raw = "\n".join(str(chunk.get(key) or "") for key in ("title", "locator", "text"))
    if tags:
        raw += "\n" + str(tags)
    normalized = normalize_model_text(raw)
    text = _MEDICATION_RE.sub(" ", normalized)
    topics = tuple(rule.name for rule in _TOPIC_RULES if rule.evidence.search(text))
    if _MED_EVIDENCE_RE.search(normalized):
        topics += ("medication",)
    return topics


@dataclass
class ChunkDraft:
    ordinal: int
    locator: str
    text: str
    char_start: int
    char_end: int


def chunk_blocks(blocks):
    chunks = []
    for block in blocks:
        text = block.text.strip()
        start = 0
        while start < len(text):
            end = min(start + C.KB_CHUNK_MAX, len(text))
            if end < len(text):
                boundaries = [m.end() for m in re.finditer(r"[。！？!?；;\n]", text[start:end])]
                if boundaries and boundaries[-1] >= C.KB_CHUNK_TARGET:
                    end = start + boundaries[-1]
            chunks.append(ChunkDraft(len(chunks), block.locator[:120], text[start:end], start, end))
            if end == len(text):
                break
            start = end - C.KB_CHUNK_OVERLAP
    return chunks


def snippet(text, query, max_chars=C.KB_SNIPPET_CHARS):
    text = " ".join(re.sub(r"</?[A-Za-z][A-Za-z0-9-]*(?:\s[^<>]*)?/?>", "", text).split())
    if len(text) <= max_chars:
        return text
    folded = normalize(text)
    pos = min((i for t in tokenize(query) if (i := folded.find(t)) >= 0), default=0)
    start = max(0, min(pos - max_chars//3, len(text)-max_chars+1))
    end = start + max_chars - bool(start)
    return ("…" if start else "") + (text[start:end-1]+"…" if end < len(text) else text[start:])


def hybrid_search(chunks, query, limit=5):
    if os.getenv("AGENT_KB_RETRIEVER_MODE") != "basic":
        return enhanced_search(chunks, query, limit)
    terms = set(tokenize(query))
    topics = _query_topics(query)
    rows = []
    for row in chunks:
        if topics:
            flags = _chunk_topics(row)
            if not all(topic in flags for topic in topics):
                continue
        rows.append(row)
    if not terms or not rows:
        return []
    counts, df, lengths = [], Counter(), []
    for row in rows:
        freq = Counter(tokenize(row["title"]+"\n"+row["text"]))
        matches = terms.intersection(freq)
        df.update(matches)
        counts.append(({t: freq[t] for t in matches}, len(freq)))
        lengths.append(freq.total())
    n = len(rows)
    avg = sum(lengths)/n or 1
    scores = {}
    for i, (matches, size) in enumerate(counts):
        if matches:
            penalty = 1.5*(.25+.75*lengths[i]/avg)
            bm = math.fsum(math.log(1+(n-df[t]+.5)/(df[t]+.5))*f*2.5/(f+penalty)
                           for t, f in matches.items())
            scores[i] = (bm, len(matches)/(len(terms)+size-len(matches)))
        elif topics:
            scores[i] = (0.0, 0.0)
    fused = Counter()
    for col in (0, 1):
        order = sorted(scores, key=lambda i: (-scores[i][col], rows[i]["chunk_id"]))
        for rank, i in enumerate(order, 1):
            fused[i] += 1/(60+rank)
    order = sorted(scores, key=lambda i: (-fused[i], -scores[i][0], -scores[i][1], rows[i]["chunk_id"]))
    hits = []
    for i in order[:limit]:
        row = _hit_fields(rows[i])
        body = row.pop("text")
        hits.append(SearchHit(**row, snippet=snippet(body, query), score=round(fused[i], 6)))
    return hits


def phrase_bonus(q, doc):
    for n in range(min(12, len(q)), 3, -1):
        starts = np.linspace(0, len(q)-n, min(8, len(q)-n+1), dtype=int)
        if any(q[i:i+n] in doc for i in starts):
            return min(n/8, 1)
    return 0


def cosines(query, docs):
    # Sparse document norms include all terms. Only query columns need a dot product.
    counts = [Counter(retrieval_tokens(d)) for d in docs]
    df = Counter(t for row in counts for t in row)
    idf = {t: 1+math.log((1+len(docs))/(1+n)) for t,n in df.items()}
    yield from _cosines(query, idf, (_unit(row, idf) for row in counts))


@dataclass(frozen=True)
class CorpusIndex:
    chunks: list
    docs: list
    freqs: list
    df: Counter
    n: int
    avg: float
    penalties: list
    idf: dict
    vectors: list
    expanded_tokens: list
    raw_model_tokens: list
    raw_groups: list
    titles: list
    locators: list
    compact: list
    embedding_model: str | None
    dense: np.ndarray | None
    mask: np.ndarray | None
    topics: tuple = ()


def _tokens(text):
    return {t for t in retrieval_tokens(text) if not t.startswith("c1:")}


def _unit(row, idf):
    weights = {t: (1+math.log(f))*idf[t] for t, f in row.items() if t in idf}
    norm = math.sqrt(math.fsum(w*w for w in weights.values())) or 1
    return {t: w/norm for t, w in weights.items()}


def _cosines(query, idf, vectors):
    q = _unit(Counter(retrieval_tokens(query)), idf)
    vec = np.array(list(q.values()))
    for d in vectors:
        yield float(np.array([d.get(t, 0.) for t in q]) @ vec)


def _dense_index(chunks, model):
    if not model:
        return None, None
    valid = {}
    for i, row in enumerate(chunks):
        if row.get("embedding_model") != model:
            continue
        try:
            valid[i] = embeddings.normalize(embeddings.unpack(row.get("embedding")))
        except (TypeError, ValueError, OverflowError):
            continue
    if not valid:
        return None, None
    dimension = Counter(v.size for v in valid.values()).most_common(1)[0][0]
    matrix = np.zeros((len(chunks), dimension), dtype=np.float32)
    mask = np.zeros(len(chunks), dtype=bool)
    for i, vector in valid.items():
        if vector.size == dimension:
            matrix[i] = vector
            mask[i] = True
    return matrix, mask


def build_index(chunks, embedding_model=None):
    raw = [r["title"]+"\n"+r["text"] for r in chunks]
    docs = [expand_synonyms(d) for d in raw]
    n = len(docs)
    freqs = [Counter(tokenize(d)) for d in docs]
    df = Counter(t for f in freqs for t in f)
    avg = sum(f.total() for f in freqs)/max(1, n) or 1
    counts = [Counter(retrieval_tokens(d)) for d in docs]
    vector_df = Counter(t for row in counts for t in row)
    idf = {t: 1+math.log((1+n)/(1+count)) for t, count in vector_df.items()}
    return CorpusIndex(chunks, docs, freqs, df, n, avg,
        [1.5*(.25+.75*f.total()/avg) for f in freqs], idf, [_unit(row, idf) for row in counts],
        [_tokens(d) for d in docs], [set(tokenize(normalize_model_text(d))) for d in raw],
        [active_groups(d) for d in raw], [_tokens(expand_synonyms(r["title"])) for r in chunks],
        [_tokens(expand_synonyms(r["locator"])) for r in chunks], [compact_text(d) for d in docs],
        embedding_model, *_dense_index(chunks, embedding_model),
        tuple(_chunk_topics(r) for r in chunks))


def enhanced_search(chunks, query, limit):
    return enhanced_search_indexed(build_index(chunks), query, limit)


def enhanced_search_indexed(index, query, limit, query_vector=None, embedding_model=None,
                            min_similarity=None):
    chunks, docs, n, df = index.chunks, index.docs, index.n, index.df
    q = _expand_query(query)
    terms = set(tokenize(q))
    if not chunks or (not terms and query_vector is None):
        return []
    bm = []
    for f, penalty in zip(index.freqs, index.penalties):
        bm.append(math.fsum(math.log(1+(n-df[t]+.5)/(df[t]+.5))*f[t]*2.5/(f[t]+penalty)
                            for t in terms.intersection(f)))
    scale = max(bm) or 1
    groups = _groups_for(query)
    original = set(tokenize(normalize_model_text(query)))
    topics = _query_topics(query)
    doc_topics = ()
    if topics:
        doc_topics = index.topics if len(index.topics) == len(chunks) else tuple(
            _chunk_topics(row) for row in chunks)
    def topic_ok(i):
        return all(topic in doc_topics[i] for topic in topics)
    qt = _tokens(q)
    def overlap(tokens):
        return len(qt & tokens)/max(1,len(qt))
    ranked = []
    for i, cosine in enumerate(_cosines(q, index.idf, index.vectors)):
        if topics:
            if not topic_ok(i):
                continue
        else:
            # Require a lexical anchor, so incidental single characters cannot create a KB answer.
            if not bm[i]:
                continue
            # A fragment of an appended synonym (e.g. 记录 within 就诊记录)
            # cannot establish relevance without direct overlap or a shared concept.
            if not original.intersection(index.raw_model_tokens[i]) and not any(
                    group in index.raw_groups[i] for group in groups):
                continue
        row = chunks[i]
        dt = index.expanded_tokens[i]
        jac = len(qt & dt)/max(1,len(qt | dt))
        coverage = sum(any(t in docs[i] for t in group) for group in groups)/max(1,len(groups))
        phrase = phrase_bonus(compact_text(q), index.compact[i])
        rerank = .35*overlap(index.titles[i])+.25*overlap(index.locators[i])+.25*coverage+.15*phrase
        score = min(1., .50*bm[i]/scale+.15*jac+.25*cosine+.10*rerank)
        if topics and not bm[i] and not score:
            score = 1e-6
        ranked.append((-score,-bm[i]/scale,-cosine,row["chunk_id"],i))
    if (index.dense is not None and index.embedding_model == embedding_model
            and query_vector is not None and os.getenv("AGENT_KB_RETRIEVER_MODE") != "basic"):
        try:
            vector = embeddings.normalize(query_vector)
        except (ValueError, TypeError, OverflowError):
            vector = None
        if vector is not None and vector.size == index.dense.shape[1]:
            threshold = embeddings.min_similarity() if min_similarity is None else min_similarity
            lexical = {i: -neg for neg, _, _, _, i in ranked}
            ranked = []
            for i, similarity in enumerate(index.dense @ vector):
                if topics and not topic_ok(i):
                    continue
                cosine = float(similarity)
                if i not in lexical and not (index.mask[i] and cosine >= threshold):
                    continue
                score = lexical.get(i, 0.)
                fused = .65 * score + .35 * min(1., max(0., cosine))
                ranked.append((-fused, -score, -cosine, chunks[i]["chunk_id"], i))
    hits = []
    for neg, _, _, _, i in sorted(ranked)[:limit]:
        row = _hit_fields(chunks[i])
        body = row.pop("text")
        hits.append(SearchHit(**row,snippet=snippet(body,q),score=round(-neg,6),match_score=round(-neg,6)))
    return hits


_indexes = OrderedDict()
_index_lock = threading.RLock()
_stats = Counter(hits=0, misses=0, evictions=0)


def _capacity():
    try:
        return max(0, int(os.getenv("AGENT_KB_INDEX_MAX_ENTRIES", "8")))
    except ValueError:
        return 8


def get_cached_index(key):
    with _index_lock:
        index = _indexes.get(key)
        if index is not None:
            _indexes.move_to_end(key)
        _stats["hits" if index is not None else "misses"] += 1
        return index


def put_cached_index(key, index):
    with _index_lock:
        if key in _indexes:
            _indexes.move_to_end(key)
            return _indexes[key]
        for old in list(_indexes):
            if old[:-1] == key[:-1]:
                del _indexes[old]
                _stats["evictions"] += 1
        _indexes[key] = index
        while len(_indexes) > _capacity():
            _indexes.popitem(last=False)
            _stats["evictions"] += 1
        return index


def clear_index_cache():
    with _index_lock:
        _indexes.clear()
        _stats.clear()
        _stats.update(hits=0, misses=0, evictions=0)


def index_cache_stats():
    with _index_lock:
        return dict(_stats, size=len(_indexes), max_entries=_capacity())
