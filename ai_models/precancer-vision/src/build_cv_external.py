"""为无泄漏 5 折 CV 构建"纯外部"预训练索引。

关键：**不含任何自有图像**，否则自有数据会提前进入预训练，跨折泄漏。
外部数据：SMART-OM（训练患者）+ 斯里兰卡（fold1-4）。
验证集从外部池按患者切 8%。

产出：datasets/merged_ext/index.json
"""
from __future__ import annotations

import json
import random
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MERGED2 = ROOT / "datasets" / "merged2" / "index.json"
SL_IDX = ROOT / "datasets" / "srilanka" / "index.json"
OUT = ROOT / "datasets" / "merged_ext" / "index.json"

NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
VAL_FRAC = 0.08


def main() -> int:
    m2 = json.loads(MERGED2.read_text(encoding="utf-8"))
    sl = json.loads(SL_IDX.read_text(encoding="utf-8"))

    items = []
    for it in m2["items"]:
        if it["root"] == "smart":
            items.append({"root": "smart", "path": it["path"], "label": it["label"],
                          "patient": it["patient"]})
    roots = dict(m2["roots"])
    roots["srilanka"] = str(ROOT / "datasets" / "srilanka")

    for it in sl["items"]:
        if it["image"] == "N-260-01" or it["fold"] == 0:
            continue
        items.append({"root": "srilanka", "path": it["path"], "label": it["class"],
                      "patient": "SL:" + it["patient"]})

    # 按患者切验证集
    p2i = defaultdict(list)
    for i, it in enumerate(items):
        p2i[it["patient"]].append(i)
    pids = sorted(p2i)
    rng = random.Random(2026)
    rng.shuffle(pids)
    n_val = max(1, int(len(pids) * VAL_FRAC))
    val_p = set(pids[:n_val])

    tr = [i for i, it in enumerate(items) if it["patient"] not in val_p]
    va = [i for i, it in enumerate(items) if it["patient"] in val_p]

    print(f"外部池 {len(items)} 张 / {len(pids)} 患者组")
    print(f"  训练 {len(tr)} / 验证 {len(va)}（患者隔离）")
    c = Counter(items[i]["label"] for i in tr)
    print("  训练集类别：" + "  ".join(f"{NAMES[k]}={c[k]}" for k in [1, 2, 3, 4, 5]))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "roots": roots, "classes": NAMES, "items": items,
        "splits": {"train": tr, "val": va, "test": []},
        "note": "纯外部数据（SMART + 斯里兰卡），不含自有图像，供无泄漏 CV 预训练用",
    }, ensure_ascii=False), encoding="utf-8")
    print(f"\n已写入 {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
