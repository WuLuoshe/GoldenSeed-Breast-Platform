"""三域合并索引：自有 + SMART-OM + 斯里兰卡（斯里兰卡 fold0 留出）。

目的：解决"模型只在自己见过的域上有效"的问题。
上一轮实验显示：
    只用 SMART 预训练 → SMART 上 0.98，斯里兰卡上 0.52
    只用斯里兰卡预训练 → 斯里兰卡上 0.65，SMART 上 0.56
所以本次把三个域一起预训练。

产出：datasets/merged_all/index.json
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MERGED2 = ROOT / "datasets" / "merged2" / "index.json"      # 自有 + SMART 训练患者
SL_IDX = ROOT / "datasets" / "srilanka" / "index.json"
OUT = ROOT / "datasets" / "merged_all" / "index.json"

NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
HOLDOUT_FOLD = 0


def main() -> int:
    m2 = json.loads(MERGED2.read_text(encoding="utf-8"))
    sl = json.loads(SL_IDX.read_text(encoding="utf-8"))

    items = list(m2["items"])
    roots = dict(m2["roots"])
    roots["srilanka"] = str(ROOT / "datasets" / "srilanka")
    splits = {k: list(v) for k, v in m2["splits"].items()}

    n_before = len(items)
    sl_tr = []
    for it in sl["items"]:
        if it["image"] == "N-260-01" or it["fold"] == HOLDOUT_FOLD:
            continue
        items.append({"root": "srilanka", "path": it["path"], "label": it["class"],
                      "patient": it["patient"], "fold": it["fold"]})
        sl_tr.append(it)

    splits["train"].extend(range(n_before, len(items)))

    print(f"自有 + SMART：{n_before} 张")
    print(f"斯里兰卡（fold1-4）：{len(sl_tr)} 张")
    print(f"训练集合计：{len(splits['train'])} 张")
    tr = Counter(items[i]["label"] for i in splits["train"])
    for c in [1, 2, 3, 4, 5]:
        print(f"  {NAMES[c]:<7} {tr[c]:>5}")

    by_root = Counter(it["root"] for it in items if it["root"])
    print(f"\n按来源：{dict(by_root)}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"roots": roots, "classes": NAMES,
                               "items": items, "splits": splits},
                              ensure_ascii=False), encoding="utf-8")
    print(f"\n已写入 {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
