"""构建「自有数据 + 斯里兰卡」的合并索引，用于跨人群预训练。

划分策略（严格防泄漏）：
    自有数据：沿用原有 train / val / test
    斯里兰卡：按患者级 5 折；**fold 0 留出作测试**，fold 1-4 进训练

产出：datasets/merged_srilanka/index.json
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OPMD_IDX = ROOT / "datasets" / "opmd" / "index.json"
OPMD_IMG = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
SL_IDX = ROOT / "datasets" / "srilanka" / "index.json"
SL_ROOT = ROOT / "datasets" / "srilanka"
OUT = ROOT / "datasets" / "merged_srilanka" / "index.json"

NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
HOLDOUT_FOLD = 0


def main() -> int:
    ours = json.loads(OPMD_IDX.read_text(encoding="utf-8"))
    sl = json.loads(SL_IDX.read_text(encoding="utf-8"))

    items = []
    for it in ours["items"]:
        items.append({"root": "opmd", "path": it["path"], "label": it["label"], "patient": None})
    splits = {k: list(v) for k, v in ours["splits"].items()}

    start = len(items)
    sl_tr, sl_te = [], []
    for it in sl["items"]:
        if it["image"] == "N-260-01":       # 唯一截断图
            continue
        entry = {"root": "srilanka", "path": it["path"], "label": it["class"],
                 "patient": it["patient"], "fold": it["fold"]}
        items.append(entry)
        (sl_te if it["fold"] == HOLDOUT_FOLD else sl_tr).append(entry)

    idx_tr = [i for i, it in enumerate(items) if it["root"] == "srilanka"
              and it.get("fold") != HOLDOUT_FOLD]
    splits["train"].extend(idx_tr)

    # 统计
    print(f"自有数据 {sum(1 for it in items if it['root']=='opmd')} 张")
    print(f"斯里兰卡：训练 {len(sl_tr)} 张 / 留出 {len(sl_te)} 张（fold {HOLDOUT_FOLD}）")
    tr_cnt = Counter(items[i]["label"] for i in splits["train"])
    print(f"\n训练集合计 {len(splits['train'])} 张")
    for c in [1, 2, 3, 4, 5]:
        print(f"  {NAMES[c]:<7} {tr_cnt[c]:>5}")
    te_cnt = Counter(e["label"] for e in sl_te)
    print(f"\n斯里兰卡留出 {len(sl_te)} 张：" +
          "  ".join(f"{NAMES[c]}={te_cnt[c]}" for c in [1, 2, 3, 4, 5]))
    print(f"留出患者数: {len({e['patient'] for e in sl_te})}")

    # 泄漏校验
    tr_p = {e["patient"] for e in sl_tr}
    te_p = {e["patient"] for e in sl_te}
    assert not (tr_p & te_p), "斯里兰卡患者跨训练/测试！"
    print("患者级隔离校验通过 ✅")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "roots": {"opmd": str(OPMD_IMG), "srilanka": str(SL_ROOT)},
        "classes": NAMES, "items": items, "splits": splits,
    }, ensure_ascii=False), encoding="utf-8")
    print(f"\n已写入 {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
