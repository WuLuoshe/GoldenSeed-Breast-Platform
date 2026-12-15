"""准备 100 张试点标注集（自有数据域）。

产出：
    datasets/pilot100/images/           原图（保持原分辨率，避免坐标换算）
    datasets/pilot100/draft_labels/     YOLO 格式的 AI 预标注（草稿，供人工修正）
    datasets/pilot100/manifest.csv      图片清单：类别/簇/划分
    datasets/pilot100/README.md         标注规范（给两位标注人）

划分：按 pHash 簇，70 训练 / 30 测试（测试集用于测量我们自己域上的框 IoU）。

用法：python src/build_pilot_annot.py
"""
from __future__ import annotations

import json
import random
import shutil
from collections import defaultdict
from pathlib import Path

from PIL import Image
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent.parent
IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
OUT = ROOT / "datasets" / "pilot100"
YOLO_W = ROOT / "runs" / "yolo" / "lesion" / "weights" / "best.pt"

NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
# 每类抽样数（OSF 最弱，多抽）
PLAN = {1: 12, 2: 20, 3: 18, 4: 28, 5: 22}
TEST_FRAC = 0.30


def main() -> int:
    random.seed(2026)
    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, clusters = idx["items"], idx["cluster"]

    # 按类别 + 簇抽样（一簇只取一张，避免近重复）
    by_cls = defaultdict(list)
    for i, it in enumerate(items):
        by_cls[it["label"]].append(i)

    picked = []
    for cls, k in PLAN.items():
        cand = by_cls[cls][:]
        random.shuffle(cand)
        used_cluster, take = set(), []
        for i in cand:
            c = clusters[i]
            if c in used_cluster:
                continue
            used_cluster.add(c)
            take.append(i)
            if len(take) >= k:
                break
        picked.extend(take)
        print(f"  {NAMES[cls]}: 抽到 {len(take)} 张（要求 {k}）")

    # 按簇划分 train/test
    cl_of = {i: clusters[i] for i in picked}
    uniq = sorted(set(cl_of.values()))
    random.shuffle(uniq)
    n_test = max(1, int(round(len(picked) * TEST_FRAC)))
    test_cl, n = set(), 0
    for c in uniq:
        if n >= n_test:
            break
        test_cl.add(c)
        n += sum(1 for i in picked if cl_of[i] == c)
    split = {i: ("test" if cl_of[i] in test_cl else "train") for i in picked}

    (OUT / "images").mkdir(parents=True, exist_ok=True)
    (OUT / "draft_labels").mkdir(parents=True, exist_ok=True)

    model = YOLO(YOLO_W)
    rows, n_box = [], 0
    for k, i in enumerate(sorted(picked), 1):
        it = items[i]
        src = IMG / it["path"]
        name = f"{path_stem(it['path'])}.jpg"
        dst = OUT / "images" / name
        shutil.copy2(src, dst)
        W, H = Image.open(dst).size

        # AI 预标注（草稿）
        lines = []
        try:
            r = model.predict(str(dst), imgsz=640, conf=0.1, verbose=False)[0]
            for b in r.boxes:
                x0, y0, x1, y1 = [float(v) for v in b.xyxy[0].cpu().numpy()]
                cx, cy = (x0 + x1) / 2 / W, (y0 + y1) / 2 / H
                bw, bh = (x1 - x0) / W, (y1 - y0) / H
                if 0 < bw <= 1 and 0 < bh <= 1:
                    lines.append(f"0 {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}")
        except Exception:
            pass
        (OUT / "draft_labels" / f"{name[:-4]}.txt").write_text("\n".join(lines), encoding="utf-8")
        n_box += len(lines)

        rows.append({"file": name, "class": NAMES[it["label"]], "cluster": cl_of[i],
                     "split": split[i], "draft_boxes": len(lines),
                     "width": W, "height": H})
        if k % 25 == 0:
            print(f"  预标注 {k}/{len(picked)}", flush=True)

    import csv
    with open(OUT / "manifest.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)

    n_tr = sum(1 for r in rows if r["split"] == "train")
    print(f"\n共 {len(rows)} 张：训练 {n_tr} / 测试 {len(rows)-n_tr}")
    print(f"AI 预标注共 {n_box} 个框（平均 {n_box/len(rows):.2f} 个/张）")
    print(f"已写入 {OUT.relative_to(ROOT)}")
    return 0


def path_stem(p: str) -> str:
    s = Path(p).with_suffix("").as_posix().replace("/", "_")
    return s


if __name__ == "__main__":
    raise SystemExit(main())
