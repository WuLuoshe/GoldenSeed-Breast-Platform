"""
pCR 标签归一化与剔除规则。

字段来源（优先级从高到低）：
1. 后端 breast_clinical_profile.pcr_response（枚举 not_applicable/pending/pCR/non_pCR）
2. 原始数据集自带 label / pcr_label / final_label
3. 由 ypT/ypN、MP、RCB、near_pcr 等病理字段按临床口径推导

有效模型标签（二分类）：
    pCR       = 1   病理完全缓解
    non_pCR   = 0   未达完全缓解

业务流状态（不进训练与评测，直接剔除）：
    not_applicable  不适用（良性 / 未行新辅助等）
    pending         评估中

临床口径（主流 ypT0/is ypN0）：
    乳腺原发灶无浸润性癌细胞残留（允许单纯 DCIS，即 ypTis），
    且区域淋巴结无癌转移残留（ypN0）。

边界规则（与总控口径一致）：
- 仅残留原位癌（ypTis ypN0，无浸润癌）：判 pCR(1)。
- 淋巴结微转移（ypN1mi）或明确阳性（ypN+）：判 non_pCR(0)。
- 孤立肿瘤细胞 ITC（ypN0(i+)）：源数据有归类则沿用；自行归类保守判 non_pCR(0)。
- Miller-Payne：仅 MP G5 且 ypN0 判 pCR；MP G5 伴 ypN+ 及 MP G1–G4 判 non_pCR。
- RCB：RCB-0 = pCR；RCB-I/II/III = non_pCR。
- near-pCR / 部分缓解（PR）：统一 non_pCR(0)，不拆第三类。
- 标签缺失 / 未手术 / 未行新辅助：剔除出训练与评测集。

注意：术后 / 复查字段只用于规则对比展示，不得作为预测 pCR 的模型输入。
"""
from __future__ import annotations

from typing import Any

# 归一化后的合法二分类标签
VALID_LABELS = {"pcr": 1, "non_pcr": 0}
# 中文 / 常见写法别名（统一小写后匹配）
LABEL_ALIASES = {
    "病理完全缓解": 1, "完全缓解": 1, "pcr": 1, "cr": 1, "ypcr": 1,
    "未达完全缓解": 0, "非完全缓解": 0, "无pcr": 0, "non_pcr": 0,
    "non-pcr": 0, "nonpcr": 0, "noncr": 0,
}
EXCLUDE_STATES = {"not_applicable", "pending", "n/a", "na", "unknown"}

# 后端 breast_profile 落库字段名
STATUS_KEYS = ("pcr_response", "status")
LABEL_KEYS = ("pcr_response", "label", "pcr_label", "final_label", "pcr")


def _norm(value: Any) -> str:
    return str(value).strip().lower() if value is not None else ""


def _is_n0(ypn: str) -> bool:
    """严格 ypN0：不含微转移、ITC、阳性。"""
    if not ypn:
        return False
    if "mi" in ypn or "i+" in ypn or "itc" in ypn:
        return False
    if "+" in ypn or any(t in ypn for t in ("n1", "n2", "n3")):
        return False
    return "0" in ypn


def _is_n_positive(ypn: str) -> bool:
    if not ypn:
        return False
    if "mi" in ypn:
        return True
    return "+" in ypn or any(t in ypn for t in ("n1", "n2", "n3"))


def _is_itc(ypn: str) -> bool:
    return bool(ypn) and ("i+" in ypn or "itc" in ypn)


def _is_t0_is(ypt: str) -> bool:
    """原发灶无浸润：ypT0 / ypTis（原位癌）。"""
    if not ypt:
        return False
    return any(t in ypt for t in ("0", "is", "tis"))


def _read_status(raw: dict[str, Any]) -> tuple[str, Any]:
    for key in STATUS_KEYS:
        if raw.get(key) is not None:
            return _norm(raw[key]), raw[key]
    return "", None


def _read_direct_label(raw: dict[str, Any]) -> tuple[int | None, Any]:
    for key in LABEL_KEYS:
        value = raw.get(key)
        if value is None:
            continue
        s = _norm(value)
        if s in VALID_LABELS:
            return VALID_LABELS[s], value
        if s in LABEL_ALIASES:
            return LABEL_ALIASES[s], value
    return None, None


def resolve_label(raw: dict[str, Any]) -> tuple[int | None, str]:
    """
    返回 (label, reason)。label 为 None 表示该样本应剔除。
    reason 记录判定依据，便于评测报告追溯口径。
    """
    status, status_raw = _read_status(raw)
    if status in EXCLUDE_STATES:
        return None, f"剔除：业务状态 {status_raw}"

    if raw.get("surgery_done") is False or raw.get("neoadjuvant_done") is False:
        return None, "剔除：未手术或未行新辅助治疗"

    # 现成二分类标签直接沿用（以后端 pcr_response / 源表标签为准）
    direct, direct_raw = _read_direct_label(raw)
    if direct is not None:
        return direct, f"沿用源标签 {direct_raw}"

    ypt = _norm(raw.get("ypT"))
    ypn = _norm(raw.get("ypN"))
    mp = raw.get("mp_grade")
    rcb = _norm(raw.get("rcb_grade"))

    # RCB 分级
    if rcb in ("0", "rcb-0", "rcb0"):
        return 1, "RCB-0 判 pCR"
    if rcb in ("i", "ii", "iii", "rcb-i", "rcb-ii", "rcb-iii"):
        return 0, "RCB-I/II/III 判 non_pCR"

    # Miller-Payne：仅 G5 且 ypN0 判 pCR
    if mp is not None:
        try:
            mp_v = int(mp)
        except (TypeError, ValueError):
            mp_v = None
        if mp_v == 5 and _is_n0(ypn):
            return 1, "MP G5 且 ypN0 判 pCR"
        if mp_v is not None:
            return 0, f"MP G{mp_v}（或伴淋巴结阳性）判 non_pCR"

    # 淋巴结微转移 / 阳性 → non_pCR
    if _is_n_positive(ypn):
        return 0, "淋巴结微转移/阳性 判 non_pCR"
    # ITC 保守判 non_pCR
    if _is_itc(ypn):
        return 0, "淋巴结 ITC 保守判 non_pCR"

    # ypT0/is ypN0 → pCR
    if _is_t0_is(ypt) and _is_n0(ypn):
        return 1, "ypT0/is ypN0 判 pCR"

    # near-pCR / 部分缓解 → non_pCR
    if raw.get("near_pcr") is True or _norm(raw.get("response_text")) in ("near-pcr", "pr", "partial"):
        return 0, "near-pCR/部分缓解 判 non_pCR"

    return None, "剔除：标签信息不足，无法判定 pCR 口径"
