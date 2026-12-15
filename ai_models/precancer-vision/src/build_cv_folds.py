"""构建 5 折交叉验证划分（簇级、类别分层）+ 纯 SMART 预训练索引。

两个要点：
1. **簇级划分**：pHash 簇内的近重复图必须同侧，否则指标虚高。
2. **预训练只用 SMART**：避免把自有数据提前喂进预训练，造成 CV 泄漏。

产出：
    datasets/cv5/folds.json            —— 每张图的折号 + 每折内部的 val 划分
    datasets/merged_smart_only/index.json —— 仅含 SMART 训练患者的预训练索引

用法：
    python src/build_cv_folds.py --k 5 --seed 42
"""
from __future__ import annotations

import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OPMD_IDX = ROOT / "datasets" / "opmd" / "index.json"
OPMD_IMG = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
MERGED2 = ROOT / "datasets" / "merged2" / "index.json"
OUT_FOLDS = ROOT / "datasets" / "cv5" / "folds.json"
OUT_SMART = ROOT / "datasets" / "merged_smart_only" / "index.json"

NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--val-frac", type=float, default=0.10)
    args = ap.parse_args()
    rng = random.Random(args.seed)

    idx = json.loads(OPMD_IDX.read_text(encoding="utf-8"))
    items, clusters = idx["items"], idx["cluster"]
    labels = [it["label"] for it in items]

    # 簇 -> 该簇包含的类别（取众数用于分层）
    cl2idx = defaultdict(list)
    for i, c in enumerate(clusters):
        cl2idx[c].append(i)
    cl2lab = {c: Counter(labels[i] for i in ids).most_common(1)[0][0] for c, ids in cl2idx.items()}

    # 按类别分层分配簇到各折
    fold_of_cluster = {}
    by_cls = defaultdict(list)
    for c, lab in cl2lab.items():
        by_cls[lab].append(c)
    for lab, cl in by_cls.items():
        cl = sorted(cl)
        rng.shuffle(cl)
        for j, c in enumerate(cl):
            fold_of_cluster[c] = j % args.k

    fold_of_item = [fold_of_cluster[c] for c in clusters]

    # 每折内部：从训练部分再切 10% 簇作为早停验证
    folds = []
    for k in range(args.k):
        test_idx = [i for i, f in enumerate(fold_of_item) if f == k]
        pool = [i for i, f in enumerate(fold_of_item) if f != k]
        pool_cl = sorted({clusters[i] for i in pool})
        rng.shuffle(pool_cl)
        n_val = max(1, int(round(len(pool_cl) * args.val_frac)))
        val_cl = set(pool_cl[:n_val])
        val_idx = [i for i in pool if clusters[i] in val_cl]
        tr_idx = [i for i in pool if clusters[i] not in val_cl]
        folds.append({"fold": k, "train": sorted(tr_idx), "val": sorted(val_idx),
                      "test": sorted(test_idx)})

    print(f"{'折':<4}{'train':>8}{'val':>7}{'test':>7}   " + "  ".join(f"{NAMES[c]:>7}" for c in [1, 2, 3, 4, 5]))
    for f in folds:
        cnt = Counter(labels[i] for i in f["test"])
        print(f"{f['fold']:<4}{len(f['train']):>8}{len(f['val']):>7}{len(f['test']):>7}   "
              + "  ".join(f"{cnt[c]:>7}" for c in [1, 2, 3, 4, 5]))

    # 校验：同一簇不跨折
    for k in range(args.k):
        trc = {clusters[i] for i in folds[k]["train"]} | {clusters[i] for i in folds[k]["val"]}
        tec = {clusters[i] for i in folds[k]["test"]}
        assert not (trc & tec), f"第 {k} 折存在簇泄漏"
    print("\n簇级隔离校验通过 ✅")

    OUT_FOLDS.parent.mkdir(parents=True, exist_ok=True)
    OUT_FOLDS.write_text(json.dumps({
        "root": str(OPMD_IMG), "classes": NAMES,
        "items": items, "folds": folds, "k": args.k, "seed": args.seed,
    }, ensure_ascii=False), encoding="utf-8")

    # 纯 SMART 预训练索引
    m2 = json.loads(MERGED2.read_text(encoding="utf-8"))
    smart_items = [it for it in m2["items"] if it["root"] == "smart"]
    rng.shuffle(smart_items)
    n_val = max(1, int(len(smart_items) * 0.08))
    OUT_SMART.parent.mkdir(parents=True, exist_ok=True)
    OUT_SMART.write_text(json.dumps({
        "roots": m2["roots"], "classes": NAMES,
        "items": smart_items,
        "splits": {"train": list(range(n_val, len(smart_items))),
                   "val": list(range(n_val)), "test": []},
    }, ensure_ascii=False), encoding="utf-8")
    print(f"纯 SMART 预训练索引：{len(smart_items)} 张（val {n_val}）")
    print(f"已写入 {OUT_FOLDS.relative_to(ROOT)} 和 {OUT_SMART.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
