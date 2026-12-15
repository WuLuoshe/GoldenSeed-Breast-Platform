"""自有测试集上的 Tent 对比评估：验证 Tent 会不会伤害内部数据。

用法：
    python src/eval_test_tent.py --ckpt runs/planB/seed8_20261106-1944/best.pt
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
from PIL import Image
from sklearn.metrics import f1_score, recall_score, roc_auc_score
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import DualHead      # noqa: E402
from tent_adapt import configure_tent, entropy_minimization_step, backup_ln_params, restore_ln_params  # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG_ROOT = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
HIGH_RISK = {2, 4, 5}


def infer_baseline(model, items, paths_list, mean, std, device, size=384):
    """基线推理（batch方式）。"""
    tf = T.Compose([T.Resize((size, size)), T.ToTensor(), T.Normalize(mean, std)])
    P5, PR, Y = [], [], []
    batch = 16
    for i in range(0, len(items), batch):
        chunk = items[i:i+batch]
        ims = [Image.open(IMG_ROOT / it["path"]).convert("RGB") for it in chunk]
        xs = torch.stack([tf(im) for im in ims]).to(device)
        with torch.no_grad():
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, l2 = model(xs)
        P5.append(torch.softmax(l5.float(), 1).cpu().numpy())
        PR.append(torch.softmax(l2.float(), 1)[:, 1].cpu().numpy())
        Y.extend([it["label"] for it in chunk])
    return np.vstack(P5), np.concatenate(PR), np.array(Y)


def infer_tent(model, items, mean, std, device, size=384, tent_steps=3, tent_lr=1e-4):
    """带Tent自适应的推理（逐张）。"""
    ln_params, optimizer = configure_tent(model)
    for pg in optimizer.param_groups:
        pg['lr'] = tent_lr
    initial_backup = backup_ln_params(model)

    tf = T.Compose([T.Resize((size, size)), T.ToTensor(), T.Normalize(mean, std)])
    P5, PR, Y = [], [], []

    t0 = time.time()
    for i, it in enumerate(items):
        restore_ln_params(model, initial_backup)
        img = Image.open(IMG_ROOT / it["path"]).convert("RGB")

        # Tent自适应
        x = tf(img).unsqueeze(0).to(device)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            entropy_minimization_step(model, x, optimizer, steps=tent_steps)

        # 正式推理
        with torch.no_grad():
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, l2 = model(x)
        P5.append(torch.softmax(l5.float(), 1).cpu().numpy())
        PR.append(torch.softmax(l2.float(), 1)[:, 1].cpu().numpy())
        Y.append(it["label"])

        if (i + 1) % 32 == 0:
            elapsed = time.time() - t0
            eta = elapsed / (i + 1) * (len(items) - i - 1)
            print(f"   [tent] {i+1}/{len(items)}  ({elapsed:.0f}s, ETA {eta:.0f}s)", flush=True)

    return np.vstack(P5), np.concatenate(PR), np.array(Y)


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
    ap.add_argument("--tent-steps", type=int, default=3)
    ap.add_argument("--out", default="results/test_tent_vs_baseline.json")
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items = idx["items"]
    test_indices = idx["splits"]["test"]
    test_items = [items[i] for i in test_indices]
    print(f"自有测试集：{len(test_items)} 张")

    # 加载模型
    ck = torch.load(args.ckpt, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)

    # 基线
    print("\n===== 基线评估（自有测试集） =====")
    model1 = DualHead(bb, bb.num_features)
    model1.load_state_dict(ck["state_dict"])
    model1.to(device).eval()
    p5_base, pr_base, y_base = infer_baseline(model1, test_items, None, ck["mean"], ck["std"], device, ck.get("size", 384))
    res_base = report("基线（自有测试集）", y_base, p5_base, pr_base)

    # Tent
    print(f"\n===== Tent 评估（{args.tent_steps}步，自有测试集） =====")
    bb2 = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    model2 = DualHead(bb2, bb2.num_features)
    model2.load_state_dict(ck["state_dict"])
    model2.to(device).eval()
    p5_tent, pr_tent, y_tent = infer_tent(model2, test_items, ck["mean"], ck["std"], device,
                                           ck.get("size", 384), tent_steps=args.tent_steps)
    res_tent = report(f"Tent（{args.tent_steps}步）（自有测试集）", y_tent, p5_tent, pr_tent)

    # 对比
    print("\n===== 差值对比（Tent - 基线） =====")
    delta_f1 = res_tent["f1"] - res_base["f1"]
    delta_auc = res_tent["auroc"] - res_base["auroc"]
    print(f"  macro-F1: {res_base['f1']:.4f} → {res_tent['f1']:.4f}  ({delta_f1:+.4f})")
    print(f"  AUROC:    {res_base['auroc']:.4f} → {res_tent['auroc']:.4f}  ({delta_auc:+.4f})")
    for cls in NAMES.values():
        d = res_tent["recall"][cls] - res_base["recall"][cls]
        print(f"    {cls}: {res_base['recall'][cls]:.3f} → {res_tent['recall'][cls]:.3f}  ({d:+.3f})")

    out = {
        "config": {"ckpt": args.ckpt, "tent_steps": args.tent_steps},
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
