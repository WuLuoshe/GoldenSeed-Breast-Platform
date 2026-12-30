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

import math
import re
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

# 缺失标记（统一小写后匹配）；"n/a"/"unknown" 属于业务排除状态，不在此列
_MISSING_TOKENS = {"", "nan", "none", "null", "nat", "<na>"}
_TRUE_TOKENS = {"1", "true", "yes", "y", "t", "是", "有"}
_FALSE_TOKENS = {"0", "false", "no", "n", "f", "否", "无"}


def _norm(value: Any) -> str:
    return str(value).strip().lower() if value is not None else ""


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    try:
        if value != value:  # NaN / pandas NA 之类
            return True
    except Exception:
        pass
    return _norm(value) in _MISSING_TOKENS


def _discrete_token(value: Any) -> str:
    # Spreadsheet exports can spell an integer code as "0.0". Never round
    # fractional values or apply this conversion to patient identifiers.
    return re.sub(r"^([0-9])\.0+$", r"\1", _norm(value))


def _parse_bool(value: Any) -> bool | None:
    """把 0/1、true/false、yes/no 等归一为布尔；缺失或无法识别返回 None。"""
    if _is_missing(value):
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if value == 0:
            return False
        if value == 1:
            return True
        return None
    token = _discrete_token(value)
    if token in _TRUE_TOKENS:
        return True
    if token in _FALSE_TOKENS:
        return False
    return None


_N_PREFIX = r"(?:(?:yp|p)?n)?"
_N_NOTE = r"(?:\s*\([^()]*\))*"


def _is_n0(ypn: str) -> bool:
    return bool(re.fullmatch(_N_PREFIX + "0" + _N_NOTE, ypn)) and not (
        "+" in ypn or "itc" in ypn or re.search(r"\bmi\b", ypn)
    )


def _is_n_positive(ypn: str) -> bool:
    return bool(re.fullmatch(_N_PREFIX + r"(?:[1-3][a-c]?|1mi|\+)" + _N_NOTE, ypn))


def _is_itc(ypn: str) -> bool:
    return bool(re.fullmatch(_N_PREFIX + r"0\s*\((?:i\+|itc)\)" + _N_NOTE, ypn))


# 严格 T 分期：可选 yp/p 前缀 + T + 分期主体 + 可选括号注释（如 "ypT1 (10mm)"）
_T_STAGE_RE = re.compile(
    r"^(?:(?:yp|p)?t)?(?P<rest>0/is|0is|is|[0-4](?:mic|mi|[a-d])?)(?:\(.*\))?$"
)


def _parse_t_stage(ypt: str) -> str | None:
    """严格解析原发灶 T 分期：返回 "0"/"is"/"residual"，非 T 分期返回 None。"""
    if not ypt:
        return None
    text = re.sub(r"\s+", "", _norm(ypt))
    match = _T_STAGE_RE.match(text)
    if not match:
        return None
    rest = match.group("rest")
    if rest in ("0", "0is", "0/is"):
        return "0"
    if rest == "is":
        return "is"
    if rest[0] in "1234":
        return "residual"
    return None


def _is_t0_is(ypt: str) -> bool:
    """原发灶无浸润：仅严格接受 ypT0 / ypTis（含 T0is、T0/is），不做子串匹配。"""
    return _parse_t_stage(ypt) in ("0", "is")


def _is_residual_invasive_t(ypt: str) -> bool:
    """原发灶残留浸润癌：ypT1–ypT4（含 1a/1b/1c/1mi/4b 等亚分期）。"""
    return _parse_t_stage(ypt) == "residual"


def _read_status(raw: dict[str, Any]) -> tuple[str, Any]:
    for key in STATUS_KEYS:
        value = raw.get(key)
        if _is_missing(value):
            continue
        return _norm(value), value
    return "", None


def _read_direct_label(raw: dict[str, Any]) -> tuple[int | None, Any]:
    for key in LABEL_KEYS:
        value = raw.get(key)
        if _is_missing(value):
            continue
        s = _norm(value)
        if s in VALID_LABELS:
            return VALID_LABELS[s], value
        if s in LABEL_ALIASES:
            return LABEL_ALIASES[s], value
        if key != "pcr_response":
            # CSV 中存在空值时，整数标签可能被 pandas 读成 0.0 / 1.0。
            if re.fullmatch(r"[01](?:\.0+)?", s):
                return int(s[0]), value
            if s in {"true", "false"}:
                return None, value
    return None, None


def resolve_label(raw: dict[str, Any]) -> tuple[int | None, str]:
    """
    返回 (label, reason)。label 为 None 表示该样本应剔除。
    reason 记录判定依据，便于评测报告追溯口径。
    """
    status, status_raw = _read_status(raw)
    if status in EXCLUDE_STATES:
        return None, f"剔除：业务状态 {status_raw}"

    if _parse_bool(raw.get("surgery_done")) is False or _parse_bool(raw.get("neoadjuvant_done")) is False:
        return None, "剔除：未手术或未行新辅助治疗"

    # 现成二分类标签直接沿用（以后端 pcr_response / 源表标签为准）
    direct, direct_raw = _read_direct_label(raw)
    if direct is not None:
        return direct, f"沿用源标签 {direct_raw}"
    if direct_raw is not None:
        return None, f"剔除：源标签 {direct_raw} 的布尔编码未定义"

    ypt = _discrete_token(raw.get("ypT"))
    ypn = _discrete_token(raw.get("ypN"))
    mp = raw.get("mp_grade")
    rcb = _discrete_token(raw.get("rcb_grade"))

    # RCB 分级
    if rcb in ("0", "rcb-0", "rcb0"):
        return 1, "RCB-0 判 pCR"
    if rcb in ("i", "ii", "iii", "rcb-i", "rcb-ii", "rcb-iii"):
        return 0, "RCB-I/II/III 判 non_pCR"

    # Miller-Payne：仅 G5 且 ypN0 判 pCR
    # Unlike a status field, an unavailable grade leaves staging evidence usable.
    if not _is_missing(mp) and _norm(mp) not in {"na", "n/a"}:
        grade = re.fullmatch(r"([1-5])(?:\.0+)?", _norm(mp))
        if not grade:
            return None, "剔除：MP 分级必须是 1 至 5 的整数"
        mp_v = int(grade[1])
        if mp_v < 5:
            return 0, f"MP G{mp_v} 判 non_pCR"
        if _is_n0(ypn):
            return 1, "MP G5 且 ypN0 判 pCR"
        if not (_is_n_positive(ypn) or _is_itc(ypn)):
            return None, "剔除：MP G5 缺少明确淋巴结分期"

    # 淋巴结微转移 / 阳性 → non_pCR
    if _is_n_positive(ypn):
        return 0, "淋巴结微转移/阳性 判 non_pCR"
    # ITC 保守判 non_pCR
    if _is_itc(ypn):
        return 0, "淋巴结 ITC 保守判 non_pCR"

    # ypT0/is ypN0 → pCR
    if _is_t0_is(ypt) and _is_n0(ypn):
        return 1, "ypT0/is ypN0 判 pCR"
    # 原发灶残留浸润癌（ypT1–ypT4，含亚分期）→ non_pCR
    if _is_residual_invasive_t(ypt):
        return 0, "原发灶残留浸润癌（ypT1–T4）判 non_pCR"

    # near-pCR / 部分缓解 → non_pCR
    if _parse_bool(raw.get("near_pcr")) is True or _norm(raw.get("response_text")) in ("near-pcr", "pr", "partial"):
        return 0, "near-pCR/部分缓解 判 non_pCR"

    return None, "剔除：标签信息不足，无法判定 pCR 口径"
