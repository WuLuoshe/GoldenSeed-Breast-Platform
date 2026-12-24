"""Process-local evidence cache. Keys and values never leave memory."""
import hashlib
import os
import pickle
import threading
import time
from collections import Counter, OrderedDict
from copy import deepcopy

from . import router_model


def kb_key(path, scopes, version, query_mode, query, limit, retriever_mode,
           doc_filter=None, embedding_model=None):
    if doc_filter is not None:
        doc_filter = tuple(sorted(set(map(str, doc_filter))))
    return ("kb", str(path), tuple(sorted(set(scopes))), version, query_mode, query, limit, retriever_mode,
            doc_filter, embedding_model)


_artifact_lock = threading.Lock()
_last_model = _fingerprint = None


def _router_fingerprint():
    global _last_model, _fingerprint
    model = router_model.artifact()
    if model is None:
        return None
    with _artifact_lock:
        if model is not _last_model:
            _fingerprint = hashlib.sha256(pickle.dumps(model, protocol=5)).hexdigest()
            _last_model = model
        return _fingerprint


def patient_key(role, actor_id, patient_id, snapshot_id, intent, query_mode, question, router_mode,
                workspace_tab=None, loop_sig=None):
    key = ("patient", role, str(actor_id), str(patient_id), snapshot_id, intent, query_mode,
            question, router_mode, _router_fingerprint())
    if workspace_tab is None:
        return key
    from .profiles import resolve_profile
    profile = resolve_profile(role, workspace_tab)
    return key + (profile.workspace_tab, loop_sig) if profile else key


def _limits():
    try:
        return (max(0, int(os.getenv("AGENT_CACHE_MAX_ENTRIES", "256"))),
                max(0., float(os.getenv("AGENT_CACHE_TTL_SECONDS", "60"))))
    except ValueError:
        return 256, 60.


class BoundedTTLCache:
    def __init__(self):
        self.lock = threading.Lock()
        self.entries = OrderedDict()
        self.counts = {ns: Counter(hits=0, misses=0, evictions=0) for ns in ("kb", "patient")}

    def _evict(self, key):
        del self.entries[key]
        self.counts[key[0]]["evictions"] += 1

    def get(self, key):
        if os.getenv("AGENT_CACHE_ENABLED", "1") != "1":
            return None
        with self.lock:
            maximum, ttl = _limits()
            while len(self.entries) > maximum:
                self._evict(next(iter(self.entries)))
            if key in self.entries:
                start, duration, value = self.entries[key]
                if time.monotonic() - start < min(duration, ttl):
                    self.entries.move_to_end(key)
                    self.counts[key[0]]["hits"] += 1
                    return deepcopy(value)
                self._evict(key)
            self.counts[key[0]]["misses"] += 1

    def set(self, key, value):
        if os.getenv("AGENT_CACHE_ENABLED", "1") != "1" or not value:
            return
        if key[0] == "patient":
            if not isinstance(value, tuple) or len(value) != 3 or not value[1]:
                return
        elif key[0] != "kb" or not isinstance(value, list):
            return
        with self.lock:
            maximum, ttl = _limits()
            now = time.monotonic()
            for old, (start, duration, _) in list(self.entries.items()):
                if now - start >= min(duration, ttl):
                    self._evict(old)
            if maximum and ttl:
                self.entries[key] = now, ttl, deepcopy(value)
                self.entries.move_to_end(key)
            while len(self.entries) > maximum:
                self._evict(next(iter(self.entries)))

    def clear(self):
        with self.lock:
            self.entries.clear()
            for counts in self.counts.values():
                counts.clear()
                counts.update(hits=0, misses=0, evictions=0)

    def stats(self):
        with self.lock:
            sizes = Counter(key[0] for key in self.entries)
            maximum, _ = _limits()
            namespaces = {ns: dict(c, size=sizes[ns], max_entries=maximum) for ns, c in self.counts.items()}
            return dict(**{k: sum(c[k] for c in self.counts.values()) for k in ("hits", "misses", "evictions")},
                        size=len(self.entries), max_entries=maximum, **namespaces)


_cache = BoundedTTLCache()
cache_get = _cache.get
cache_set = _cache.set
cache_stats = _cache.stats
reset_cache = clear_cache = _cache.clear
