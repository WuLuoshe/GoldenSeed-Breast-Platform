"""评估试点标注：检测器在**我们自己的域**上框得准不准。

用法：
    # 标完后，用当前检测器评估（得到基线）
    python src/eval_pilot.py --labels datasets/pilot100/final_labels

    # 用重训后的检测器评估（看提升）
    python src/eval_pilot.py --labels datasets/pilot100/final_labels \
        --weights runs/yolo/pilot/weights/best.pt
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent.parent
PILOT = ROOT / "datasets" / "pilot100"


def load_yolo_txt(p: Path, W: int, H: int) -> list[list[float]]:
    """YOLO txt → [[x0,y0,x1,y1], ...]（像素坐标）"""
    out = []
    if not p.exists():
        return out
    for line in p.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) < 5:
            continue
        _, cx, cy, w, h = [float(x) for x in parts[:5]]
        out.append([(cx - w / 2) * W, (cy - h / 2) * H,
                    (cx + w / 2) * W, (cy + h / 2) * H])
    return out


def iou(a, b) -> float:
    ix0, iy0 = max(a[0], b[0]), max(a[1], b[1])
    ix1, iy1 = min(a[2], b[2]), min(a[3], b[3])
    iw, ih = max(0.0, ix1 - ix0), max(0.0, iy1 - iy0)
    inter = iw * ih
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", default=str(PILOT / "final_labels"))
    ap.add_argument("--weights", default=str(ROOT / "runs/yolo/lesion/weights/best.pt"))
    ap.add_argument("--split", default="test", choices=["test", "train", "all"])
    ap.add_argument("--out", default="results/pilot_eval.json")
    args = ap.parse_args()

    man = list(csv.DictReader((PILOT / "manifest.csv").open(encoding="utf-8-sig")))
    rows = [r for r in man if args.split == "all" or r["split"] == args.split]
    print(f"评估 {len(rows)} 张（split={args.split}）  权重={Path(args.weights).parent.parent.name}")
    print(f"人工标注目录: {args.labels}")
    if not Path(args.labels).exists():
        print("!! 人工标注目录不存在，请先把导出的 txt 放到这里"); return 1

    model = YOLO(args.weights)
    per_img = []
    for r in rows:
        p = PILOT / "images" / r["file"]
        if not p.exists():
            continue
        W, H = Image.open(p).size
        gt = load_yolo_txt(Path(args.labels) / (p.stem + ".txt"), W, H)

        pred = []
        try:
            res = model.predict(str(p), imgsz=640, conf=0.1, verbose=False)[0]
            for b in res.boxes:
                pred.append([float(v) for v in b.xyxy[0].cpu().numpy()])
        except Exception:
            pass

        # 每个 GT 找最佳匹配预测
        best = [max([iou(g, q) for q in pred], default=0.0) for g in gt]
        per_img.append({
            "file": r["file"], "class": r["class"],
            "n_gt": len(gt), "n_pred": len(pred),
            "mean_best_iou": float(np.mean(best)) if best else None,
            "hit50": int(sum(1 for v in best if v >= 0.5)),
        })

    has_gt = [x for x in per_img if x["n_gt"] > 0]
    print(f"\n有病灶标注的图：{len(has_gt)} / {len(per_img)}")
    if has_gt:
        m = np.array([x["mean_best_iou"] for x in has_gt])
        gt_tot = sum(x["n_gt"] for x in has_gt)
        hit_tot = sum(x["hit50"] for x in has_gt)
        print(f"每个病灶的最佳匹配 IoU：均值 {m.mean():.3f}  中位 {np.median(m):.3f}")
        print(f"IoU>=0.5 的病灶：{hit_tot}/{gt_tot} = {hit_tot/gt_tot*100:.1f}%（召回口径）")
        print(f"平均每张预测框数 {np.mean([x['n_pred'] for x in per_img]):.2f}，"
              f"人工标注 {np.mean([x['n_gt'] for x in per_img]):.2f}")

    # 正常图上的误框
    norm = [x for x in per_img if x["class"] == "Normal"]
    if norm:
        fp = np.mean([x["n_pred"] for x in norm])
        print(f"\n正常图（{len(norm)} 张）平均预测框数 {fp:.2f}（越接近 0 越好）")

    out = ROOT / args.out
    out.write_text(json.dumps({"weights": args.weights, "split": args.split,
                               "per_image": per_img}, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"\n已保存 {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
