"""用真实权重跑端到端演示：每类取一张图，输出预测 + 热力图。

用法：
    .venv-01\\Scripts\\python.exe src\\demo_predict.py --ckpt runs/01/dinov3-b-final/partial/seed0_xxx/best.pt
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from predict import Predictor                      # noqa: E402
from gradcam import ViTGradCAM, overlay, side_by_side   # noqa: E402

CLASS_DIRS = ["Normal", "OLK", "OLP", "OSF", "OCA"]
CLASS_ZH = {"Normal": "正常", "OLK": "口腔白斑", "OLP": "口腔扁平苔藓",
            "OSF": "口腔黏膜下纤维化", "OCA": "口腔癌"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--out", default="results/heatmaps")
    ap.add_argument("--n", type=int, default=1, help="每类取几张")
    args = ap.parse_args()

    out_dir = ROOT / args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    p = Predictor(Path(args.ckpt))
    print(f"模型：{p.meta['arch']} @ {p.size}   val F1 = {p.meta.get('val_macro_f1')}\n")

    rows = []
    for cls in CLASS_DIRS:
        d = ROOT / "datasets" / "opmd" / "raw" / "mouth_data" / cls
        imgs = sorted([x for x in d.iterdir() if x.suffix.lower() in {".jpg", ".jpeg", ".png"}])[:args.n]
        for img_path in imgs:
            img = Image.open(img_path)
            r = p.predict(img, want_heatmap=False)
            # 单独生成热力图存盘
            import torch
            x = p.tf(img.convert("RGB")).unsqueeze(0).to(p.device).float()
            with torch.enable_grad():
                cam = ViTGradCAM(p.model)(x, class_idx=CLASS_DIRS.index(r["top_class"]))
            rgb = np.asarray(img.convert("RGB").resize((p.size, p.size)))
            vis = overlay(rgb, cam)
            Image.fromarray(vis).save(out_dir / f"{cls}_{img_path.stem}_heat.png")
            Image.fromarray(side_by_side(rgb, vis)).save(
                out_dir / f"{cls}_{img_path.stem}_compare.png")

            rows.append({
                "true_class": cls,
                "file": img_path.name,
                "pred": r["top_class"],
                "pred_zh": r["top_class_zh"],
                "conf": r["confidence"],
                "risk": r["risk"]["score"],
                "level": r["risk"]["level"],
                "ok": r["top_class"] == cls,
            })
            flag = "✓" if r["top_class"] == cls else "✗"
            print(f"[{flag}] 真实={cls:<7}({CLASS_ZH[cls]})  "
                  f"预测={r['top_class']:<7}({r['top_class_zh']})  "
                  f"置信={r['confidence']:.2f}  风险={r['risk']['score']:.2f}")

    (out_dir / "demo_results.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    acc = sum(r["ok"] for r in rows) / len(rows)
    print(f"\n演示样本 {len(rows)} 张，命中 {sum(r['ok'] for r in rows)} 张（{acc*100:.0f}%）")
    print(f"热力图已存到：{out_dir.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
