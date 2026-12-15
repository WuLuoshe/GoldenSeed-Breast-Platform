"""诊断 + 一个成本很低的修法：收紧中心裁剪，把画面边缘（眼睛/额头/背景）排除掉。

背景：用户反馈"有些热力图跑到眼睛上"。人脸关键点检测在本数据上失效（0%），
      因此改用两个可量化的指标：
        ① 峰值落在画面上 1/3 的比例（眼睛/额头通常在这里）
        ② 收紧裁剪后，分类精度是否保持

做法：letterbox 的中心裁剪比例从 0.752（标准 1.33 倍）收紧到 0.6 / 0.5，
      重新运行推理与 CAM，比较 F1 与峰值位置分布。

用法：python src/crop_scan.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import Predictor                    # noqa: E402
from gradcam import ViTGradCAM                   # noqa: E402
from sklearn.metrics import f1_score             # noqa: E402

SL = ROOT / "datasets" / "srilanka"
FRACTIONS = [0.752, 0.60, 0.50]


def tf_for(mean, std, size, frac):
    side = int(round(size / frac))
    return T.Compose([T.Resize(side, interpolation=T.InterpolationMode.BICUBIC),
                      T.CenterCrop(size), T.ToTensor(), T.Normalize(mean, std)])


def load_sets():
    o = json.loads((ROOT / "datasets/opmd/index.json").read_text(encoding="utf-8"))
    base = ROOT / "datasets/opmd/raw/mouth_data"
    ours = [(base / o["items"][i]["path"], o["items"][i]["label"]) for i in o["splits"]["test"]]
    idx = json.loads((SL / "index.json").read_text(encoding="utf-8"))
    sl = [(SL / it["path"], it["class"]) for it in idx["items"]
          if it["fold"] == 0 and it["image"] != "N-260-01"]
    return {"自有测试(204)": ours, "斯里兰卡fold0(426)": sl}


def main() -> int:
    p = Predictor(str(ROOT / "models/current/best.pt"), tta=False)
    mean = p._mean if hasattr(p, "_mean") else [0.485, 0.456, 0.406]
    std = p._std if hasattr(p, "_std") else [0.229, 0.224, 0.225]
    cam_tool = ViTGradCAM(p.model)
    sets = load_sets()

    results = {}
    for frac in FRACTIONS:
        tf = tf_for(mean, std, p.size, frac)
        results[frac] = {}
        for name, pairs in sets.items():
            ys, ps, tops = [], [], []
            sample = pairs if "自有" in name else pairs[:200]
            for path, label in sample:
                img = Image.open(path).convert("RGB")
                x = tf(img).unsqueeze(0).to(p.device)
                with torch.enable_grad():
                    with torch.autocast("cuda", dtype=torch.bfloat16):
                        l5, _ = p.model(x)
                    top = int(torch.softmax(l5.float(), 1)[0].argmax())
                pred = int(torch.softmax(l5.float(), 1)[0].argmax()) + 1
                with torch.enable_grad():
                    cam = cam_tool(x.clone().float(), class_idx=predict2idx(top))
                py, px = np.unravel_index(int(cam.argmax()), cam.shape)
                tops.append((py / cam.shape[0], px / cam.shape[1]))
                ys.append(label); ps.append(pred)
            f1 = f1_score(ys, ps, average="macro")
            tops = np.array(tops)
            upper = float((tops[:, 0] < 1 / 3).mean()) * 100
            results[frac][name] = {"f1": float(f1), "upper_third_pct": upper,
                                   "n": len(ys)}
            print(f"  frac={frac:<5} {name:<18} F1 {f1:.4f}  峰值在上1/3 {upper:5.1f}%")
        print()

    cam_tool.remove()
    out = ROOT / "results" / "crop_scan.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=== 汇总 ===")
    for frac, d in results.items():
        line = f"  {frac}: "
        for name, v in d.items():
            line += f"{name.split('(')[0]} F1={v['f1']:.4f}/上三之一={v['upper_third_pct']:.0f}%  "
        print(line)
    print(f"\n已保存 {out.relative_to(ROOT)}")
    return 0


def predict2idx(c):
    return c


if __name__ == "__main__":
    raise SystemExit(main())
