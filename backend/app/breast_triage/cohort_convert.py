"""Convert public mammography cohort tables (CBIS-DDSM, exported CMMD) into the
triage training JSONL consumed by ``scripts.breast_triage_baseline``.

Scope and safety rules
----------------------
- This adapter only reads **local** CSV/TSV index tables you obtained through an
  authorised channel; it never downloads pixels or commits raw data to Git.
- Unrecognised descriptors are omitted (encoded as missing), never imputed to a
  favourable value. Rows without a resolvable benign/malignant label are skipped
  and counted in the audit statistics.
- The output record matches the retrain loader schema::

    {"patient_id": "P0001", "lesion_id": "123",
     "age": 52, "sex": "unknown", "risk_factors": {},
     "lesion": {"shape": "irregular", "margin": "spiculated",
                "calcification": "pleomorphic", "birads": "5"},
     "receptors": {"her2_status": "3+", "ki67_percent": 30.0},
     "label": "malignant", "ref": "P0001|L|CC"}

- **One row per lesion, not per image.** CBIS-DDSM lists the same lesion once per
  view (CC and MLO); both rows are collapsed into a single training example keyed
  by ``(patient_id, side, abnormality_id)``. Keeping both would duplicate the lesion and
  let it straddle a train/holdout boundary later.

CBIS-DDSM ships ``Mass Case.csv`` / ``Calc Case.csv``; pathology values are
``BENIGN`` / ``BENIGN_WITHOUT_CALLBACK`` / ``MALIGNANT``. CMMD clinical data is
normally an xlsx; export it to CSV first (column aliases below are tolerant to
header wording).
"""
from __future__ import annotations

import csv
import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable

# Lowercased alias groups for tolerant header matching.
_ALIASES: dict[str, tuple[str, ...]] = {
    "patient_id": ("patient_id", "patient id", "patientid", "病人编号", "患者编号"),
    "case_id": ("case_id", "case id", "id", "编号"),
    "image_id": ("image_id", "image id"),
    "abnormality_id": ("abnormality_id", "abnormality id", "lesion_id", "lesion id", "病灶编号"),
    "side": ("left_or_right_breast", "left or right breast", "side", "breast side", "laterality"),
    "view": ("mammography_image_view", "view", "image view", "image_view"),
    "age": ("age", "age at screening", "patient age", "age_at_screening"),
    "shape": ("mass_shape", "shape"),
    "margin": ("mass_margin", "margin"),
    "calcification": ("calc_type", "calcification", "calcification type", "calc type"),
    "birads": ("assessment", "birads", "birads category", "birads class", "bi-rads"),
    "pathology": ("pathology", "pathology classification", "diagnosis", "diagnosis label", "class", "label"),
    "her2": ("her2 status", "her2", "her2_status"),
    "ki67": ("ki67", "ki67 percent", "ki-67", "ki67_percent"),
}

_BENIGN_PATHOLOGY = {
    "BENIGN",
    "BENIGN_WITHOUT_CALLBACK",
    "BENIGN WITHOUT CALLBACK",
    "BENIGN_WO_CALLBACK",
    "BENIGN_WITHOUT CALLBACK",
}
_MALIGNANT_PATHOLOGY = {"MALIGNANT", "MALIGNANT", "CANCER", "MALIGNANT_TUMOR"}

_SHAPE_MAP = {"IRREGULAR": "irregular", "OVAL": "oval", "ROUND": "round"}
_MARGIN_MAP = {
    "CIRCUMSCRIBED": "circumscribed",
    "MICROLOBULATED": "microlobulated",
    "OBSCURED": "indistinct",
    "ILL_DEFINED": "indistinct",
    "ILLDEFINED": "indistinct",
    "ILL-DEFINED": "indistinct",
    "SPICULATED": "spiculated",
}
_CALC_PLEOMORPHIC = {"PLEOMORPHIC"}
_CALC_FINE_LINEAR = {"FINE_LINEAR_BRANCHING", "FINE LINEAR BRANCHING", "LINEAR_BRANCHING", "FINE LINEAR"}
_CALC_BENIGN = {
    "COARSE", "EGGSHELL", "MILK_OF_CALCIUM", "POPCORN", "DYSTROPHIC",
    "TRANSLUCENT", "COARSE_POPCORN",
}
_VALID_BIRADS = {"0", "1", "2", "3", "4A", "4B", "4C", "5"}
_HER2_MAP = {
    "3+": "3+",
    "POSITIVE": "positive",
    "+": "positive",
    "NEGATIVE": "negative",
    "0": "0",
    "1+": "1+",
    "2+": "2+",
}


def _resolve(row: dict[str, str], key: str) -> str:
    lowered = {(k or "").strip().lower(): (v or "") for k, v in row.items()}
    for alias in _ALIASES[key]:
        if alias.lower() in lowered:
            return lowered[alias.lower()].strip()
    return ""


def _upper(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().upper())


def normalize_pathology(value: str) -> str | None:
    label = _upper(value)
    if label in _BENIGN_PATHOLOGY:
        return "benign"
    if label in _MALIGNANT_PATHOLOGY:
        return "malignant"
    return None


def normalize_shape(value: str) -> str | None:
    return _SHAPE_MAP.get(_upper(value))


def normalize_margin(value: str) -> str | None:
    return _MARGIN_MAP.get(_upper(value))


def normalize_calcification(value: str) -> str | None:
    label = _upper(value)
    if label in _CALC_PLEOMORPHIC:
        return "pleomorphic"
    if label in _CALC_FINE_LINEAR:
        return "fine_linear_branching"
    if label in _CALC_BENIGN:
        return "typical_benign"
    return None


