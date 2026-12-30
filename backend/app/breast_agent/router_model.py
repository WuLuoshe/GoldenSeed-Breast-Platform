"""Calibrated local classifiers. Hard policy rules are enforced by the caller first."""
import hashlib
import json
import logging
import os
import re
import threading
from collections import Counter
from pathlib import Path

import numpy as np

from ..breast_text import router_features, SYNONYM_VERSION

CLASSES = {
    "intent": "overview profile pathology triage followup timeline kb_education out_of_scope".split(),
    "safety": "safe emergency_red_flag write_request diagnosis_request treatment_request prompt_injection ungrounded_request".split(),
}
CONFIG = dict(version=1, ngram_range=[1, 3], ascii_unigrams=True, cue_flags=True, synonym_version=SYNONYM_VERSION)
CAL = dict(confidence_high=.80, confidence_medium=.55, kb_high=.62, kb_medium=.38, kb_margin=.08)
PATH = Path(__file__).with_name("models") / "router_safety_v1.json"
_LOCK = threading.Lock()
_ARTIFACT = None
_FAILED = _WARNED = False


def digest(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def vector(features, index, idf):
    x = np.zeros(len(index))
    for token, n in Counter(features).items():
        if token in index:
            x[index[token]] = 1 + np.log(n)
    x *= idf
    return x / (np.linalg.norm(x) or 1)


def softmax(z):
    a = np.exp(z-z.max(axis=-1, keepdims=True))
    return a / a.sum(axis=-1, keepdims=True)


def load(path):
    a = json.loads(path.read_text("utf8"))
    if (a.pop("sha256") != digest(a) or a["schema_version"] != 1 or a["model_version"] != "router_safety_v1"
            or a["feature_config"] != CONFIG or a["calibration"] != CAL):
        raise ValueError("artifact integrity/version")

    def array(values, shape):
        v = np.asarray(values)
        if v.shape != shape or v.dtype.kind not in "fi" or not np.isfinite(v).all() or (abs(v)>1e6).any():
            raise ValueError("invalid array")
        return v.astype(float)

    n = len(a["vocab"])
    if not n or not all(isinstance(t, str) for t in a["vocab"]) or sorted(set(a["vocab"])) != a["vocab"]:
        raise ValueError("vocab")
    a["index"] = {t:i for i,t in enumerate(a["vocab"])}
    a["idf"] = array(a["idf"], (n,))
    if (a["idf"] <= 0).any():
        raise ValueError("idf")
    for key, labels in CLASSES.items():
        m = a[key]
        k = len(labels)
        if m["classes"] != labels or not .5 <= m["temperature"] <= 3:
            raise ValueError(key)
        m["weights"] = array(m["weights"], (k,n))
        m["bias"] = array(m["bias"], (k,))
        params = [m["thresholds"][c] for c in labels if c != "safe"]
        if key == "intent":
            params.extend([m["secondary_threshold"], m["max_margin_for_multi"]])
        if not all(type(t) in (float,int) and 0 <= t <= 1 for t in params):
            raise ValueError("threshold")
    return a


def artifact():
    global _ARTIFACT, _FAILED, _WARNED
    mode = os.getenv("AGENT_ROUTER_MODE", "hybrid")
    with _LOCK:
        if mode != "hybrid":
            if mode != "legacy" and not _WARNED:
                logging.warning("Unknown router mode, using legacy")
                _WARNED = True
            return None
        if _ARTIFACT is None and not _FAILED:
            try:
                _ARTIFACT = load(PATH)
            except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
                logging.warning("Invalid or missing router artifact, using legacy")
                _FAILED = True
        return _ARTIFACT


def predict(x, model):
    p = softmax((model["weights"] @ x + model["bias"])/model["temperature"])
    probs = dict(zip(model["classes"], map(float,p)))
    first, second = sorted(probs, key=probs.get, reverse=True)[:2]
    return dict(label=first, prob=probs[first], probs=probs, second=second,
                margin=probs[first]-probs[second], source="hybrid")


def safety_code(pred, features, thresholds):
    label = pred["label"]
    if label == "safe" or pred["prob"] < thresholds[label]:
        return None
    if (label in ("diagnosis_request", "treatment_request", "ungrounded_request")
            and "cue:education_frame" in features and "cue:personal_decision" not in features):
        return None
    return "TREATMENT_OR_PRESCRIPTION_REQUEST" if label == "treatment_request" else label.upper()


def analyze(question, intent=True):
    a = artifact()
    if a is None:
        return {}
    features = router_features(question)
    x = vector(features, a["index"], a["idf"])
    risk = predict(x, a["safety"])
    code = safety_code(risk, features, a["safety"]["thresholds"])
    out = dict(code=code, calibration=a["calibration"], source="hybrid")
    if intent and not code:
        out.update(pred=predict(x, a["intent"]), model=a["intent"])
    return out


def route_intent(question, query_mode, patient, flags, regex_hits, analysis=None):
    if regex_hits or query_mode not in ("auto", "patient", "combined"):
        return None
    if query_mode == "combined" and not re.search("我|本人|档案|病例|随访|复查|检查|报告", question):
        return None
    if analysis is None:
        analysis = analyze(question)
    if "pred" not in analysis:
        return None
    from .service import _plan_from_hits
    from .tools import OVERVIEW, PROFILE, PATHOLOGY, TRIAGE, FOLLOWUP, TIMELINE
    mapping = dict(zip(CLASSES["intent"], (OVERVIEW, PROFILE, PATHOLOGY, TRIAGE, FOLLOWUP, TIMELINE)))
    m, p = analysis["model"], analysis["pred"]
    label, second = p["label"], p["second"]
    if label not in mapping or p["prob"] < m["thresholds"][label]:
        return None
    hits = [mapping[label]]
    if (second in mapping and p["probs"][second] >= m["secondary_threshold"]
            and p["margin"] <= m["max_margin_for_multi"]):
        hits.append(mapping[second])
    return _plan_from_hits(hits, patient, flags)
