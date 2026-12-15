"""Tent后转诊阈值重新校准。

目标：保持敏感度=1.0（不漏诊任何癌症），尽量提高特异度（减少转诊量）。
对比原来的阈值0.195在Tent后的表现。

用法：
    python src/calibrate_threshold_tent.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import roc_curve
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import Predictor      # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG_ROOT = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
HIGH_RISK = {2, 4, 5}  # OLK, OSF, OCA


def main() -> int:
    ckpt = "runs/planB/seed8_20261106-1944/best.pt"

    # 加载带Tent的Predictor
    predictor = Predictor(ckpt, tent_enabled=True, tent_steps=3, tent_lr=5e-4)

    # 加载验证集（不是测试集！）
    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items = idx["items"]
    val_indices = idx["splits"]["val"]
    val_items = [items[i] for i in val_indices]
    print(f"验证集：{len(val_items)} 张")

    # 跑所有验证集样本
    from PIL import Image
    risk_scores = []
    labels = []
    for i, it in enumerate(val_items):
        img = Image.open(IMG_ROOT / it["path"]).convert("RGB")
        r = predictor.predict(img, threshold=0.5)
        risk_scores.append(r["risk"]["score"])
        labels.append(1 if it["label"] in HIGH_RISK else 0)
        if (i + 1) % 32 == 0:
            print(f"  {i+1}/{len(val_items)}", flush=True)

    risk_scores = np.array(risk_scores)
    labels = np.array(labels)

    print(f"\n验证集统计：高危 {labels.sum()} 张，低危 {len(labels)-labels.sum()} 张")

    # 找ROC曲线
    fpr, tpr, thresholds = roc_curve(labels, risk_scores)

    # 找敏感度=1.0时的最小阈值（最严格的阈值）
    # tpr=1.0意味着所有高危都被召回
    target_tpr = 1.0
    idx_100 = np.where(tpr >= target_tpr)[0]
    if len(idx_100) > 0:
        best_idx = idx_100[-1]  # 取最大的阈值（最严格）
        new_threshold = thresholds[best_idx]
        new_spec = 1 - fpr[best_idx]
        new_sens = tpr[best_idx]
        print(f"\n===== 敏感度=1.0 时的最优阈值 =====")
        print(f"  新阈值: {new_threshold:.4f}")
        print(f"  敏感度: {new_sens:.3f}")
        print(f"  特异度: {new_spec:.3f}")
        print(f"  假阳性率: {fpr[best_idx]:.3f}")

    # 对比原来的阈值0.195
    old_threshold = 0.195
    pred_old = risk_scores >= old_threshold
    tp_old = int(((pred_old == 1) & (labels == 1)).sum())
    fn_old = int(((pred_old == 0) & (labels == 1)).sum())
    fp_old = int(((pred_old == 1) & (labels == 0)).sum())
    tn_old = int(((pred_old == 0) & (labels == 0)).sum())
    sens_old = tp_old / max(tp_old + fn_old, 1)
    spec_old = tn_old / max(tn_old + fp_old, 1)

    print(f"\n===== 原阈值0.195在Tent后的表现 =====")
    print(f"  敏感度: {sens_old:.3f}")
    print(f"  特异度: {spec_old:.3f}")
    print(f"  转诊人数: {tp_old + fp_old} / {len(labels)}")
    print(f"  漏诊: {fn_old} 张高危被漏掉")

    # 总结
    print(f"\n===== 总结 =====")
    print(f"  原阈值: 0.195 → 敏感度 {sens_old:.3f}, 特异度 {spec_old:.3f}")
    if len(idx_100) > 0:
        print(f"  新阈值: {new_threshold:.4f} → 敏感度 {new_sens:.3f}, 特异度 {new_spec:.3f}")
        delta = new_spec - spec_old
        print(f"  特异度变化: {delta:+.3f}（{'更好' if delta > 0 else '更差'}）")

    # 保存结果
    out = {
        "old_threshold": 0.195,
        "old_sensitivity": float(sens_old),
        "old_specificity": float(spec_old),
        "new_threshold": float(new_threshold) if len(idx_100) > 0 else None,
        "new_sensitivity": float(new_sens) if len(idx_100) > 0 else None,
        "new_specificity": float(new_spec) if len(idx_100) > 0 else None,
        "n_val": len(labels),
        "n_high_risk": int(labels.sum()),
    }
    (ROOT / "results" / "threshold_calibration_tent.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存 results/threshold_calibration_tent.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
