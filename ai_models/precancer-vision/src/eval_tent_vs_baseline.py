"""对比评估：基线模型 vs Tent自适应模型，在斯里兰卡跨人群数据集上的效果。

用法：
    python src/eval_tent_vs_baseline.py --ckpt models/current/best.pt --fold 0

输出：
    - 基线 macro-F1 / AUROC / 逐类召回
    - Tent macro-F1 / AUROC / 逐类召回
    - 差值对比（Tent - 基线）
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
from sklearn.metrics import confusion_matrix, f1_score, recall_score, roc_auc_score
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
def infer_baseline(model, paths, mean, std, device, tta: bool, bs=8):
    """基线推理（不带Tent）。"""
    sizes = [(384, False), (448, False), (512, False), (384, True)] if tta else [(384, False)]

    def tf(s):
        return T.Compose([T.Resize(int(s * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                          T.CenterCrop(s), T.ToTensor(), T.Normalize(mean, std)])

    P5, PR = [], []
    for st in range(0, len(paths), bs):
        chunk = paths[st:st + bs]
        acc5, accr = 0.0, 0.0
        for s, fl in sizes:
            ims = [Image.open(p).convert("RGB") for p in chunk]
            if fl:
                ims = [ImageOps.mirror(im) for im in ims]
            xs = torch.stack([tf(s)(im) for im in ims]).to(device)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, l2 = model(xs)
            acc5 = acc5 + torch.softmax(l5.float(), 1).cpu().numpy()
            accr = accr + torch.softmax(l2.float(), 1)[:, 1].cpu().numpy()
        P5.append(acc5 / len(sizes))
        PR.append(accr / len(sizes))
        if st % 64 == 0:
            print(f"   [baseline] {st}/{len(paths)}", flush=True)
    return np.vstack(P5), np.concatenate(PR)


def infer_tent(model, paths, mean, std, device, tta: bool, tent_steps: int = 3, bs=1):
    """带Tent自适应的推理：每张图先做几步熵最小化，再正式预测。

    bs=1 因为Tent是单图自适应，batch级Tent效果不好。
    """
    # 配置 Tent
    ln_params, optimizer = configure_tent(model)
    initial_backup = backup_ln_params(model)

    sizes = [(384, False), (448, False), (512, False), (384, True)] if tta else [(384, False)]

    def tf(s):
        return T.Compose([T.Resize(int(s * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                          T.CenterCrop(s), T.ToTensor(), T.Normalize(mean, std)])

    P5, PR = [], []
    t0 = time.time()
    for i, p in enumerate(paths):
        # 每张图开始前，恢复初始 LayerNorm 参数
        restore_ln_params(model, initial_backup)

        img = Image.open(p).convert("RGB")

        # 第一步：用基准尺度做 Tent 自适应
        x_base = tf(384)(img).unsqueeze(0).to(device)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            entropy_minimization_step(model, x_base, optimizer, steps=tent_steps)

        # 第二步：用自适应后的模型做 TTA 推理
        acc5, accr = 0.0, 0.0
        for s, fl in sizes:
            src = ImageOps.mirror(img) if fl else img
            xs = tf(s)(src).unsqueeze(0).to(device)
            with torch.no_grad():
                with torch.autocast("cuda", dtype=torch.bfloat16):
                    l5, l2 = model(xs)
            acc5 = acc5 + torch.softmax(l5.float(), 1).cpu().numpy()
            accr = accr + torch.softmax(l2.float(), 1)[:, 1].cpu().numpy()
        P5.append(acc5 / len(sizes))
        PR.append(accr / len(sizes))

        if (i + 1) % 32 == 0:
            elapsed = time.time() - t0
            eta = elapsed / (i + 1) * (len(paths) - i - 1)
            print(f"   [tent] {i+1}/{len(paths)}  ({elapsed:.0f}s, ETA {eta:.0f}s)", flush=True)

    return np.vstack(P5), np.concatenate(PR)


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
    ap.add_argument("--ckpt", default="models/current/best.pt")
    ap.add_argument("--fold", type=int, default=0)
    ap.add_argument("--tta", type=int, default=1)
    ap.add_argument("--tent-steps", type=int, default=3)
    ap.add_argument("--out", default="results/tent_vs_baseline.json")
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    d = json.loads(IDX.read_text(encoding="utf-8"))
    BAD = {"N-260-01"}
    items = [it for it in d["items"] if it["image"] not in BAD]
    if args.fold is not None:
        items = [it for it in items if it["fold"] == args.fold]
        n_pat = len({it["patient"] for it in items})
        print(f"仅评估 fold {args.fold}：{len(items)} 张 / {n_pat} 位患者（留出）")

    paths = [SRC / it["path"] for it in items]
    y = np.array([it["class"] for it in items])

    # 加载模型
    ck = torch.load(args.ckpt, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    model = DualHead(bb, bb.num_features)
    model.load_state_dict(ck["state_dict"])
    model.to(device).eval()
    print(f"模型：{Path(args.ckpt).parent.name}  TTA={'on' if args.tta else 'off'}  样本 {len(paths)}")

    # ========== 基线评估 ==========
    print("\n===== 基线评估（不带 Tent） =====")
    p5_base, pr_base = infer_baseline(model, paths, ck["mean"], ck["std"], device, bool(args.tta))
    res_base = report("基线（斯里兰卡）", y, p5_base, pr_base)

    # ========== Tent 评估 ==========
    print(f"\n===== Tent 评估（{args.tent_steps} 步熵最小化） =====")
    # 重新加载模型（因为 Tent 会修改 LayerNorm 参数）
    model2 = DualHead(bb.__class__.__new__(bb.__class__), bb.num_features) if False else None
    # 简单做法：重新从 checkpoint 加载
    bb2 = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    model2 = DualHead(bb2, bb2.num_features)
    model2.load_state_dict(ck["state_dict"])
    model2.to(device).eval()

    p5_tent, pr_tent = infer_tent(model2, paths, ck["mean"], ck["std"], device, bool(args.tta),
                                   tent_steps=args.tent_steps)
    res_tent = report(f"Tent（{args.tent_steps}步）（斯里兰卡）", y, p5_tent, pr_tent)

    # ========== 对比 ==========
    print("\n===== 差值对比（Tent - 基线） =====")
    delta_f1 = res_tent["f1"] - res_base["f1"]
    delta_auc = res_tent["auroc"] - res_base["auroc"]
    print(f"  macro-F1: {res_base['f1']:.4f} → {res_tent['f1']:.4f}  ({delta_f1:+.4f})")
    print(f"  AUROC:    {res_base['auroc']:.4f} → {res_tent['auroc']:.4f}  ({delta_auc:+.4f})")
    print("  逐类召回差值:")
    for cls in NAMES.values():
        d = res_tent["recall"][cls] - res_base["recall"][cls]
        print(f"    {cls}: {res_base['recall'][cls]:.3f} → {res_tent['recall'][cls]:.3f}  ({d:+.3f})")

    out = {
        "config": {"ckpt": args.ckpt, "fold": args.fold, "tta": bool(args.tta), "tent_steps": args.tent_steps},
        "baseline": res_base,
        "tent": res_tent,
        "delta": {
            "f1": float(delta_f1),
            "auroc": float(delta_auc),
            "recall": {cls: res_tent["recall"][cls] - res_base["recall"][cls] for cls in NAMES.values()},
        },
    }
    (ROOT / args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存 {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
