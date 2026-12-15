"""OPMD 口内图像数据集：索引构建、近重复去重、分层划分。

数据来源: HRruiH/Dataset-of-oral-mucosal-diseases (apache-2.0)
类别: 1=Normal, 2=OLK(口腔白斑), 3=OLP(口腔扁平苔藓), 4=OSF(口腔黏膜下纤维化), 5=OCA(口腔癌)

关键设计:
- 文献来源图像常为同图不同裁剪/压缩，直接随机划分会跨集泄漏 -> 用 pHash 聚类后按簇划分
- 划分单位是"聚类簇"而非单图，保证同一视觉来源的图只出现在一个 split
"""
from __future__ import annotations

import hashlib
import json
import random
from collections import defaultdict
from dataclasses import dataclass, asdict
from pathlib import Path

import numpy as np
from PIL import Image

CLASS_NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
CLASS_ZH = {
    1: "正常",
    2: "口腔白斑",
    3: "口腔扁平苔藓",
    4: "口腔黏膜下纤维化",
    5: "口腔癌",
}
# 临床二分类视角: 需要转诊的高风险组 vs 低风险组
HIGH_RISK = {2, 4, 5}  # OLK / OSF / OCA

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}


NAME_TO_ID = {v.lower(): k for k, v in CLASS_NAMES.items()}


def _label_from_path(p: Path, root: Path) -> int | None:
    """标签推断: 优先父目录名(数字 1-5 或类别缩写)，其次文件名前缀 'N - M'。"""
    parts = p.relative_to(root).parts[:-1]
    for part in reversed(parts):
        key = part.strip()
        if key.isdigit() and int(key) in CLASS_NAMES:
            return int(key)
        if key.lower() in NAME_TO_ID:
            return NAME_TO_ID[key.lower()]
    stem = p.stem
    head = stem.replace("_", "-").split("-")[0].strip()
    if head.isdigit() and int(head) in CLASS_NAMES:
        return int(head)
    return None


def build_index(root: str | Path) -> list[dict]:
    root = Path(root)
    items = []
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in IMG_EXT:
            continue
        label = _label_from_path(p, root)
        if label is None:
            continue
        items.append({"path": str(p.relative_to(root)).replace("\\", "/"), "label": label})
    if not items:
        raise RuntimeError(f"在 {root} 下没有解析出任何带标签的图像")
    return items


# ---------- 近重复检测 ----------

