"""双口径转诊阈值校准（Tent后）。

口径A：五分类头的高危类别概率和（OLK+OSF+OCA）
口径B：二分类头的高危概率

分别找敏感度=1.0时的最优阈值，对比两种口径的表现。

用法：
    python src/calibrate_threshold_dual.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_curve
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import Predictor      # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG_ROOT = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
HIGH_RISK = {2, 4, 5}  # OLK, OSF, OCA


def find_best_threshold(labels: np.ndarray, scores: np.ndarray, target_sens: float = 1.0):
    """找敏感度>=target_sens时的最大阈值（最严格的那个）。
    roc_curve的thresholds从大到小排列，tpr随阈值减小而递增。
    第一个满足tpr>=target的位置，对应的是最大的阈值。
    """
    fpr, tpr, thresholds = roc_curve(labels, scores)
    idx = np.where(tpr >= target_sens)[0]
    if len(idx) == 0:
        return None
    best_idx = idx[0]  # 取第一个满足的位置 = 最大的阈值（最严格）
    return {
        "threshold": float(thresholds[best_idx]),
        "sensitivity": float(tpr[best_idx]),
        "specificity": float(1 - fpr[best_idx]),
        "fpr": float(fpr[best_idx]),
    }


def eval_at_threshold(labels: np.ndarray, scores: np.ndarray, threshold: float):
    """在指定阈值下评估。"""
    pred = scores >= threshold
    tp = int(((pred == 1) & (labels == 1)).sum())
    fn = int(((pred == 0) & (labels == 1)).sum())
    fp = int(((pred == 1) & (labels == 0)).sum())
    tn = int(((pred == 0) & (labels == 0)).sum())
    sens = tp / max(tp + fn, 1)
    spec = tn / max(tn + fp, 1)
    ppv = tp / max(tp + fp, 1)
    return {
        "threshold": float(threshold),
        "sensitivity": float(sens),
        "specificity": float(spec),
        "ppv": float(ppv),
        "referrals": int(tp + fp),
        "missed": int(fn),
    }


def main() -> int:
    ckpt = "runs/planB/seed8_20261106-1944/best.pt"

    # 加载带Tent的Predictor
    predictor = Predictor(ckpt, tent_enabled=True, tent_steps=3, tent_lr=5e-4)

    # 加载验证集
    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items = idx["items"]
    val_indices = idx["splits"]["val"]
    val_items = [items[i] for i in val_indices]
    print(f"验证集：{len(val_items)} 张")

    # 跑所有验证集样本
    scores_five = []  # 口径A：五分类高危概率和
    scores_binary = []  # 口径B：二分类头输出
    labels = []
    for i, it in enumerate(val_items):
        img = Image.open(IMG_ROOT / it["path"]).convert("RGB")
        r = predictor.predict(img, threshold=0.5)

        # 口径A：五分类高危概率和
        five_probs = r["five_class"]
        score_a = five_probs["OLK"] + five_probs["OSF"] + five_probs["OCA"]
        scores_five.append(score_a)

        # 口径B：二分类头输出
        scores_binary.append(r["risk"]["score"])

        labels.append(1 if it["label"] in HIGH_RISK else 0)
        if (i + 1) % 32 == 0:
            print(f"  {i+1}/{len(val_items)}", flush=True)

    scores_five = np.array(scores_five)
    scores_binary = np.array(scores_binary)
    labels = np.array(labels)

    print(f"\n验证集统计：高危 {labels.sum()} 张，低危 {len(labels)-labels.sum()} 张")

    # ===== 口径A：五分类风险分数 =====
    print("\n" + "=" * 56)
    print("口径A：五分类高危概率和（OLK+OSF+OCA）")
    print("=" * 56)

    best_a = find_best_threshold(labels, scores_five, target_sens=1.0)
    if best_a:
        print(f"\n敏感度=1.0时的最优阈值：")
        print(f"  阈值: {best_a['threshold']:.4f}")
        print(f"  敏感度: {best_a['sensitivity']:.3f}")
        print(f"  特异度: {best_a['specificity']:.3f}")

    # 原阈值0.195在口径A下的表现
    eval_a_old = eval_at_threshold(labels, scores_five, 0.195)
    print(f"\n原阈值0.195在口径A下的表现：")
    print(f"  敏感度: {eval_a_old['sensitivity']:.3f}")
    print(f"  特异度: {eval_a_old['specificity']:.3f}")
    print(f"  PPV: {eval_a_old['ppv']:.3f}")
    print(f"  转诊: {eval_a_old['referrals']}/{len(labels)}")
    print(f"  漏诊: {eval_a_old['missed']}")

    # ===== 口径B：二分类风险分数 =====
    print("\n" + "=" * 56)
    print("口径B：二分类头高危概率")
    print("=" * 56)

    best_b = find_best_threshold(labels, scores_binary, target_sens=1.0)
    if best_b:
        print(f"\n敏感度=1.0时的最优阈值：")
        print(f"  阈值: {best_b['threshold']:.4f}")
        print(f"  敏感度: {best_b['sensitivity']:.3f}")
        print(f"  特异度: {best_b['specificity']:.3f}")

    # 原阈值0.195在口径B下的表现
    eval_b_old = eval_at_threshold(labels, scores_binary, 0.195)
    print(f"\n原阈值0.195在口径B下的表现：")
    print(f"  敏感度: {eval_b_old['sensitivity']:.3f}")
    print(f"  特异度: {eval_b_old['specificity']:.3f}")
    print(f"  PPV: {eval_b_old['ppv']:.3f}")
    print(f"  转诊: {eval_b_old['referrals']}/{len(labels)}")
    print(f"  漏诊: {eval_b_old['missed']}")

    # ===== 总结对比 =====
    print("\n" + "=" * 56)
    print("总结对比")
    print("=" * 56)
    print(f"{'口径':<20} {'最优阈值':>10} {'敏感度':>8} {'特异度':>8} {'PPV':>8}")
    print("-" * 56)
    if best_a:
        print(f"{'A:五分类风险和':<20} {best_a['threshold']:>10.4f} {best_a['sensitivity']:>8.3f} {best_a['specificity']:>8.3f} {'-':>8}")
    if best_b:
        print(f"{'B:二分类头':<20} {best_b['threshold']:>10.4f} {best_b['sensitivity']:>8.3f} {best_b['specificity']:>8.3f} {'-':>8}")

    # 保存结果
    out = {
        "n_val": len(labels),
        "n_high_risk": int(labels.sum()),
        "five_class": {
            "best_threshold": best_a,
            "old_threshold_0.195": eval_a_old,
        },
        "binary_head": {
            "best_threshold": best_b,
            "old_threshold_0.195": eval_b_old,
        },
    }
    (ROOT / "results" / "threshold_calibration_dual.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存 results/threshold_calibration_dual.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
