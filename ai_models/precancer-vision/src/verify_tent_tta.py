"""验证两个假设：

假设 A：TTA 在斯里兰卡域上是**有害**的，Tent 的“提升”一部分是在抵消 TTA 的损害。
         做法：fold0 上分别测 Predictor(tta=True) 与 Predictor(tta=False)。

假设 B：Tent 模式推荐阈值 0.024 会让特异度崩溃。
         做法：自有验证集上，按 tent 开/关分别算 0.195 / 0.024 的敏感度与特异度。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from sklearn.metrics import f1_score, roc_auc_score

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import Predictor                    # noqa: E402

SL = ROOT / "datasets/srilanka"
HIGH = {2, 4, 5}


def sl_fold0():
    idx = json.loads((SL / "index.json").read_text(encoding="utf-8"))
    items = [it for it in idx["items"] if it["fold"] == 0 and it["image"] != "N-260-01"]
    return [(SL / it["path"], it["class"]) for it in items]


def eval_paths(pred: Predictor, pairs, tag):
    ys, phs, preds = [], [], []
    for p, y in pairs:
        r = pred.predict(Image.open(p).convert("RGB"))
        ys.append(y)
        fc = r["five_class"]
        names = ["Normal", "OLK", "OLP", "OSF", "OCA"]
        preds.append(max(range(5), key=lambda i: fc[names[i]]) + 1)
        phs.append(r["risk"]["score"])
    y = np.array(ys)
    pr = np.array(preds)
    f1 = f1_score(y, pr, average="macro")
    auc = roc_auc_score(np.isin(y, list(HIGH)).astype(int), np.array(phs))
    oca = float((pr[y == 5] == 5).mean()) if (y == 5).sum() else None
    print(f"  {tag:<28} F1 {f1:.4f}   AUROC {auc:.4f}   OCA 召回 {oca:.3f}")
    return {"tag": tag, "f1": float(f1), "auroc": float(auc), "oca_recall": oca}


def operating_point(pred: Predictor, pairs, tag):
    ys, phs = [], []
    for p, y in pairs:
        r = pred.predict(Image.open(p).convert("RGB"))
        ys.append(y)
        phs.append(r["risk"]["score"])
    y = np.array(ys)
    ph = np.array(phs)
    pos = np.isin(y, list(HIGH))
    out = {}
    for thr in (0.195, 0.024):
        flag = ph >= thr
        sens = float(flag[pos].mean()) if pos.any() else None
        spec = float((~flag[~pos]).mean()) if (~pos).any() else None
        ref_rate = float(flag.mean())
        out[f"thr_{thr}"] = {"sens": sens, "spec": spec, "referral_rate": ref_rate}
        print(f"  {tag} 阈值 {thr:<6} 敏感度 {sens:.3f}  特异度 {spec:.3f}  转诊率 {ref_rate*100:.1f}%")
    return out


def main() -> int:
    res = {"hypothesis_A": [], "hypothesis_B": {}}

    print("=" * 66)
    print("假设 A：TTA 对斯里兰卡是否有害")
    pairs = sl_fold0()
    print(f"fold0 {len(pairs)} 张")
    p_tta_on = Predictor(str(ROOT / "models/current/best.pt"), tent_enabled=False)
    p_tta_on.tta = True
    res["hypothesis_A"].append(eval_paths(p_tta_on, pairs, "TTA 开（原报告基线）"))
    p_tta_off = Predictor(str(ROOT / "models/current/best.pt"), tent_enabled=False)
    p_tta_off.tta = False
    res["hypothesis_A"].append(eval_paths(p_tta_off, pairs, "TTA 关"))

    print("\n假设 B：Tent 模式阈值 0.024 的操作点（自有验证集 205 张）")
    o = json.loads((ROOT / "datasets/opmd/index.json").read_text(encoding="utf-8"))
    val = [(ROOT / "datasets/opmd/raw/mouth_data" / o["items"][i]["path"],
            o["items"][i]["label"]) for i in o["splits"]["val"]]
    print(f"验证集 {len(val)} 张")

    p_base = Predictor(str(ROOT / "models/current/best.pt"), tent_enabled=False)
    p_base.tta = False
    print("  [基线模式]")
    res["hypothesis_B"]["baseline"] = operating_point(p_base, val, "基线")

    p_tent = Predictor(str(ROOT / "models/current/best.pt"),
                       tent_enabled=True, tent_steps=3, tent_lr=5e-4)
    p_tent.tta = False
    print("  [Tent 模式]")
    res["hypothesis_B"]["tent"] = operating_point(p_tent, val, "Tent")

    (ROOT / "results/verify_tent_tta.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n已保存 results/verify_tent_tta.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
