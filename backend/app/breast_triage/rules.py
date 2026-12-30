"""Transparent expert rules for breast pre-screening triage hints.

Rules are deliberately declarative: each hit carries a Chinese rationale so the
clinician can see why the model leaned a certain way. Rules never produce a
diagnosis; the final band is still a review-required auxiliary hint.
"""
from __future__ import annotations

from typing import Any

SUSPICIOUS = "suspicious"
BENIGN = "benign"


def _lesion(record: dict[str, Any]) -> dict[str, Any]:
    return record["lesion"]


def _rf(record: dict[str, Any]) -> dict[str, Any]:
    return record["risk_factors"]


def _receptors(record: dict[str, Any]) -> dict[str, Any]:
    return record["receptors"]


RULES: list[dict[str, Any]] = [
    {
        "rule_id": "R01_spiculated_margin",
        "direction": SUSPICIOUS,
        "label": "边缘毛刺",
        "rationale": "病灶边缘呈毛刺状（spiculated），为恶性征象提示。",
        "weight": 1.0,
        "match": lambda r: _lesion(r).get("margin") == "spiculated",
    },
    {
        "rule_id": "R02_pleomorphic_calcification",
        "direction": SUSPICIOUS,
        "label": "多形性钙化",
        "rationale": "可见多形性微小钙化，需进一步影像与病理评估。",
        "weight": 0.9,
        "match": lambda r: _lesion(r).get("calcification") == "pleomorphic",
    },
    {
        "rule_id": "R03_linear_branching_calcification",
        "direction": SUSPICIOUS,
        "label": "细线分支状钙化",
        "rationale": "细线分支状（fine linear branching）钙化，恶性风险提示。",
        "weight": 1.0,
        "match": lambda r: _lesion(r).get("calcification") == "fine_linear_branching",
    },
    {
        "rule_id": "R04_skin_nipple_retraction",
        "direction": SUSPICIOUS,
        "label": "皮肤/乳头回缩",
        "rationale": "存在皮肤凹陷或乳头回缩表现。",
        "weight": 0.9,
        "match": lambda r: bool(
            _lesion(r).get("skin_retraction") or _lesion(r).get("nipple_retraction")
        ),
    },
    {
        "rule_id": "R05_lymph_node_enlarged",
        "direction": SUSPICIOUS,
        "label": "腋窝淋巴结肿大",
        "rationale": "触及或影像提示腋窝淋巴结肿大。",
        "weight": 0.9,
        "match": lambda r: bool(_lesion(r).get("lymph_node_enlarged")),
    },
    {
        "rule_id": "R06_family_history_irregular_shape",
        "direction": SUSPICIOUS,
        "label": "家族史合并形态不规则",
        "rationale": "有乳腺癌家族史且病灶形态不规则。",
        "weight": 0.7,
        "match": lambda r: (
            _rf(r).get("family_history_breast_cancer") is True
            and _lesion(r).get("shape") == "irregular"
        ),
    },
    {
        "rule_id": "R_birads_6",
        "direction": SUSPICIOUS,
        "label": "BI-RADS 6 类",
        "rationale": "请医生核对既有病理结论，模型概率不能替代病理报告。",
        "weight": 1.0,
        "match": lambda r: _lesion(r).get("birads") == "6",
    },
    {
        "rule_id": "R07_birads_4c_5",
        "direction": SUSPICIOUS,
        "label": "BI-RADS 4C/5 类",
        "rationale": "影像 BI-RADS 4C 或 5 类，恶性可能性高。",
        "weight": 1.0,
        "match": lambda r: _lesion(r).get("birads") in {"4C", "5"},
    },
    {
        "rule_id": "R08_birads_4b",
        "direction": SUSPICIOUS,
        "label": "BI-RADS 4B 类",
        "rationale": "影像 BI-RADS 4B 类，建议活检进一步明确。",
        "weight": 0.6,
        "match": lambda r: _lesion(r).get("birads") == "4B",
    },
    {
        "rule_id": "R09_benign_morphology",
        "direction": BENIGN,
        "label": "良性形态学表现",
        "rationale": "类圆/椭圆形、边界清晰，且无恶性形态钙化。",
        "weight": 0.7,
        "match": lambda r: (
            _lesion(r).get("shape") in {"oval", "round"}
            and _lesion(r).get("margin") == "circumscribed"
            and _lesion(r).get("calcification") in {"none", "typical_benign"}
        ),
    },
    {
        "rule_id": "R10_mobile_lump",
        "direction": BENIGN,
        "label": "可推动肿块",
        "rationale": "查体肿活动度良好，偏良性表现（不能替代影像与病理）。",
        "weight": 0.5,
        "match": lambda r: _rf(r).get("palpable_mobile_lump") is True,
    },
    {
        "rule_id": "R11_birads_3",
        "direction": BENIGN,
        "label": "BI-RADS 3 类",
        "rationale": "影像 BI-RADS 3 类（可能良性），建议短期随访。",
        "weight": 0.5,
        "match": lambda r: _lesion(r).get("birads") == "3",
    },
    {
        "rule_id": "R12_birads_0",
        "direction": "indeterminate",
        "label": "BI-RADS 0 类",
        "rationale": "影像评估尚未完成，需补充评估。",
        "weight": 0.0,
        "match": lambda r: _lesion(r).get("birads") == "0",
    },
    {
        "rule_id": "R13_birads_4a",
        "direction": "indeterminate",
        "label": "BI-RADS 4A 类",
        "rationale": "影像低度可疑，需复核并评估活检。",
        "weight": 0.0,
        "match": lambda r: _lesion(r).get("birads") == "4A",
    },
]


def evaluate(record: dict[str, Any]) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    for rule in RULES:
        if rule["match"](record):
            hits.append({
                "rule_id": rule["rule_id"],
                "label": rule["label"],
                "rationale": rule["rationale"],
                "weight": rule["weight"],
                "direction": rule["direction"],
            })
    return hits


def _strong_suspicious(hits: list[dict[str, Any]]) -> bool:
    return any(
        hit["direction"] == SUSPICIOUS and hit["weight"] >= 0.8 for hit in hits
    )


def decide(malignant_prob: float, hits: list[dict[str, Any]]) -> str:
    """Combine rule evidence with model probability into an auxiliary band.

    A strong suspicious rule can never be downgraded to benign by probability.
    """
    if _strong_suspicious(hits) or malignant_prob >= 0.65:
        return SUSPICIOUS
    if any(hit["direction"] == "indeterminate" for hit in hits):
        return "indeterminate"
    benign_hit = any(hit["direction"] == BENIGN for hit in hits)
    if malignant_prob <= 0.35 and benign_hit:
        return BENIGN
    return "indeterminate"
