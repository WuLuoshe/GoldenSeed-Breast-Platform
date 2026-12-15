"""详细分析：Tent优化后的混淆矩阵和OCA假阳性情况。

重点看：
  1. OCA召回率1.0背后，假阳性增加了多少？
  2. 是不是很多Normal/OLP/OSF被误判成了OCA？
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch
import timm
from PIL import Image, ImageOps
from sklearn.metrics import confusion_matrix
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import DualHead      # noqa: E402
from tent_adapt import configure_tent, entropy_minimization_step, backup_ln_params, restore_ln_params  # noqa: E402

IDX = ROOT / "datasets" / "srilanka" / "index.json"
SRC = ROOT / "datasets" / "srilanka"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
HIGH_RISK = {2, 4, 5}


@torch.no_grad()
def infer_baseline(model, paths, mean, std, device):
    sizes = [(384, False), (448, False), (512, False), (384, True)]

    def tf(s):
        return T.Compose([T.Resize(int(s * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                          T.CenterCrop(s), T.ToTensor(), T.Normalize(mean, std)])

    P5 = []
    for i, p in enumerate(paths):
        img = Image.open(p).convert("RGB")
        acc5 = 0.0
        for s, fl in sizes:
            src = ImageOps.mirror(img) if fl else img
            xs = tf(s)(src).unsqueeze(0).to(device)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, _ = model(xs)
            acc5 = acc5 + torch.softmax(l5.float(), 1).cpu().numpy()
        P5.append(acc5 / len(sizes))
        if (i + 1) % 64 == 0:
            print(f"   [baseline] {i+1}/{len(paths)}", flush=True)
    return np.vstack(P5)


def infer_tent(model, paths, mean, std, device, steps=3, lr=5e-4):
    sizes = [(384, False), (448, False), (512, False), (384, True)]

    def tf(s):
        return T.Compose([T.Resize(int(s * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                          T.CenterCrop(s), T.ToTensor(), T.Normalize(mean, std)])

    ln_params, optimizer = configure_tent(model)
    for pg in optimizer.param_groups:
        pg['lr'] = lr
    initial_backup = backup_ln_params(model)

    P5 = []
    for i, p in enumerate(paths):
        restore_ln_params(model, initial_backup)
        img = Image.open(p).convert("RGB")

        x_base = tf(384)(img).unsqueeze(0).to(device)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            entropy_minimization_step(model, x_base, optimizer, steps=steps)

        acc5 = 0.0
        for s, fl in sizes:
            src = ImageOps.mirror(img) if fl else img
            xs = tf(s)(src).unsqueeze(0).to(device)
            with torch.no_grad():
                with torch.autocast("cuda", dtype=torch.bfloat16):
                    l5, _ = model(xs)
            acc5 = acc5 + torch.softmax(l5.float(), 1).cpu().numpy()
        P5.append(acc5 / len(sizes))
        if (i + 1) % 64 == 0:
            print(f"   [tent] {i+1}/{len(paths)}", flush=True)
    return np.vstack(P5)


def print_cm(name, y_true, p5):
    pred = p5.argmax(1) + 1
    cm = confusion_matrix(y_true, pred, labels=[1, 2, 3, 4, 5])
    print(f"\n===== {name} =====")
    print("混淆矩阵（行=真实，列=预测）")
    print("        " + "".join(f"{NAMES[c]:>8}" for c in [1, 2, 3, 4, 5]))
    for i, c in enumerate([1, 2, 3, 4, 5]):
        print(f"{NAMES[c]:<8}" + "".join(f"{cm[i][j]:>8}" for j in range(5)))

    # OCA相关分析
    oca_true = (y_true == 5).sum()
    oca_pred = (pred == 5).sum()
    oca_tp = cm[4, 4]
    oca_fp = cm[:, 4].sum() - cm[4, 4]
    oca_fn = cm[4, :].sum() - cm[4, 4]
    oca_recall = oca_tp / max(oca_true, 1)
    oca_precision = oca_tp / max(oca_pred, 1)

    print(f"\nOCA分析：")
    print(f"  真实OCA样本: {oca_true} 张")
    print(f"  预测为OCA: {oca_pred} 张")
    print(f"  真正例(TP): {oca_tp}")
    print(f"  假正例(FP): {oca_fp} （其他类别被误判成OCA）")
    print(f"  假负例(FN): {oca_fn} （OCA被漏判）")
    print(f"  召回率: {oca_recall:.3f}")
    print(f"  精确率: {oca_precision:.3f}")
    print(f"  漏诊率: {1-oca_recall:.3f}")

    return {
        "cm": cm.tolist(),
        "oca_tp": int(oca_tp), "oca_fp": int(oca_fp), "oca_fn": int(oca_fn),
        "oca_recall": float(oca_recall), "oca_precision": float(oca_precision),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="runs/planB/seed8_20261106-1944/best.pt")
    ap.add_argument("--fold", type=int, default=0)
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    d = json.loads(IDX.read_text(encoding="utf-8"))
    BAD = {"N-260-01"}
    items = [it for it in d["items"] if it["image"] not in BAD]
    if args.fold is not None:
        items = [it for it in items if it["fold"] == args.fold]
    paths = [SRC / it["path"] for it in items]
    y = np.array([it["class"] for it in items])
    print(f"样本：{len(paths)} 张")

    ck = torch.load(args.ckpt, map_location="cpu", weights_only=False)

    # 基线
    bb1 = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    model1 = DualHead(bb1, bb1.num_features)
    model1.load_state_dict(ck["state_dict"])
    model1.to(device).eval()
    print("\n===== 基线推理 =====")
    p5_base = infer_baseline(model1, paths, ck["mean"], ck["std"], device)
    res_base = print_cm("基线", y, p5_base)

    # Tent
    bb2 = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    model2 = DualHead(bb2, bb2.num_features)
    model2.load_state_dict(ck["state_dict"])
    model2.to(device).eval()
    print("\n===== Tent推理（3步, lr=5e-4） =====")
    p5_tent = infer_tent(model2, paths, ck["mean"], ck["std"], device)
    res_tent = print_cm("Tent（3步, lr=5e-4）", y, p5_tent)

    # 对比
    print("\n===== OCA变化对比 =====")
    print(f"  召回率:   {res_base['oca_recall']:.3f} → {res_tent['oca_recall']:.3f}  ({res_tent['oca_recall']-res_base['oca_recall']:+.3f})")
    print(f"  精确率:   {res_base['oca_precision']:.3f} → {res_tent['oca_precision']:.3f}  ({res_tent['oca_precision']-res_base['oca_precision']:+.3f})")
    print(f"  假阳性数: {res_base['oca_fp']} → {res_tent['oca_fp']}  ({res_tent['oca_fp']-res_base['oca_fp']:+d})")
    print(f"  漏诊数:   {res_base['oca_fn']} → {res_tent['oca_fn']}  ({res_tent['oca_fn']-res_base['oca_fn']:+d})")

    out = {"baseline": res_base, "tent": res_tent}
    Path("results/oca_analysis.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n已保存 results/oca_analysis.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
