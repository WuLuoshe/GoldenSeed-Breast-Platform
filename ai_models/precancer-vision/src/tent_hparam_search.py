"""Tent 超参数批量搜索：测试不同步数和学习率组合。

测试配置：
  1. steps=3, lr=1e-4  （基线，已测）
  2. steps=5, lr=1e-4
  3. steps=3, lr=5e-4
  4. steps=5, lr=5e-4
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


def infer_tent(model, paths, mean, std, device, tta: bool, tent_steps: int, tent_lr: float):
    """带Tent自适应的推理。"""
    # 重新配置优化器（用不同的lr）
    ln_params, optimizer = configure_tent(model)
    for pg in optimizer.param_groups:
        pg['lr'] = tent_lr

    initial_backup = backup_ln_params(model)

    sizes = [(384, False), (448, False), (512, False), (384, True)] if tta else [(384, False)]

    def tf(s):
        return T.Compose([T.Resize(int(s * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                          T.CenterCrop(s), T.ToTensor(), T.Normalize(mean, std)])

    P5, PR = [], []
    for i, p in enumerate(paths):
        restore_ln_params(model, initial_backup)
        img = Image.open(p).convert("RGB")

        x_base = tf(384)(img).unsqueeze(0).to(device)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            entropy_minimization_step(model, x_base, optimizer, steps=tent_steps)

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

    return np.vstack(P5), np.concatenate(PR)


def eval_config(ck, model, paths, y, device, tta, steps, lr):
    """评估单个配置。"""
    t0 = time.time()
    p5, pr = infer_tent(model, paths, ck["mean"], ck["std"], device, tta, steps, lr)
    elapsed = time.time() - t0

    pred = p5.argmax(1) + 1
    f1 = f1_score(y, pred, average="macro")
    rec = recall_score(y, pred, average=None, labels=[1, 2, 3, 4, 5], zero_division=0)
    risk_score = p5[:, [1, 3, 4]].sum(1)
    ybin = np.isin(y, list(HIGH_RISK)).astype(int)
    auc = roc_auc_score(ybin, risk_score) if len(np.unique(ybin)) > 1 else float("nan")

    return {
        "steps": steps,
        "lr": lr,
        "f1": float(f1),
        "auroc": float(auc),
        "recall": {NAMES[c]: float(rec[i]) for i, c in enumerate([1, 2, 3, 4, 5])},
        "time_s": round(elapsed, 1),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="runs/planB/seed8_20261106-1944/best.pt")
    ap.add_argument("--fold", type=int, default=0)
    ap.add_argument("--out", default="results/tent_hparam_search.json")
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

    # 加载模型
    ck = torch.load(args.ckpt, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)

    # 要测试的配置
    configs = [
        (3, 1e-4),
        (5, 1e-4),
        (3, 5e-4),
        (5, 5e-4),
    ]

    results = []
    for steps, lr in configs:
        print(f"\n===== 测试 steps={steps}, lr={lr} =====")
        # 每个配置重新加载模型（因为Tent会修改LayerNorm）
        bb_new = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
        model = DualHead(bb_new, bb_new.num_features)
        model.load_state_dict(ck["state_dict"])
        model.to(device).eval()

        res = eval_config(ck, model, paths, y, device, True, steps, lr)
        print(f"  F1={res['f1']:.4f}  AUROC={res['auroc']:.4f}  耗时={res['time_s']}s")
        print(f"  逐类: " + "  ".join(f"{k}={v:.3f}" for k, v in res["recall"].items()))
        results.append(res)

    # 找最优
    best = max(results, key=lambda x: x["f1"])
    print(f"\n===== 最优配置 =====")
    print(f"  steps={best['steps']}, lr={best['lr']}")
    print(f"  F1={best['f1']:.4f}  AUROC={best['auroc']:.4f}")

    out = {"configs": results, "best": best}
    (ROOT / args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存 {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
