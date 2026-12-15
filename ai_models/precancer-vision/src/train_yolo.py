"""训练 YOLOv11n 病灶检测器（可行性验证）。

判据：留出患者上的框 IoU / mAP@0.5。若 IoU < 0.4，说明定位这条路不可行。

用法：python src/train_yolo.py --epochs 40
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="yolo11n.pt")
    ap.add_argument("--data", default=str(ROOT / "datasets" / "yolo_det" / "data.yaml"))
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--patience", type=int, default=10)
    ap.add_argument("--name", default="lesion")
    args = ap.parse_args()

    model = YOLO(args.model)
    res = model.train(
        data=args.data, epochs=args.epochs, imgsz=args.imgsz, batch=args.batch,
        patience=args.patience, workers=4,
        project=str(ROOT / "runs" / "yolo"), name=args.name, exist_ok=True,
        device=0, amp=True, seed=7,
        # 小目标多：加强拷贝粘贴与缩放
        copy_paste=0.3, scale=0.6, mosaic=1.0, close_mosaic=10,
        plots=True, verbose=True,
    )

    save_dir = Path(getattr(res, "save_dir", ROOT / "runs" / "yolo" / args.name))
    metrics = {}
    try:
        m = model.val(data=args.data, imgsz=args.imgsz, split="val", plots=True)
        metrics = {
            "mAP50": float(m.box.map50), "mAP50_95": float(m.box.map),
            "precision": float(m.box.mp), "recall": float(m.box.mr),
        }
    except Exception as e:
        print("val 失败:", e)

    print("\n=== 检测指标（val 集）===")
    for k, v in metrics.items():
        print(f"  {k}: {v:.4f}")
    (save_dir / "summary.json").write_text(
        json.dumps({"metrics": metrics, "epochs": args.epochs}, indent=2), encoding="utf-8")
    print(f"\n权重与结果: {save_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
