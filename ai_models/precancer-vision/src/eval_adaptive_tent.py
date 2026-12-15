"""不确定样本自适应策略：只在模型犹豫的图上做Tent，确定的图直接出结果。

思路：
  1. 先跑一次基线推理，得到每张图的预测概率
  2. 最大概率 > threshold（如0.8）→ 模型很确定，直接用基线结果
  3. 最大概率 < threshold → 模型不确定，做Tent自适应后再预测

好处：
  - 节省时间（大部分确定的样本不需要自适应）
  - 避免过拟合（确定的样本不需要调整）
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
from sklearn.metrics import f1_score, recall_score, roc_auc_score
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import DualHead      # noqa: E402
from tent_adapt import configure_tent, entropy_minimization_step, backup_ln_params, restore_ln_params  # noqa: E402

IDX = ROOT / "datasets" / "srilanka" / "index.json"
SRC = ROOT / "datasets" / "srilanka"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
HIGH_RISK = {2, 4, 5}


def predict_single(model, img, tf, sizes, device):
    """单张图的TTA推理，返回五分类概率和风险概率。"""
    acc5, accr = 0.0, 0.0
    for s, fl in sizes:
        src = ImageOps.mirror(img) if fl else img
        xs = tf(s)(src).unsqueeze(0).to(device)
        with torch.no_grad():
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, l2 = model(xs)
        acc5 = acc5 + torch.softmax(l5.float(), 1).cpu().numpy()
        accr = accr + torch.softmax(l2.float(), 1)[:, 1].cpu().numpy()
    return acc5 / len(sizes), accr / len(sizes)


def infer_adaptive(model, paths, mean, std, device, tta: bool,
                   tent_steps: int = 3, tent_lr: float = 5e-4,
                   conf_threshold: float = 0.8):
    """不确定样本自适应：只在低置信度样本上做Tent。"""
    sizes = [(384, False), (448, False), (512, False), (384, True)] if tta else [(384, False)]

    def tf(s):
        return T.Compose([T.Resize(int(s * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                          T.CenterCrop(s), T.ToTensor(), T.Normalize(mean, std)])

    # 配置 Tent
    ln_params, optimizer = configure_tent(model)
    for pg in optimizer.param_groups:
        pg['lr'] = tent_lr
    initial_backup = backup_ln_params(model)

    P5, PR = [], []
    n_adapted = 0
    n_skipped = 0
    t0 = time.time()

    for i, p in enumerate(paths):
        img = Image.open(p).convert("RGB")

        # 第一步：先跑一次基线推理，看置信度
        p5_base, pr_base = predict_single(model, img, tf, sizes, device)
        max_prob = p5_base.max()

        if max_prob >= conf_threshold:
            # 模型很确定，直接用基线结果
            P5.append(p5_base)
            PR.append(pr_base)
            n_skipped += 1
        else:
            # 模型不确定，做Tent自适应
            restore_ln_params(model, initial_backup)
            x_base = tf(384)(img).unsqueeze(0).to(device)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                entropy_minimization_step(model, x_base, optimizer, steps=tent_steps)

            # 自适应后重新预测
            p5_tent, pr_tent = predict_single(model, img, tf, sizes, device)
            P5.append(p5_tent)
            PR.append(pr_tent)
            n_adapted += 1

        if (i + 1) % 64 == 0:
            elapsed = time.time() - t0
            print(f"   {i+1}/{len(paths)}  (自适应 {n_adapted}, 跳过 {n_skipped}, {elapsed:.0f}s)", flush=True)

    print(f"\n完成：自适应 {n_adapted} 张，跳过 {n_skipped} 张，总耗时 {time.time()-t0:.0f}s")
    return np.vstack(P5), np.concatenate(PR), n_adapted, n_skipped


def report(name, y, p5, pr):
    pred = p5.argmax(1) + 1
    f1 = f1_score(y, pred, average="macro")
    rec = recall_score(y, pred, average=None, labels=[1, 2, 3, 4, 5], zero_division=0)
    risk_score = p5[:, [1, 3, 4]].sum(1)
    ybin = np.isin(y, list(HIGH_RISK)).astype(int)
    auc = roc_auc_score(ybin, risk_score) if len(np.unique(ybin)) > 1 else float("nan")
    print(f"\n【{name}】 n={len(y)}")
    print(f"  macro-F1 = {f1:.4f}    高风险 AUROC = {auc:.4f}")
    print("  逐类召回: " + "  ".join(f"{NAMES[c]}={rec[i]:.3f}" for i, c in enumerate([1, 2, 3, 4, 5])))
    return {"n": int(len(y)), "f1": float(f1), "auroc": float(auc),
            "recall": {NAMES[c]: float(rec[i]) for i, c in enumerate([1, 2, 3, 4, 5])}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="runs/planB/seed8_20261106-1944/best.pt")
    ap.add_argument("--fold", type=int, default=0)
    ap.add_argument("--tent-steps", type=int, default=3)
    ap.add_argument("--tent-lr", type=float, default=5e-4)
    ap.add_argument("--conf-threshold", type=float, default=0.8)
    ap.add_argument("--out", default="results/adaptive_tent.json")
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    d = json.loads(IDX.read_text(encoding="utf-8"))
    BAD = {"N-260-01"}
    items = [it for it in d["items"] if it["image"] not in BAD]
    if args.fold is not None:
        items = [it for it in items if it["fold"] == args.fold]
    paths = [SRC / it["path"] for it in items]
    y = np.array([it["class"] for it in items])
    print(f"样本：{len(paths)} 张 / fold {args.fold}")
    print(f"自适应阈值：{args.conf_threshold}（最大概率低于此值才做Tent）")

    # 加载模型
    ck = torch.load(args.ckpt, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    model = DualHead(bb, bb.num_features)
    model.load_state_dict(ck["state_dict"])
    model.to(device).eval()

    # 自适应Tent
    print(f"\n===== 不确定样本自适应Tent =====")
    p5, pr, n_adapted, n_skipped = infer_adaptive(
        model, paths, ck["mean"], ck["std"], device, True,
        tent_steps=args.tent_steps, tent_lr=args.tent_lr,
        conf_threshold=args.conf_threshold
    )
    res = report(f"自适应Tent（阈值={args.conf_threshold}）", y, p5, pr)

    # 对比基线
    BASELINE_F1 = 0.6453
    BASELINE_AUC = 0.9461
    print(f"\n===== 对比基线 =====")
    print(f"  基线 F1={BASELINE_F1:.4f} → 自适应Tent F1={res['f1']:.4f}  ({res['f1']-BASELINE_F1:+.4f})")
    print(f"  基线 AUROC={BASELINE_AUC:.4f} → 自适应Tent AUROC={res['auroc']:.4f}  ({res['auroc']-BASELINE_AUC:+.4f})")
    print(f"  自适应比例：{n_adapted}/{len(paths)} = {100*n_adapted/len(paths):.1f}%")

    out = {
        "config": vars(args),
        "result": res,
        "n_adapted": n_adapted,
        "n_skipped": n_skipped,
        "adapt_ratio": n_adapted / len(paths),
        "delta_f1": res["f1"] - BASELINE_F1,
        "delta_auroc": res["auroc"] - BASELINE_AUC,
    }
    (ROOT / args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存 {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
