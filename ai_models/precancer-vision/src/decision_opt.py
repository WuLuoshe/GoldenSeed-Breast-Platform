"""决策层优化：逐类偏置 + OCA 提升规则。

背景：
    现在用 argmax 决策，等于假设五类先验相等；且"癌被判成癌前"占 9/42。
    这两件事都能在**不重训**的前提下用决策规则改善。

做法（全部在验证集上调，测试集只用于检验迁移）：
    1. 先验校正：p'_i ∝ p_i / prior_i^τ，搜索 τ
    2. 逐类偏置：log p'_i + b_i，坐标轮换搜索 b_i
    3. OCA 提升：若预测为 OLK/OLP/OSF 且 p_oca >= t，改判 OCA，搜索 t

用法：
    python src/decision_opt.py --ckpt models/current/best.pt
"""
from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

import numpy as np
import torch
import timm
from PIL import Image, ImageOps
from sklearn.metrics import f1_score, recall_score
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import DualHead      # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
PRE = [2, 3, 4]        # 癌前病变（不含癌）
CACHE = ROOT / "cache" / "decision_probs.npz"


def tf_at(size, mean, std):
    return T.Compose([T.Resize(int(size * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                      T.CenterCrop(size), T.ToTensor(), T.Normalize(mean, std)])


@torch.no_grad()
def infer_tta(model, paths, mean, std, device, bs=24):
    combos = [(384, False), (448, False), (512, False), (384, True)]
    p5s = []
    for st in range(0, len(paths), bs):
        chunk = paths[st:st + bs]
        acc = 0.0
        for s, fl in combos:
            ims = [Image.open(p).convert("RGB") for p in chunk]
            if fl:
                ims = [ImageOps.mirror(im) for im in ims]
            tf = tf_at(s, mean, std)
            xs = torch.stack([tf(im) for im in ims]).to(device)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, _ = model(xs)
            acc = acc + torch.softmax(l5.float(), 1).cpu().numpy()
        p5s.append(acc / len(combos))
    return np.vstack(p5s)


def macro_f1(y, pred):
    return f1_score(y, pred, average="macro")


def oca_to_prec(y, pred):
    return int(sum(1 for a, b in zip(y, pred) if a == 5 and b in PRE))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="models/current/best.pt")
    ap.add_argument("--out", default="models/current/decision_rule.json")
    ap.add_argument("--recompute", action="store_true")
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]
    sets = {
        "val": [(IMG / items[i]["path"], items[i]["label"]) for i in splits["val"]],
        "test": [(IMG / items[i]["path"], items[i]["label"]) for i in splits["test"]],
    }
    mf = json.loads((ROOT / "datasets/smart_split/test_manifest.json").read_text(encoding="utf-8"))
    sets["phone"] = [(Path(mf["smart_root"]) / it["path"], it["label"]) for it in mf["items"]]

    if CACHE.exists() and not args.recompute:
        z = np.load(CACHE, allow_pickle=True)
        P = {k: z[k] for k in sets}
        print("已加载概率缓存")
    else:
        ck = torch.load(args.ckpt, map_location="cpu", weights_only=False)
        bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
        model = DualHead(bb, bb.num_features)
        model.load_state_dict(ck["state_dict"])
        model.to(device).eval()
        P = {}
        for k, items_k in sets.items():
            print(f"推理 {k}（{len(items_k)} 张，TTA 4 次）...", flush=True)
            P[k] = infer_tta(model, [p for p, _ in items_k], ck["mean"], ck["std"], device)
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        np.savez(CACHE, **P)
        print(f"已缓存 {CACHE.relative_to(ROOT)}")

    Y = {k: np.array([l for _, l in v]) for k, v in sets.items()}

    def apply_rules(p, tau, bias, t_oca):
        q = p.copy()
        if tau:
            prior = np.bincount(Y_tr - 1, minlength=5) / len(Y_tr)
            q = q / np.power(prior + 1e-9, tau)
            q = q / q.sum(1, keepdims=True)
        lg = np.log(np.clip(q, 1e-9, None)) + bias
        pred = lg.argmax(1) + 1
        if t_oca:
            pr = q[:, 4]
            m = np.isin(pred, PRE) & (pr >= t_oca)
            pred = np.where(m, 5, pred)
        return pred

    Y_tr = Y["val"]

    print("\n" + "=" * 64)
    print("基线（纯 argmax）")
    for k in ("val", "test", "phone"):
        pred = P[k].argmax(1) + 1
        print(f"  {k:<6} macro-F1 {macro_f1(Y[k], pred):.4f}   癌→癌前 {oca_to_prec(Y[k], pred)}")

    # ---- 1) 先验校正 τ ----
    best_tau, best_f1 = 0.0, macro_f1(Y_tr, P["val"].argmax(1) + 1)
    for tau in np.arange(0.0, 1.05, 0.05):
        f1 = macro_f1(Y_tr, apply_rules(P["val"], tau, np.zeros(5), 0))
        if f1 > best_f1:
            best_tau, best_f1 = float(tau), f1
    print(f"\n① 先验校正 τ = {best_tau:.2f}   验证 F1 {best_f1:.4f}")

    # ---- 2) 逐类偏置（坐标轮换）----
    bias = np.zeros(5)
    cur = best_f1
    for _ in range(3):
        for c in range(5):
            for delta in (-0.30, -0.20, -0.10, -0.05, 0.05, 0.10, 0.20, 0.30):
                b = bias.copy(); b[c] += delta
                f1 = macro_f1(Y_tr, apply_rules(P["val"], best_tau, b, 0))
                if f1 > cur + 1e-9:
                    cur, bias = f1, b
    print(f"② 逐类偏置 = {np.round(bias, 2).tolist()}   验证 F1 {cur:.4f}")

    # ---- 3) OCA 提升阈值 ----
    best_t, best_f1b = 0.0, cur
    for t in np.arange(0.30, 0.96, 0.02):
        f1 = macro_f1(Y_tr, apply_rules(P["val"], best_tau, bias, float(t)))
        if f1 > best_f1b:
            best_t, best_f1b = float(t), f1
    print(f"③ OCA 提升阈值 t = {best_t:.2f}   验证 F1 {best_f1b:.4f}")

    # ---- 在测试集/手机集上检验迁移 ----
    print("\n" + "=" * 64)
    print("优化后（规则在验证集调出，测试集只用于检验）")
    for k in ("val", "test", "phone"):
        base = P[k].argmax(1) + 1
        opt = apply_rules(P[k], best_tau, bias, best_t)
        print(f"  {k:<6} F1 {macro_f1(Y[k], base):.4f} → {macro_f1(Y[k], opt):.4f}"
              f"   癌→癌前 {oca_to_prec(Y[k], base)} → {oca_to_prec(Y[k], opt)}")

    pred_t = apply_rules(P["test"], best_tau, bias, best_t)
    rec = recall_score(Y["test"], pred_t, average=None, labels=[1, 2, 3, 4, 5], zero_division=0)
    print("\n  测试集逐类召回：" + "  ".join(
        f"{NAMES[c]} {rec[int(c)-1]:.2f}" for c in [1, 2, 3, 4, 5]))

    out = ROOT / args.out
    out.write_text(json.dumps({
        "tau": best_tau, "bias": bias.tolist(), "t_oca": best_t,
        "val_f1_before": float(macro_f1(Y_tr, P["val"].argmax(1) + 1)),
        "val_f1_after": float(best_f1b),
        "test_f1_before": float(macro_f1(Y["test"], P["test"].argmax(1) + 1)),
        "test_f1_after": float(macro_f1(Y["test"], pred_t)),
        "note": "规则仅在 val 上调出；test/phone 用于检验迁移",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存 {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