def phash64(path: Path, size: int = 8) -> int:
    """极简 pHash: 灰度 32x32 -> DCT 低频 8x8 -> 与中位数比较。

    不依赖 scipy/opencv 的 DCT，手写分离式 DCT-II，保证环境干净也能跑。
    """
    img = Image.open(path).convert("L").resize((32, 32), Image.BILINEAR)
    a = np.asarray(img, dtype=np.float64)

    n = 32
    # 分离式 DCT-II 的基矩阵
    k = np.arange(n)
    basis = np.cos(np.pi * (2 * k[None, :] + 1) * k[:, None] / (2 * n)) * np.sqrt(2.0 / n)
    basis[0, :] /= np.sqrt(2.0)
    dct = basis @ a @ basis.T
    low = dct[:8, :8].flatten()
    med = np.median(low[1:])  # 忽略直流分量
    bits = (low > med).astype(np.uint8)
    return int("".join(map(str, bits)), 2)


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def cluster_duplicates(items: list[dict], root: Path, threshold: int = 6) -> list[int]:
    """基于 pHash 汉明距离的并查集聚类，返回每个 item 的簇 id。"""
    hashes = []
    for it in items:
        try:
            hashes.append(phash64(root / it["path"]))
        except Exception:
            hashes.append(-1)  # 读图失败: 自成孤岛
    parent = list(range(len(items)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x: int, y: int) -> None:
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[ry] = rx

    for i in range(len(items)):
        if hashes[i] < 0:
            continue
        for j in range(i + 1, len(items)):
            if hashes[j] < 0:
                continue
            if hamming(hashes[i], hashes[j]) <= threshold:
                union(i, j)

    return [find(i) for i in range(len(items))]


def make_splits(
    items: list[dict],
    clusters: list[int],
    val_frac: float = 0.15,
    test_frac: float = 0.15,
    seed: int = 42,
) -> dict[str, list[int]]:
    """按簇分层划分。每类内把簇打散，按簇规模累计分配，保证三集类别分布接近。"""
    rng = random.Random(seed)
    by_label: dict[int, dict[int, list[int]]] = defaultdict(lambda: defaultdict(list))
    for idx, (it, cid) in enumerate(zip(items, clusters)):
        by_label[it["label"]][cid].append(idx)

    splits = {"train": [], "val": [], "test": []}
    for label, cl in by_label.items():
        cl_ids = list(cl.keys())
        rng.shuffle(cl_ids)
        total = sum(len(cl[c]) for c in cl_ids)
        n_val, n_test = val_frac * total, test_frac * total
        acc = {"train": 0, "val": 0, "test": 0}
        for cid in cl_ids:
            size = len(cl[cid])
            # 优先补齐缺口最大的集合，同规模时先 val 后 test
            targets = [("val", n_val - acc["val"]), ("test", n_test - acc["test"])]
            targets.sort(key=lambda t: -t[1])
            name = targets[0][0]
            if targets[0][1] <= 0:
                name = "train"
            splits[name].extend(cl[cid])
            acc[name] += size
    for k in splits:
        splits[k].sort()
    return splits


@dataclass
class DatasetReport:
    total: int
    per_class: dict[str, int]
    n_clusters: int
    duplicate_clusters: int
    largest_cluster: int
    splits: dict[str, int]
    split_per_class: dict[str, dict[str, int]]


def prepare(root: str | Path, out_json: str | Path, seed: int = 42) -> DatasetReport:
    root = Path(root)
    items = build_index(root)
    clusters = cluster_duplicates(items, root)

    # 重新映射为紧凑簇 id
    remap: dict[int, int] = {}
    compact = []
    for c in clusters:
        if c not in remap:
            remap[c] = len(remap)
        compact.append(remap[c])

    splits = make_splits(items, compact, seed=seed)

    per_class = {CLASS_NAMES[k]: sum(1 for i in items if i["label"] == k) for k in CLASS_NAMES}
    sizes = defaultdict(int)
    for c in compact:
        sizes[c] += 1
    split_per_class = {
        s: {CLASS_NAMES[k]: sum(1 for i in idxs if items[i]["label"] == k) for k in CLASS_NAMES}
        for s, idxs in splits.items()
    }

    payload = {
        "root": str(root),
        "classes": CLASS_NAMES,
        "items": items,
        "cluster": compact,
        "splits": splits,
        "seed": seed,
    }
    Path(out_json).parent.mkdir(parents=True, exist_ok=True)
    Path(out_json).write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    report = DatasetReport(
        total=len(items),
        per_class=per_class,
        n_clusters=len(remap),
        duplicate_clusters=sum(1 for s in sizes.values() if s > 1),
        largest_cluster=max(sizes.values()),
        splits={k: len(v) for k, v in splits.items()},
        split_per_class=split_per_class,
    )
    return report


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=r"datasets\opmd\raw")
    ap.add_argument("--out", default=r"datasets\opmd\index.json")
    args = ap.parse_args()

    rep = prepare(args.root, args.out)
    print(f"图像总数: {rep.total}")
    print(f"去重后独立簇: {rep.n_clusters}  (含重复的簇 {rep.duplicate_clusters}, 最大簇 {rep.largest_cluster} 张)")
    print("类别分布:", rep.per_class)
    print("划分:", rep.splits)
    for s, d in rep.split_per_class.items():
        print(f"  {s}: {d}")
