"""Adapter for public mammography cohorts (CBIS-DDSM, CMMD).

The adapter only reads local index files under ``DATASETS_PUBLIC_DIR`` (defaults to
the datasets-public directory beside the repository). It never downloads pixels into the Git repo, and
when no index is present it reports a synthetic fallback instead of fabricating
cohort statistics.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

DEFAULT_PUBLIC_DIR = Path(__file__).resolve().parents[4] / "datasets-public"


def public_dir() -> Path:
    return Path(os.getenv("DATASETS_PUBLIC_DIR") or DEFAULT_PUBLIC_DIR)


def _read_index(index_path: Path) -> tuple[int | None, str]:
    try:
        payload = json.loads(index_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, "缺失"
    except OSError:
        return None, "无法读取"
    except (UnicodeError, json.JSONDecodeError):
        return None, "损坏"
    if not isinstance(payload, (list, dict)):
        return None, "格式错误"
    return len(payload), "可用" if payload else "空索引"


def cohort_status() -> dict:
    base = public_dir()
    cbis_entries, cbis_state = _read_index(base / "cbis-ddsm" / "series_index.json")
    cmmd_entries, cmmd_state = _read_index(base / "cmmd" / "series_index.json")
    cbis_available = bool(cbis_entries)
    cmmd_available = bool(cmmd_entries)
    note = f"CBIS-DDSM 索引{cbis_state}，CMMD 索引{cmmd_state}。"
    if cbis_available or cmmd_available:
        source = "public"
        note += "条目数仅作接入状态核对，标签划分与指标须在训练脚本中单独统计。"
    else:
        source = "synthetic_fallback"
        note += "当前使用演示基线，不宣称真实临床性能。"
    return {
        "source": source,
        "cbis_available": cbis_available,
        "cmmd_available": cmmd_available,
        "cbis_entries": cbis_entries,
        "cmmd_entries": cmmd_entries,
        "note": note,
    }
