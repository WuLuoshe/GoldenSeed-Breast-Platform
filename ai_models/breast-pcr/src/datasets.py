"""
表格数据集适配器（pCR 疗效评估主干）。

特征只取**治疗前基线**字段；术后 / 复查字段只进字段对比展示，
绝不作为预测 pCR 模型的输入（防泄露红线）。

字段分两层（对齐后端 feature/breast-followup-backend 的 schema_v8）：
1. 后端 breast_clinical_profile 已建模（治疗前基线）：
   er_status/er_percent、pr_status/pr_percent、her2_status、ki67_percent、
   molecular_subtype；age 在 patient 表（demo 中位于 patient.age）。
2. 原始 117+333 数据集可能提供、但后端 profile 暂未建模的可选字段：
   ct_stage、cn_stage、grade、neoadjuvant_regimen。缺列自动兜底，不影响跑通。

记录格式兼容三种：
- 扁平 dict（原始数据表 / CSV 行）
- 后端导出：{"patient": {...}, "breast_profile": {...}}（如 demo-cases-breast-v1.json）
- 顶层 {"cases": [...]} / {"records": [...]} 包裹的 json
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from labels import STATUS_KEYS, _discrete_token, _is_missing, resolve_label

# 治疗前基线特征：键 -> 类型（numeric / cat）
FEATURE_COLS: dict[str, str] = {
    # —— 后端 breast_clinical_profile 已建模 ——
    "er_status": "cat",
    "er_percent": "numeric",
    "pr_status": "cat",
    "pr_percent": "numeric",
    "her2_status": "cat",
    "ki67_percent": "numeric",
    "molecular_subtype": "cat",
    # —— patient 表 ——
    "age": "numeric",
    # —— 原始数据集可选（后端暂未建模，缺列兜底）——
    "ct_stage": "cat",
    "cn_stage": "cat",
    "grade": "cat",
    "neoadjuvant_regimen": "cat",
}

# 后端已建模字段（用于文档与对接说明）
BACKEND_PROFILE_COLS = [
    "er_status", "er_percent", "pr_status", "pr_percent",
    "her2_status", "ki67_percent", "molecular_subtype",
]
SOURCE_ONLY_COLS = ["age", "ct_stage", "cn_stage", "grade", "neoadjuvant_regimen"]

NUMERIC_COLS = [k for k, v in FEATURE_COLS.items() if v == "numeric"]
CAT_COLS = [k for k, v in FEATURE_COLS.items() if v == "cat"]

# 仅用于打标签 / 剔除，不作为模型特征
LABEL_SOURCE_COLS = [
    "pcr_response", "status", "label", "pcr_label", "final_label",
    "ypT", "ypN", "mp_grade", "rcb_grade", "near_pcr", "response_text",
    "surgery_done", "neoadjuvant_done",
]


# ---------- 枚举归一化（中文 / 英文 / 后端枚举统一） ----------

def _norm_receptor(value: Any) -> str:
    if pd.isna(value):
        return "unknown"
    s = _discrete_token(value)
    if s in ("positive", "pos", "+", "阳性", "阳", "1", "yes", "有"):
        return "positive"
    if s in ("negative", "neg", "-", "阴性", "阴", "0", "no", "无"):
        return "negative"
    if s in ("unknown", "unk", "未知", "na", "n/a", ""):
        return "unknown"
    return s


def _norm_her2(value: Any) -> str:
    if pd.isna(value):
        return "unknown"
    s = _discrete_token(value).replace(" ", "")
    if s in ("0", "1+", "2+", "3+"):
        return s
    if s in ("positive", "pos", "阳性", "阳"):
        return "positive"
    if s in ("negative", "neg", "阴性", "阴"):
        return "negative"
    if s in ("equivocal", "equiv", "可疑", "不确定", "临界"):
        return "equivocal"
    if s in ("unknown", "unk", "未知", "na", "n/a", ""):
        return "unknown"
    return s


def _norm_subtype(value: Any) -> str:
    if pd.isna(value):
        return "unknown"
    raw = str(value).strip()
    low = raw.lower().replace(" ", "").replace("-", "")
    if low in ("luminala", "la", "luminala"):
        return "Luminal A"
    if low in ("luminalb", "lb"):
        return "Luminal B"
    if low in ("her2+", "her2positive", "her2enriched", "her2", "her2阳性"):
        return "HER2+"
    if low in ("tnbc", "triplenegative", "triplenegativebreastcancer", "三阴性"):
        return "TNBC"
    return raw


def _norm_integer_category(value: Any) -> str:
    if pd.isna(value) or str(value).strip() in _MISSING:
        return "unknown"
    # Preserve stage text, case and leading zeros. Only drop a zero fraction.
    return re.sub(r"^([0-9]+)\.0+$", r"\1", str(value).strip())


CAT_NORMALIZERS = {
    "er_status": _norm_receptor,
    "pr_status": _norm_receptor,
    "her2_status": _norm_her2,
    "molecular_subtype": _norm_subtype,
    "grade": _norm_integer_category,
    "ct_stage": _norm_integer_category,
    "cn_stage": _norm_integer_category,
}


_EMPTY = {"", "NaN", "nan", "NULL", "null", "None", "<NA>"}
_MISSING = _EMPTY | {"NA", "N/A", "n/a"}


def _missing_value(value: Any) -> bool:
    return pd.isna(value) or str(value).strip() in _MISSING


def load_records(path: str | Path) -> list[dict]:
    p = Path(path)
    if p.suffix.lower() == ".csv":
        # Keep identifiers and stages lexical. NA/N/A are exclusion states in
        # status columns, but missing values in e.g. patient IDs and features.
        df = pd.read_csv(p, dtype=str, keep_default_na=False)
        for key in df.columns:
            markers = _EMPTY if key in STATUS_KEYS else _MISSING
            df[key] = df[key].mask(df[key].str.strip().isin(markers))
        return df.to_dict("records")
    with open(p, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("cases", "records", "data", "items"):
            if isinstance(data.get(key), list):
                return data[key]
        return [data]
    raise ValueError(f"无法识别的数据集结构: {type(data)}")


def flatten_record(rec: dict) -> dict:
    """把后端嵌套格式（patient / breast_profile）拍平成顶层字段，顶层优先。"""
    flat = dict(rec)
    bp = rec.get("breast_profile")
    if isinstance(bp, dict):
        for k, v in bp.items():
            # NA/N/A in status columns explicitly exclude a case, even when
            # the nested profile has a usable label.
            if k in STATUS_KEYS:
                if _is_missing(flat.get(k)):
                    flat[k] = v
            elif k in FEATURE_COLS and _missing_value(flat.get(k)):
                flat[k] = v
            else:
                flat.setdefault(k, v)
    patient = rec.get("patient")
    if isinstance(patient, dict):
        if _missing_value(flat.get("age")) and patient.get("age") is not None:
            flat["age"] = patient["age"]
        if _missing_value(flat.get("patient_id")):
            flat["patient_id"] = patient.get("patient_id")
            if _missing_value(flat["patient_id"]):
                flat["patient_id"] = patient.get("id")
    return flat


def _encode(df: pd.DataFrame, train_idx):
    """只用训练行拟合填补值、标准化参数和类别词表。"""
    parts, names = [], []

    if NUMERIC_COLS:
        num = df.reindex(columns=NUMERIC_COLS).apply(pd.to_numeric, errors="coerce")
        num = num.fillna(num.iloc[train_idx].median().fillna(0.0))
        scaler = StandardScaler().fit(num.iloc[train_idx])
        parts.append(scaler.transform(num))
        names += NUMERIC_COLS

    if CAT_COLS:
        cat = df.reindex(columns=CAT_COLS).astype(object)
        for col in CAT_COLS:
            if col in CAT_NORMALIZERS:
                cat[col] = cat[col].map(CAT_NORMALIZERS[col])
        cat = cat.fillna("unknown").astype(str)
        oh = OneHotEncoder(handle_unknown="ignore")
        oh.fit(cat.iloc[train_idx])
        cat_z = oh.transform(cat).toarray()
        parts.append(cat_z)
        for col, cats in zip(CAT_COLS, oh.categories_):
            names += [f"{col}:{c}" for c in cats]

    X = np.hstack(parts) if len(parts) > 1 else parts[0]
    return X, names


def build_dataset(records: list[dict]):
    """
    返回按有效记录对齐的 (df, y, ids, splits, dropped)，划分后再编码。
    dropped: 被剔除样本及其原因（标签缺失 / 业务状态等）。
    """
    rows, y, ids, splits, dropped = [], [], [], [], []
    for raw_rec in records:
        rec = flatten_record(raw_rec)
        label, reason = resolve_label(rec)
        pid = next((str(value).strip() for value in
                    (rec.get("patient_id"), rec.get("case_code"), rec.get("id"))
                    if not _missing_value(value)), None)
        if label is None:
            dropped.append({"patient_id": pid, "reason": reason})
            continue
        row = {}
        for k in FEATURE_COLS:
            value = rec.get(k)
            row[k] = None if _missing_value(value) else value
        rows.append(row)
        y.append(label)
        if pid is None:
            raise ValueError("Missing patient_id, case_code or id for labeled record")
        ids.append(pid)
        split = rec.get("split")
        splits.append("" if _missing_value(split) else str(split).strip().lower())

    return pd.DataFrame(rows), np.asarray(y, dtype=int), ids, splits, dropped
