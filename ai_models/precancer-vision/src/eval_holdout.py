"""在人工标注的留出集上评估检测器（通用版，读 labels_all/_split.json）。

用法：
    python src/eval_holdout.py --weights runs/yolo/all/weights/best.pt
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent.parent
LABELS = ROOT / "datasets" / "labels_all"
SPLIT = json.loads((LABELS / "_split.json").read_text(encoding="utf-8"))
IMG_DIRS = [ROOT / "datasets" / "pilot100" / "images", ROOT / "datasets" / "batch2" / "images"]


def find_img(fname: str):
    for d in IMG_DIRS:
        p = d / fname
        if p.exists():
            return p
    return None


def load_txt(p: Path, W: int, H: int):
    out = []
    if not p.exists():
        return out
    for line in p.read_text(encoding="utf-8").splitlines():
        s = line.split()
        if len(s) < 5:
            continue
        _, cx, cy, w, h = [float(x) for x in s[:5]]
        out.append([(cx - w / 2) * W, (cy - h / 2) * H, (cx + w / 2) * W, (cy + h / 2) * H])
    return out


def iou(a, b):
    ix0, iy0 = max(a[0], b[0]), max(a[1], b[1])
    ix1, iy1 = min(a[2], b[2]), min(a[3], b[3])
    iw, ih = max(0.0, ix1 - ix0), max(0.0, iy1 - iy0)
    inter = iw * ih
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default="runs/yolo/all/weights/best.pt")
    ap.add_argument("--split", default="test")
    args = ap.parse_args()

    rows = [(f, v) for f, v in SPLIT.items() if v["split"] == args.split]
    model = YOLO(str(ROOT / args.weights))
    print(f"评估 {len(rows)} 张（{args.split}）  权重 {args.weights}")

    best_iou, hits, n_gt = [], 0, 0
    normal_pred, normal_n = 0, 0
    per_cls = {}
    for fname, info in rows:
        p = find_img(fname)
        if p is None:
            continue
        W, H = Image.open(p).size
        gt = load_txt(LABELS / (Path(fname).stem + ".txt"), W, H)
        if info["class"] == "Normal":
            gt = []                      # 正常图按空真值算
        pred = []
        try:
            r = model.predict(str(p), imgsz=640, conf=0.1, verbose=False)[0]
            pred = [[float(v) for v in b.xyxy[0].cpu().numpy()] for b in r.boxes]
        except Exception:
            pass
        if info["class"] == "Normal":
            normal_n += 1
            normal_pred += len(pred)
            continue
        if not gt:
            continue
        bs = [max([iou(g, q) for q in pred], default=0.0) for g in gt]
        best_iou.extend(bs)
        hits += sum(1 for x in bs if x >= 0.5)
        n_gt += len(gt)
        d = per_cls.setdefault(info["class"], [0, 0])
        d[0] += sum(1 for x in bs if x >= 0.5)
        d[1] += len(gt)

    if best_iou:
        a = np.array(best_iou)
        print(f"\n病灶级：n={len(a)}")
        print(f"  最佳匹配 IoU 均值 {a.mean():.3f}  中位 {np.median(a):.3f}")
        print(f"  IoU>=0.5: {hits}/{n_gt} = {hits/n_gt*100:.1f}%")
    if normal_n:
        print(f"\n正常图 {normal_n} 张，平均预测框数 {normal_pred/normal_n:.2f}（越接近 0 越好）")
    print("\n按类别召回（IoU>=0.5）：")
    for k in sorted(per_cls):
        h, t = per_cls[k]
        print(f"  {k:<5} {h}/{t} = {h/t*100:5.1f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
