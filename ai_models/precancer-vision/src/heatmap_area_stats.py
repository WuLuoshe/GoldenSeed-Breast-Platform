"""量化热力图的误导性：正常图 / 病变图上各有多少面积被染色。

用途：用数字支撑「热力图不该对外展示」的判断。
      染色面积按当前显示参数（p99 + thresh 0.6 + gamma 2.2）计算。
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import Predictor                     # noqa: E402
from gradcam import ViTGradCAM                    # noqa: E402

NAMES = {1: "正常", 2: "口腔白斑", 3: "扁平苔藓", 4: "黏膜下纤维化", 5: "口腔癌"}


def mask_fraction(cam: np.ndarray) -> float:
    """按显示参数算被着色的面积比例。"""
    c = np.clip(cam, 0, 1)
    p = float(np.percentile(c, 99))
    if p > 1e-6:
        c = np.clip(c / p, 0, 1)
    c = c ** 2.2
    mask = np.clip((c - 0.6) / 0.4, 0, 1)
    return float((mask > 0.05).mean())


def main() -> int:
    p = Predictor(str(ROOT / "models/current/best.pt"), tta=False)
    cam_tool = ViTGradCAM(p.model)

    idx = json.loads((ROOT / "datasets/opmd/index.json").read_text(encoding="utf-8"))
    items = [idx["items"][i] for i in idx["splits"]["test"]]
    base = ROOT / "datasets/opmd/raw/mouth_data"

    by_pred = defaultdict(list)
    normal_rows = []

    for n, it in enumerate(items, 1):
        img = Image.open(base / it["path"]).convert("RGB")
        with torch.no_grad():
            x = p.tf_at(p.size, img).unsqueeze(0).to(p.device)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, _ = p.model(x)
            probs = torch.softmax(l5.float(), 1)[0].cpu().numpy()
        top = int(probs.argmax())
        with torch.enable_grad():
            cam = cam_tool(x.clone().float(), class_idx=top)
        frac = mask_fraction(cam)
        by_pred[top + 1].append(frac)
        if top == 0:
            normal_rows.append((it["path"].split("/")[-1], it["label"], frac))
        if n % 60 == 0:
            print(f"  {n}/{len(items)}", flush=True)

    cam_tool.remove()

    print("\n=== 按预测类别：染色面积占比（%） ===")
    for cls in sorted(by_pred):
        arr = np.array(by_pred[cls]) * 100
        print(f"  {NAMES[cls]:<7} n={len(arr):>3}  均值 {arr.mean():5.2f}%  "
              f"中位 {np.median(arr):5.2f}%  最大 {arr.max():5.2f}%")

    norm = np.array([r[2] for r in normal_rows]) * 100
    print(f"\n=== 被判为「正常」的 {len(norm)} 张图 ===")
    print(f"  仍有染色区域：{(norm > 0.5).mean()*100:.1f}% 的图片")
    print(f"  平均染色面积：{norm.mean():.2f}%")

    true_normal = [r for r in normal_rows if r[1] == 1]
    if true_normal:
        a = np.array([r[2] for r in true_normal]) * 100
        print(f"\n真值也是正常（{len(a)} 张）：平均染色 {a.mean():.2f}%，"
              f"{(a > 0.5).mean()*100:.1f}% 有染色")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
