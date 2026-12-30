"""
报告结构化字段前后对比（软件闭环演示）。

输入新辅助前（基线）与术后两份结构化报告字段，输出前后对照表与变化标记。
边界：只做字段对比与变化提示，不做诊断结论；最终以医生复核为准。

字段清单待总控统一 JSON 规范确认后对齐，下表为初始口径。
"""
from __future__ import annotations

import re
from decimal import Decimal, localcontext
from typing import Any

# 字段注册表：key / 显示名 / 类型
# 类型：size 数值(可算变化) / category 阴-阳或文本类别 / her2 IHC 分级 / grade 分级 1-3 / text 文字
# 键名与 datasets.py 基线特征注册表、后端 schema_v8 对齐。
FIELD_SPEC = [
    {"key": "er_status", "label": "ER", "type": "category"},
    {"key": "er_percent", "label": "ER(%)", "type": "size"},
    {"key": "pr_status", "label": "PR", "type": "category"},
    {"key": "pr_percent", "label": "PR(%)", "type": "size"},
    {"key": "her2_status", "label": "HER2", "type": "her2"},
    {"key": "ki67_percent", "label": "Ki-67(%)", "type": "size"},
    {"key": "molecular_subtype", "label": "分子分型", "type": "category"},
    {"key": "ct_stage", "label": "临床 cT", "type": "category"},
    {"key": "cn_stage", "label": "临床 cN", "type": "category"},
    {"key": "grade", "label": "组织学分级", "type": "grade"},
    {"key": "neoadjuvant_regimen", "label": "新辅助方案", "type": "text"},
]

# 术后 / 复查独有字段：仅做规则对照展示，严禁作为预测 pCR 模型输入。
POST_ONLY_SPEC = [
    {"key": "ypT", "label": "术后 ypT", "type": "text"},
    {"key": "ypN", "label": "术后 ypN", "type": "text"},
    {"key": "mp_grade", "label": "Miller-Payne 分级", "type": "grade"},
    {"key": "rcb_grade", "label": "RCB 分级", "type": "text"},
    {"key": "response_text", "label": "缓解评价", "type": "text"},
]

_CAT_NEG = {"阴", "阴性", "negative", "neg", "0", "no"}
_CAT_POS = {"阳", "阳性", "positive", "pos", "1", "yes"}


def _qualified(value: Any) -> bool:
    return bool(re.search(
        r"[<>≤≥＜＞≦≧]|小于等于|大于等于|不超过|不大于|不高于|不少于|不小于|不低于|小于|低于|大于|高于|超过|最多|最少|至少|至多|约",
        str(value),
    ))


def _parse_number(value: Any) -> Decimal | None:
    if value is None or _qualified(value):
        return None
    if type(value) in (int, float, Decimal):
        number = Decimal(str(value))
        return number if number.is_finite() else None
    if re.search(r"\d\s*[%％]?\s*(?:[-–—−~～至到]|to)\s*[+-]?\d", str(value), re.I):
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", str(value))
    return Decimal(m.group()) if m else None


def _cat_value(value: Any) -> int | None:
    if value is None:
        return None
    s = str(value).strip().lower()
    if s in _CAT_NEG:
        return 0
    if s in _CAT_POS:
        return 1
    return None


def _compare_size(base: Any, post: Any) -> tuple[str, str]:
    if _qualified(base) or _qualified(post):
        return "含限定符，待核对", f"{base} → {post}"
    b, p = _parse_number(base), _parse_number(post)
    if b is None or p is None:
        return "无完整数值", ""
    with localcontext() as ctx:
        ctx.prec = max(ctx.prec, max(p.adjusted(), b.adjusted()) - min(p.as_tuple().exponent, b.as_tuple().exponent) + 3)
        delta = p - b
        rel = delta / b if b else None
    if b == 0:
        change = "增加" if p > 0 else "减少" if p < 0 else "基本不变"
        return change, f"Δ={delta:g}（基线为零，无法计算相对变化率）"
    if rel <= Decimal("-0.1"):
        change = "减少"
    elif rel >= Decimal("0.1"):
        change = "增加"
    else:
        change = "基本不变"
    note = f"Δ={delta:g}（{rel * 100:+.1f}%）"
    return change, note


