"""推理端增强评估：TTA（翻转 / 多尺度）与更高分辨率。

背景：原先因"端侧跑不动"排除了这些选项；现在架构改成云端推理，算力不再是约束。
注意：模型训练分辨率是 384，直接推到 512 属于"训练-测试尺度不一致"，
      不一定有效，必须实测。

评估三个场景：单次推理 / 翻转 TTA / 多尺度 TTA，并在内部测试集与手机影像上比较。

用法：
    python src/eval_multi_infer.py
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
import timm
from PIL import Image, ImageOps
from sklearn.metrics import f1_score, recall_score, roc_auc_score, roc_curve
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import DualHead      # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
HIGH_RISK = {2, 4, 5}


def tf_for(size, mean, std):
    return T.Compose([T.Resize(int(size * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                      T.CenterCrop(size), T.ToTensor(), T.Normalize(mean, std)])


@torch.no_grad()
def infer(model, items, tf, device, flip=False, bs=32):
    P5, PR = [], []
    for st in range(0, len(items), bs):
        chunk = items[st:st + bs]
        ims = [Image.open(p).convert("RGB") for p, _ in chunk]
        if flip:
            ims = [ImageOps.mirror(im) for im in ims]
        xs = torch.stack([tf(im) for im in ims]).to(device)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            l5, l2 = model(xs)
        P5.append(torch.softmax(l5.float(), 1).cpu().numpy())
        PR.append(torch.softmax(l2.float(), 1)[:, 1].cpu().numpy())
    return np.vstack(P5), np.concatenate(PR)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="models/current/best.pt")
    ap.add_argument("--out", default="results/multi_infer.json")
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    ck = torch.load(args.ckpt, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    model = DualHead(bb, bb.num_features)
    model.load_state_dict(ck["state_dict"])
    model.to(device).eval()
    mean, std = ck["mean"], ck["std"]

    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]
    te = [(IMG / items[i]["path"], items[i]["label"]) for i in splits["test"]]
    y_te = np.array([l for _, l in te])

    mf = json.loads((ROOT / "datasets/smart_split/test_manifest.json").read_text(encoding="utf-8"))
    ph = [(Path(mf["smart_root"]) / it["path"], it["label"]) for it in mf["items"]]
    y_ph = np.array([l for _, l in ph])

    modes = {
        "单次 384（基准）": [(384, False)],
        "翻转 TTA 384": [(384, False), (384, True)],
        "多尺度 TTA（384+448）": [(384, False), (448, False), (384, True)],
        "多尺度 TTA（384+448+512）": [(384, False), (448, False), (512, False), (384, True)],
        "直接推理 512": [(512, False)],
        "直接推理 448": [(448, False)],
    }

    rows = []
    print(f"{'模式':<26}{'内部 F1':>10}{'内部 AUROC':>12}{'手机准确率':>12}{'手机 AUROC':>12}{'耗时/张':>10}")
    for name, combos in modes.items():
        t0 = time.time()
        p5s, prs = [], []
        for size, flip in combos:
            tf = tf_for(size, mean, std)
            p5, pr = infer(model, te, tf, device, flip)
            p5s.append(p5); prs.append(pr)
        p5 = np.mean(p5s, axis=0); pr = np.mean(prs, axis=0)
        f1 = f1_score(y_te, p5.argmax(1) + 1, average="macro")
        auc_i = roc_auc_score(np.isin(y_te, list(HIGH_RISK)).astype(int), pr)

        # 手机
        p5p_s, prp_s = [], []
        for size, flip in combos:
            tf = tf_for(size, mean, std)
            p5p, prp = infer(model, ph, tf, device, flip)
            p5p_s.append(p5p); prp_s.append(prp)
        p5p = np.mean(p5p_s, axis=0); prp = np.mean(prp_s, axis=0)
        acc_p = float((p5p.argmax(1) + 1 == y_ph).mean())
        ab = (y_ph != 1).astype(int)
        auc_p = roc_auc_score(ab, 1.0 - p5p[:, 0])

        dt = (time.time() - t0) / (len(te) * len(combos)) * 1000
        rows.append({"mode": name, "f1": float(f1), "auroc_internal": float(auc_i),
                     "acc_phone": acc_p, "auroc_phone": float(auc_p), "ms_per_img": dt})
        print(f"{name:<26}{f1:>10.4f}{auc_i:>12.4f}{acc_p:>12.4f}{auc_p:>12.4f}{dt:>9.0f}ms")

    best = max(rows, key=lambda r: r["f1"])
    print(f"\n内部 F1 最高：{best['mode']}  ({best['f1']:.4f})")
    bp = max(rows, key=lambda r: r["auroc_phone"])
    print(f"手机 AUROC 最高：{bp['mode']}  ({bp['auroc_phone']:.4f})")

    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"ckpt": args.ckpt, "results": rows},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存 {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
