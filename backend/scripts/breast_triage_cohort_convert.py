"""Convert local public cohort tables into the triage training JSONL.

Usage from ``backend/``::

    .\\.venv\\Scripts\\python.exe -m scripts.breast_triage_cohort_convert ^
        --input ..\\datasets-public\\cbis-mass.csv ..\\datasets-public\\cbis-calc.csv ^
        --output ..\\datasets-public\\breast_triage_cohort.jsonl

Inputs are CSV/TSV exports of CBIS-DDSM ``Mass Case.csv`` / ``Calc Case.csv`` or
an exported CMMD clinical table. Column headers are matched by alias, so minor
wording differences are tolerated. The script never downloads pixels; only the
local index tables you prepared are read.

After generating the JSONL, retrain with ``scripts.breast_triage_baseline``.
Keep CMMD rows as an external test split: do not mix them into the CBIS training
holdout when reporting metrics.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.breast_triage.cohort_convert import convert_rows, read_table, write_jsonl


def main() -> None:
    parser = argparse.ArgumentParser(description="Public cohort table -> triage JSONL")
    parser.add_argument("--input", nargs="+", required=True, type=Path, help="Local CSV/TSV index table(s)")
    parser.add_argument("--output", required=True, type=Path, help="Output JSONL cohort path")
    args = parser.parse_args()

    records: list[dict] = []
    stats = {"total": 0, "kept": 0, "benign": 0, "malignant": 0,
             "skipped_missing_label": 0, "duplicate": 0}
    for table in args.input:
        if not table.exists():
            raise SystemExit(f"Input table not found: {table}")
        rows = read_table(table)
        part, part_stats = convert_rows(rows)
        records.extend(part)
        for key in stats:
            stats[key] += part_stats[key]

    write_jsonl(records, args.output)
    print(json.dumps({"output": str(args.output), **stats}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
