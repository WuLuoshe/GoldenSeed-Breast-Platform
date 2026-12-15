"""数据自检：确认 index.json 和图像都就位。

用法：
    python src/quickcheck.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG_ROOT = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"

NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}


def main() -> int:
    if not IDX.exists():
        print(f"[X] 找不到 {IDX}")
        return 1
    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]

    print(f"index.json  : {IDX}")
    print(f"图像总数    : {len(items)}")
    print(f"划分        : " + ", ".join(f"{k}={len(v)}" for k, v in splits.items()))

    missing = [it["path"] for it in items if not (IMG_ROOT / it["path"]).exists()]
    if missing:
        print(f"[X] 有 {len(missing)} 张图找不到，例如：{missing[:3]}")
        return 1

    print("\n各类别分布：")
    for cid, name in NAMES.items():
        n_all = sum(1 for it in items if it["label"] == cid)
        row = [f"{name:<7} 共{n_all:>4}"]
        for s in ("train", "val", "test"):
            n = sum(1 for i in splits[s] if items[i]["label"] == cid)
            row.append(f"{s}={n:>3}")
        print("  " + "  ".join(row))

    print("\n[OK] 数据完整，可以开始训练")
    return 0


if __name__ == "__main__":
    sys.exit(main())