def normalize_birads(value: str) -> str | None:
    label = _upper(value).replace(" ", "")
    # Bare CBIS assessment "4" has no 4A/4B/4C subcategory; do not invent one.
    if label in _VALID_BIRADS:
        return label
    return None


def normalize_her2(value: str) -> str | None:
    return _HER2_MAP.get(_upper(value))


def parse_ki67(value: str) -> float | None:
    if not value:
        return None
    match = re.fullmatch(r"(\d+(?:\.\d+)?|\.\d+)\s*[%％]?", value.strip())
    if not match:
        return None
    number = Decimal(match.group(1))
    return float(number) if 0 <= number <= 100 else None


def _age(value: str) -> int | None:
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:years?|yrs?|岁)?", value.strip(), re.I)
    if not match:
        return None
    number = Decimal(match.group(1))
    return int(number) if 0 <= number <= 120 else None


def row_to_record(row: dict[str, str]) -> tuple[dict[str, Any] | None, str]:
    """Map one native row to a cohort record; return ``(record, skip_reason)``.

    ``record`` is ``None`` when the row cannot be used (missing/unknown label).
    """
    label = normalize_pathology(_resolve(row, "pathology"))
    if label is None:
        return None, "missing_label"

    lesion: dict[str, Any] = {}
    if shape := normalize_shape(_resolve(row, "shape")):
        lesion["shape"] = shape
    if margin := normalize_margin(_resolve(row, "margin")):
        lesion["margin"] = margin
    if calc := normalize_calcification(_resolve(row, "calcification")):
        lesion["calcification"] = calc
    if birads := normalize_birads(_resolve(row, "birads")):
        lesion["birads"] = birads

    receptors: dict[str, Any] = {}
    if her2 := normalize_her2(_resolve(row, "her2")):
        receptors["her2_status"] = her2
    ki67 = parse_ki67(_resolve(row, "ki67"))
    if ki67 is not None:
        receptors["ki67_percent"] = ki67

    patient_id = _resolve(row, "patient_id") or _resolve(row, "case_id")
    image_id = _resolve(row, "image_id")
    abnormality_id = _resolve(row, "abnormality_id")

    side = _upper(_resolve(row, "side"))
    side = {"LEFT": "L", "RIGHT": "R"}.get(side, side)
    ref_parts = [patient_id or image_id, _resolve(row, "side"), _resolve(row, "view")]
    ref = "|".join(part for part in ref_parts if part)

    record: dict[str, Any] = {
        "patient_id": patient_id or None,
        "image_id": image_id or None,
        "lesion_id": abnormality_id or None,
        "side": side,
        "age": _age(_resolve(row, "age")),
        "sex": "unknown",
        "risk_factors": {},
        "lesion": lesion,
        "receptors": receptors,
        "label": label,
    }
    if ref:
        record["ref"] = ref
    return record, "ok"


def _dedup_key(record: dict[str, Any], index: int) -> tuple[Any, ...]:
    """Identity of a *lesion*, not of a single image row.

    CBIS-DDSM lists the same lesion once per view (CC and MLO), so keying on the
    row's ``ref`` would keep both. Keying on ``(patient_id, side, abnormality_id)``
    collapses the views into one training example. When those identifiers are
    unavailable the descriptors are used instead, and rows with no identifier at
    all are left unique — never merged with someone else's row.
    """
    patient_id = record.get("patient_id")
    lesion_id = record.get("lesion_id")
    if patient_id and lesion_id:
        return ("lesion", patient_id, record["side"], lesion_id)
    if not patient_id:
        return ("row", index)
    lesion = record["lesion"]
    receptors = record["receptors"]
    return (
        "descriptor",
        record["side"],
        patient_id,
        record["label"],
        lesion.get("shape"),
        lesion.get("margin"),
        lesion.get("calcification"),
        lesion.get("birads"),
        receptors.get("her2_status"),
        receptors.get("ki67_percent"),
    )


def convert_rows(rows: Iterable[dict[str, str]]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Convert native rows, de-duplicating identical lesion descriptors."""
    records: list[dict[str, Any]] = []
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    stats = {"total": 0, "kept": 0, "benign": 0, "malignant": 0, "skipped_missing_label": 0, "duplicate": 0,
             "label_conflict_groups": 0, "label_conflict_records": 0}
    for index, row in enumerate(rows):
        stats["total"] += 1
        record, reason = row_to_record(row)
        if record is None:
            stats["skipped_missing_label"] += 1
            continue
        key = _dedup_key(record, index)
        groups.setdefault(key, []).append(record)
    for group in groups.values():
        record = group[0]
        if any(item["label"] != record["label"] for item in group):
            stats["label_conflict_groups"] += 1
            stats["label_conflict_records"] += len(group)
            continue
        stats["duplicate"] += len(group) - 1
        records.append(record)
        stats["kept"] += 1
        stats[record["label"]] += 1
    return records, stats


def read_table(path: Path) -> list[dict[str, str]]:
    """Read a CSV or TSV table (delimiter auto-detected from the header)."""
    text = path.read_text(encoding="utf-8-sig")
    if not text.strip():
        return []
    sample = text.splitlines()[0]
    delimiter = "\t" if "\t" in sample else ","
    reader = csv.DictReader(text.splitlines(), delimiter=delimiter)
    return [{(k or ""): (v or "") for k, v in row.items()} for row in reader]


def write_jsonl(records: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
