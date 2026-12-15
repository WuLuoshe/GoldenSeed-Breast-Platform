"""把斯里兰卡评估拆成三个层级，看低分到底低在哪。

层级 1（产品真正做的事）：正常 vs 异常  → 二分类
层级 2（临床分诊粒度）：正常 / 癌前 / 癌 → 三分类
层级 3（我们的实验粒度）：五分类        → 已知标签体系不同，参考价值有限

用法：python src/eval_srilanka_levels.py --fold 0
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
from sklearn.metrics import f1_score, confusion_matrix
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import DualHead      # noqa: E402

IDX = ROOT / "datasets" / "srilanka" / "index.json"
SRC = ROOT / "datasets" / "srilanka"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}


@torch.no_grad()
def infer(model, paths, mean, std, device, bs=12):
    tf = T.Compose([T.Resize(int(384 * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                    T.CenterCrop(384), T.ToTensor(), T.Normalize(mean, std)])
    out = []
    for st in range(0, len(paths), bs):
        xs = torch.stack([tf(Image.open(p).convert("RGB")) for p in paths[st:st + bs]]).to(device)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            l5, _ = model(xs)
        out.append(torch.softmax(l5.float(), 1).cpu().numpy())
    return np.vstack(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="models/current/best.pt")
    ap.add_argument("--fold", type=int, default=0)
    args = ap.parse_args()
    device = "cuda" if torch.cuda.is_available() else "cpu"

    d = json.loads(IDX.read_text(encoding="utf-8"))
    items = [it for it in d["items"] if it["fold"] == args.fold and it["image"] != "N-260-01"]
    paths = [SRC / it["path"] for it in items]
    y = np.array([it["class"] for it in items])

    ck = torch.load(args.ckpt, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    m = DualHead(bb, bb.num_features)
    m.load_state_dict(ck["state_dict"])
    m.to(device).eval()
    p = infer(m, paths, ck["mean"], ck["std"], device)
    n = len(y)
    print(f"样本 {n} 张 / {len({it['patient'] for it in items})} 位患者\n")

    # ---------- 层级 1：正常 vs 异常 ----------
    ab = (y != 1).astype(int)
    score = 1.0 - p[:, 0]                      # 异常分
    for thr in (0.5, 0.3):
        pred = (score >= thr).astype(int)
        sens = pred[ab == 1].mean()
        spec = 1 - pred[ab == 0].mean()
        acc = (pred == ab).mean()
        f1b = f1_score(ab, pred, average="binary")
        print(f"[层级1 正常vs异常] 阈值 {thr}: 准确率 {acc:.3f}  F1 {f1b:.3f}  "
              f"灵敏度 {sens:.3f}  特异度 {spec:.3f}")

    order = np.argsort(-score)
    tp = ab[order].cumsum(); k = np.arange(1, n + 1)
    spec_curve = 1 - (k - tp) / max((ab == 0).sum(), 1)
    sens_curve = tp / max((ab == 1).sum(), 1)
    for target in (0.90, 0.95):
        ok = np.where(spec_curve >= target)[0]
        if len(ok):
            best = ok[np.argmax(sens_curve[ok])]
            print(f"   灵敏度@特异度{target:.0%} = {sens_curve[best]:.3f}")

    # ---------- 层级 2：正常 / 癌前 / 癌 ----------
    y3 = np.where(y == 1, 0, np.where(y == 5, 2, 1))
    p3 = np.stack([p[:, 0], p[:, [1, 2, 3]].sum(1), p[:, 4]], 1)
    pred3 = p3.argmax(1)
    f13 = f1_score(y3, pred3, average="macro")
    cm3 = confusion_matrix(y3, pred3, labels=[0, 1, 2])
    print(f"\n[层级2 正常/癌前/癌] macro-F1 = {f13:.3f}  准确率 = {(pred3 == y3).mean():.3f}")
    lbl3 = ["Normal", "癌前", "癌"]
    print("   混淆矩阵（行=真，列=预）")
    print("        " + "".join(f"{l:>8}" for l in lbl3))
    for i, l in enumerate(lbl3):
        print(f"{l:<8}" + "".join(f"{cm3[i][j]:>8}" for j in range(3)))
    for i, l in enumerate(lbl3):
        rec = cm3[i][i] / max(cm3[i].sum(), 1)
        print(f"   {l} 召回 {rec:.3f}")

    # ---------- 层级 3：五分类 ----------
    pred5 = p.argmax(1) + 1
    print(f"\n[层级3 五分类] macro-F1 = {f1_score(y, pred5, average='macro'):.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
