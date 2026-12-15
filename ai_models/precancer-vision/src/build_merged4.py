"""四域合并索引：自有 + SMART-OM + 斯里兰卡 + Oral-Cancer4。

第 4 域映射：
    OSCC   (0) → OCA  (5)
    Normal (1) → Normal (1)

产出：datasets/merged_all4/index.json
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "datasets" / "merged_all" / "index.json"
C4 = ROOT / "datasets" / "oral_cancer4" / "index.json"
OUT = ROOT / "datasets" / "merged_all4" / "index.json"

NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
MAP4 = {0: 5, 1: 1}          # OSCC→OCA, Normal→Normal
VAL_FRAC = 0.15


def bucket(name: str) -> int:
    h = hashlib.md5(name.encode()).hexdigest()
    return int(h[:8], 16) % 100


def main() -> int:
    base = json.loads(BASE.read_text(encoding="utf-8"))
    c4 = json.loads(C4.read_text(encoding="utf-8"))

    items = list(base["items"])
    roots = dict(base["roots"])
    roots["cancer4"] = str(ROOT / "datasets" / "oral_cancer4" / "raw")
    splits = {k: list(v) for k, v in base["splits"].items()}
    splits.setdefault("val", [])

    n0 = len(items)
    n_add = 0
    for it in c4["items"]:
        lab = MAP4.get(int(it["label"]))
        if lab is None:
            continue
        items.append({"root": "cancer4", "path": it["image"], "label": lab,
                      "patient": it["image"]})
        idx = len(items) - 1
        if bucket(it["image"]) < int(VAL_FRAC * 100):
            splits["val"].append(idx)
        else:
            splits["train"].append(idx)
        n_add += 1

    tr = Counter(items[i]["label"] for i in splits["train"])
    va = Counter(items[i]["label"] for i in splits["val"])
    print(f"原有三域 {n0} 张，新增第 4 域 {n_add} 张，合计 {len(items)}")
    print(f"训练集 {len(splits['train'])} / 验证集 {len(splits['val'])}")
    print("训练集类别分布：")
    for c in [1, 2, 3, 4, 5]:
        print(f"  {NAMES[c]:<7} {tr[c]:>5}")
    print("验证集类别分布：")
    for c in [1, 2, 3, 4, 5]:
        print(f"  {NAMES[c]:<7} {va[c]:>5}")
    print("\n按来源：", dict(Counter(it["root"] for it in items)))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"roots": roots, "classes": NAMES,
                               "items": items, "splits": splits},
                              ensure_ascii=False), encoding="utf-8")
    print(f"\n已写入 {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
