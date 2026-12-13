"""Adapter for public mammography cohorts (CBIS-DDSM, CMMD).

The adapter only reads local index files under ``DATASETS_PUBLIC_DIR`` (defaults to
the total-control machine path). It never downloads pixels into the Git repo, and
when no index is present it reports a synthetic fallback instead of fabricating
cohort statistics.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

DEFAULT_PUBLIC_DIR = r"D:\Project\Chat GPT\AI+Cancer\datasets-public"


def public_dir() -> Path:
    return Path(os.getenv("DATASETS_PUBLIC_DIR", DEFAULT_PUBLIC_DIR))


def _entry_count(index_path: Path) -> int | None:
    if not index_path.exists():
        return None
    try:
        payload = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return None
    if isinstance(payload, list):
        return len(payload)
    if isinstance(payload, dict):
        return len(payload)
    return None


def cohort_status() -> dict:
    base = public_dir()
    cbis_entries = _entry_count(base / "cbis-ddsm" / "series_index.json")
    cmmd_entries = _entry_count(base / "cmmd" / "series_index.json")
    cbis_available = cbis_entries is not None
    cmmd_available = cmmd_entries is not None
    if cbis_available or cmmd_available:
        source = "public"
        note = "已检测到公开集索引；条目数仅作接入状态核对，标签划分与指标须在训练脚本中单独统计。"
    else:
        source = "synthetic_fallback"
        note = "未检测到本地 CBIS-DDSM/CMMD 索引；当前为演示基线兜底流程，不宣称真实临床性能。"
    return {
        "source": source,
        "cbis_available": cbis_available,
        "cmmd_available": cmmd_available,
        "cbis_entries": cbis_entries,
        "cmmd_entries": cmmd_entries,
        "note": note,
    }