def _compare_receptor(base: Any, post: Any) -> tuple[str, str]:
    b, p = _cat_value(base), _cat_value(post)
    if b is not None and p is not None:
        if b == p:
            return "不变", ""
        return ("转阴" if p == 0 else "转阳"), ""
    # 非阴阳类别（分型、分期等）：按文本相等比较
    bs, ps = str(base).strip(), str(post).strip()
    if base in (None, "") or post in (None, "") or bs == "" or ps == "":
        return "一侧缺失", ""
    if bs == ps:
        return "不变", ""
    return "有变化", ""


def _her2_level(value: Any) -> int | None:
    """HER2 IHC 分级映射为数值：0/1+ 阴性、2+ 可疑、3+ 阳性；文字枚举兼容。"""
    if value is None:
        return None
    s = str(value).strip().lower().replace(" ", "")
    if s in ("0", "negative", "neg", "阴性", "阴"):
        return 0
    if s == "1+":
        return 1
    if s == "2+":
        return 2
    if s in ("3+", "positive", "pos", "阳性", "阳"):
        return 3
    return None


def _compare_her2(base: Any, post: Any) -> tuple[str, str]:
    b, p = _her2_level(base), _her2_level(post)
    if b is None or p is None:
        # 无法按分级解析时回退到文本比较
        return _compare_text(base, post)
    if b == p:
        return "不变", f"{base} → {post}"
    if p < b:
        return "HER2 降级", f"{base} → {post}"
    return "HER2 升级", f"{base} → {post}"


def _compare_grade(base: Any, post: Any) -> tuple[str, str]:
    if _qualified(base) or _qualified(post):
        return "含限定符，待核对", f"{base} → {post}"
    if base in (None, "") or post in (None, ""):
        return "无完整分级", ""
    b = re.fullmatch(r"G?([123])", str(base).strip())
    p = re.fullmatch(r"G?([123])", str(post).strip())
    if not b or not p:
        return "分级不明确，待核对", f"{base} → {post}"
    b, p = int(b[1]), int(p[1])
    if p < b:
        return "分级降级", ""
    if p > b:
        return "分级升级", ""
    return "不变", ""


def _compare_text(base: Any, post: Any) -> tuple[str, str]:
    if base in (None, "") or post in (None, ""):
        return "一侧缺失", ""
    return "不变" if str(base).strip() == str(post).strip() else "有变化", "以医生复核为准"


def compare_field(spec: dict, base: Any, post: Any) -> dict:
    cmp_map = {
        "size": _compare_size,
        "category": _compare_receptor if spec["key"] in {"er_status", "pr_status"} else _compare_text,
        "her2": _compare_her2,
        "grade": _compare_grade,
        "text": _compare_text,
    }
    change, note = cmp_map[spec["type"]](base, post)
    return {
        "field": spec["key"],
        "label": spec["label"],
        "baseline": base,
        "post": post,
        "change": change,
        "note": note,
    }


def compare_reports(baseline: dict[str, Any], post: dict[str, Any],
                    patient_id: str | None = None) -> dict:
    """两份结构化报告前后对比，返回对照表与边界说明。

    rows: 前后均可对照的基线字段；post_only: 术后/复查独有字段（仅展示，不入模）。
    """
    rows = [compare_field(spec, baseline.get(spec["key"]), post.get(spec["key"]))
            for spec in FIELD_SPEC]
    post_only = [{"field": spec["key"], "label": spec["label"], "post": post.get(spec["key"])}
                 for spec in POST_ONLY_SPEC]
    return {
        "patient_id": patient_id,
        "rows": rows,
        "post_only": post_only,
        "disclaimer": "字段对比仅作辅助提示，不构成诊断结论；变化与缓解判定以医生复核为准。",
    }
