"""管线评估：YOLO 框 → SAM 精修 → 转回框，看是否比 YOLO 框本身更准。

在人工标注的留出集上评估（自有域）。
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image
from ultralytics import SAM, YOLO

ROOT = Path(__file__).resolve().parent.parent
LABELS = ROOT / "datasets" / "labels_all"
SPLIT = json.loads((LABELS / "_split.json").read_text(encoding="utf-8"))
IMG_DIRS = [ROOT / "datasets" / "pilot100" / "images", ROOT / "datasets" / "batch2" / "images"]
YOLO_W = ROOT / "runs" / "yolo" / "all" / "weights" / "best.pt"


def find_img(f):
    for d in IMG_DIRS:
        p = d / f
        if p.exists():
            return p
    return None


def load_txt(p, W, H):
    out = []
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            s = line.split()
            if len(s) >= 5:
                _, cx, cy, w, h = [float(x) for x in s[:5]]
                out.append([(cx - w / 2) * W, (cy - h / 2) * H,
                            (cx + w / 2) * W, (cy + h / 2) * H])
    return out


def iou(a, b):
    ix0, iy0 = max(a[0], b[0]), max(a[1], b[1])
    ix1, iy1 = min(a[2], b[2]), min(a[3], b[3])
    iw, ih = max(0.0, ix1 - ix0), max(0.0, iy1 - iy0)
    inter = iw * ih
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0


def main() -> int:
    rows = [(f, v) for f, v in SPLIT.items() if v["split"] == "test" and v["class"] != "Normal"]
    yolo = YOLO(str(YOLO_W))
    sam = SAM("sam2_t.pt")
    a_box, a_sam = [], []
    for n, (fname, info) in enumerate(rows, 1):
        p = find_img(fname)
        if p is None:
            continue
        W, H = Image.open(p).size
        gt = load_txt(LABELS / (Path(fname).stem + ".txt"), W, H)
        if not gt:
            continue
        try:
            r = yolo.predict(str(p), imgsz=640, conf=0.1, verbose=False)[0]
        except Exception:
            continue
        preds = [[float(v) for v in b.xyxy[0].cpu().numpy()] for b in r.boxes]
        for g in gt:
            # YOLO 框本身
            b0 = max([iou(g, q) for q in preds], default=0.0)
            a_box.append(b0)
            # 取最匹配的预测框 → SAM 精修
            k = int(np.argmax([iou(g, q) for q in preds])) if preds else -1
            if k < 0:
                a_sam.append(0.0); continue
            try:
                rr = sam.predict(str(p), bboxes=[preds[k]], verbose=False)[0]
                if rr.masks is None or len(rr.masks.data) == 0:
                    a_sam.append(0.0); continue
                mk = rr.masks.data[0].cpu().numpy()
                ys, xs = np.where(mk > 0.5)
                if len(xs) == 0:
                    a_sam.append(0.0); continue
                sb = [float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())]
                a_sam.append(iou(g, sb))
            except Exception:
                a_sam.append(0.0)
        if n % 20 == 0:
            print(f"  {n}/{len(rows)}", flush=True)

    b = np.array(a_box); s = np.array(a_sam)
    print(f"\n病灶数 {len(b)}")
    print(f"YOLO 框本身       : IoU {b.mean():.3f}   IoU>=0.5 {np.mean(b>=0.5)*100:.1f}%")
    print(f"YOLO 框 + SAM 精修: IoU {s.mean():.3f}   IoU>=0.5 {np.mean(s>=0.5)*100:.1f}%")
    print(f"提升: {(s.mean()-b.mean())*100:+.1f} IoU 点")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
