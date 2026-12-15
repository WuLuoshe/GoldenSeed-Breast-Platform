"""独立验证 Tent：交叉折稳健性 + 配对显著性检验。

为什么需要这个验证：
    原报告只在**斯里兰卡 fold0** 上做，且用同一测试集挑选超参（4 组配置）。
    这会产生选择偏差——4 个估计里取最大，天然偏高。
    本脚本在 5 个折上各做一次基线 vs Tent，并用配对 McNemar 检验差异是否显著。

协议：无 TTA（隔离 Tent 本身的影响），letterbox 384，温度校准不参与。
用法：python src/verify_tent.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import timm
import torch
from PIL import Image
from sklearn.metrics import f1_score, roc_auc_score
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import DualHead                                  # noqa: E402
from tent_adapt import (backup_ln_params, restore_ln_params,   # noqa: E402
                        entropy_minimization_step)

CKPT = ROOT / "models/current/best.pt"
SL = ROOT / "datasets/srilanka"
HIGH = {2, 4, 5}
STEPS = 3
LR = 5e-4
OUT = ROOT / "results" / "verify_tent.json"


def load():
    ck = torch.load(CKPT, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    m = DualHead(bb, bb.num_features)
    m.load_state_dict(ck["state_dict"])
    m.eval().cuda()
    tf = T.Compose([T.Resize(int(384 * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                    T.CenterCrop(384), T.ToTensor(), T.Normalize(ck["mean"], ck["std"])])
    return m, tf


def tent_setup(m):
    for p in m.parameters():
        p.requires_grad_(False)
    ln = [mod.weight for mod in m.modules() if isinstance(mod, torch.nn.LayerNorm) and mod.weight is not None]
    ln += [mod.bias for mod in m.modules() if isinstance(mod, torch.nn.LayerNorm) and mod.bias is not None]
    for p in ln:
        p.requires_grad_(True)
    opt = torch.optim.AdamW(ln, lr=LR, weight_decay=0.0)
    return opt, backup_ln_params(m), sum(p.numel() for p in ln)


@torch.no_grad()
def infer(m, tf, paths):
    xs = torch.stack([tf(Image.open(p).convert("RGB")) for p in paths]).cuda()
    with torch.autocast("cuda", dtype=torch.bfloat16):
        l5, _ = m(xs)
    return torch.softmax(l5.float(), 1).cpu().numpy()


def adapt(m, opt, backup, tf, paths):
    outs = []
    for p in paths:
        restore_ln_params(m, backup)
        x = tf(Image.open(p).convert("RGB")).unsqueeze(0).cuda()
        with torch.enable_grad():
            if torch.cuda.is_available():
                with torch.autocast("cuda", dtype=torch.bfloat16):
                    entropy_minimization_step(m, x, opt, steps=STEPS)
            else:
                entropy_minimization_step(m, x, opt, steps=STEPS)
        m.eval()
        outs.append(infer(m, tf, [p])[0])
    return np.array(outs)


def mcnemar(a_ok, b_ok):
    """精确二项检验（配对），返回 p 值。"""
    from scipy.stats import binomtest
    b = int(np.sum(a_ok & ~b_ok))
    c = int(np.sum(~a_ok & b_ok))
    if b + c == 0:
        return 1.0, b, c
    return float(binomtest(b, b + c, 0.5).pvalue), b, c


def main() -> int:
    m, tf = load()
    idx = json.loads((SL / "index.json").read_text(encoding="utf-8"))
    items = [it for it in idx["items"] if it["image"] != "N-260-01"]

    opt, backup, n_ln = tent_setup(m)
    print(f"Tent 可调参数：{n_ln/1e3:.1f}K\n")

    rows, all_b, all_t = [], [], []
    for fold in range(5):
        held = [it for it in items if it["fold"] == fold]
        if not held:
            continue
        paths = [SL / it["path"] for it in held]
        y = np.array([it["class"] for it in held])

        m.eval()
        Pb = infer(m, tf, paths)
        Pt = adapt(m, opt, backup, tf, paths)
        restore_ln_params(m, backup)

        def stats(P):
            pred = P.argmax(1) + 1
            f1 = f1_score(y, pred, average="macro")
            auc = roc_auc_score(np.isin(y, list(HIGH)).astype(int),
                                P[:, [1, 3, 4]].sum(1))
            oca = float((pred[y == 5] == 5).mean()) if (y == 5).sum() else None
            return float(f1), float(auc), oca, pred

        f1b, aucb, ocab, pb = stats(Pb)
        f1t, auct, ocat, pt = stats(Pt)
        p, b, c = mcnemar(pb == y, pt == y)
        all_b.append(pb == y); all_t.append(pt == y)

        rows.append({"fold": fold, "n": len(y),
                     "f1_base": f1b, "f1_tent": f1t, "dF1": f1t - f1b,
                     "auc_base": aucb, "auc_tent": auct, "dAUC": auct - aucb,
                     "oca_base": ocab, "oca_tent": ocat,
                     "mcnemar_p": p, "tent_fixed": b, "tent_broke": c})
        print(f"fold{fold}  n={len(y):>3}  F1 {f1b:.4f}→{f1t:.4f} ({f1t-f1b:+.4f})   "
              f"AUROC {aucb:.4f}→{auct:.4f} ({auct-aucb:+.4f})   "
              f"OCA {ocab:.3f}→{ocat:.3f}   McNemar p={p:.3f} (+{b}/-{c})")

    d = np.array([r["dF1"] for r in rows])
    da = np.array([r["dAUC"] for r in rows])
    print("\n" + "=" * 62)
    print(f"ΔF1  均值 {d.mean():+.4f} ± {d.std(ddof=1):.4f}   逐折: "
          + " ".join(f"{x:+.3f}" for x in d))
    print(f"ΔAUROC 均值 {da.mean():+.4f} ± {da.std(ddof=1):.4f}   逐折: "
          + " ".join(f"{x:+.3f}" for x in da))
    print(f"ΔF1 > 0 的折数：{int((d > 0).sum())}/5")

    # 汇总配对检验（所有折合并）
    okb = np.concatenate(all_b); okt = np.concatenate(all_t)
    p_all, b_all, c_all = mcnemar(okb, okt)
    print(f"\n全折合并 McNemar：Tent 改对 {b_all} 张、改错 {c_all} 张，p={p_all:.4f}")
    print("判定：" + ("✅ 显著（p<0.05）" if p_all < 0.05 else "❌ 不显著（p≥0.05）"))

    OUT.write_text(json.dumps({"per_fold": rows,
                               "dF1_mean": float(d.mean()), "dF1_std": float(d.std(ddof=1)),
                               "dAUC_mean": float(da.mean()),
                               "pooled_mcnemar": {"p": p_all, "fixed": b_all, "broke": c_all},
                               "config": {"steps": STEPS, "lr": LR, "tta": False,
                                          "ln_params": n_ln}},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存 {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
