"""
共享工具：二分类指标、结果落盘、特征重要性导出（表格模型）。

标签口径：0 = non_pCR，1 = pCR。
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score,
                             roc_auc_score)

CLASS_NAMES = ["non_pCR", "pCR"]


def compute_metrics(y_true, prob_pcr, threshold: float = 0.5):
    """二分类指标。prob_pcr: P(pCR=1)。"""
    y_true = np.asarray(y_true)
    prob_pcr = np.asarray(prob_pcr)
    y_pred = (prob_pcr >= threshold).astype(int)

    auroc = None if len(np.unique(y_true)) < 2 else float(roc_auc_score(y_true, prob_pcr))
    tp = int(((y_pred == 1) & (y_true == 1)).sum())
    tn = int(((y_pred == 0) & (y_true == 0)).sum())
    fp = int(((y_pred == 1) & (y_true == 0)).sum())
    fn = int(((y_pred == 0) & (y_true == 1)).sum())
    sens = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0

    return {
        "threshold": threshold,
        "auroc": auroc,
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "f1": float(f1_score(y_true, y_pred, pos_label=1, zero_division=0)),
        "sensitivity_pcr": float(sens),
        "specificity_nonpcr": float(spec),
        "tp": tp, "tn": tn, "fp": fp, "fn": fn,
    }, y_pred


def _importance(model, feature_names: list[str]) -> list[tuple[str, float]]:
    """取模型特征重要性（LR 系数绝对值 / GBDT importance）。"""
    if hasattr(model, "coef_"):
        imp = np.abs(model.coef_[0])
    elif hasattr(model, "feature_importances_"):
        imp = model.feature_importances_
    else:
        return []
    order = np.argsort(imp)[::-1]
    return [(feature_names[i], float(imp[i])) for i in order]


def save_run(run_dir: Path, config: dict, metrics: dict, y_true,
             prob_pcr, ids, model=None, feature_names: list[str] | None = None):
    run_dir.mkdir(parents=True, exist_ok=True)

    with open(run_dir / "config.yaml", "w", encoding="utf-8") as f:
        import yaml
        yaml.safe_dump(config, f, allow_unicode=True)

    full = {**config, **metrics}
    with open(run_dir / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(full, f, ensure_ascii=False, indent=2)

    with open(run_dir / "preds.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "label", "prob_pcr", "pred"])
        for i, _id in enumerate(ids):
            w.writerow([_id, int(y_true[i]), f"{prob_pcr[i]:.6f}",
                        int(prob_pcr[i] >= config.get("threshold", 0.5))])

    if model is not None and feature_names:
        imp = _importance(model, feature_names)
        with open(run_dir / "feature_importance.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["feature", "importance"])
            w.writerows(imp)

    cm = confusion_matrix(y_true, (np.asarray(prob_pcr) >= config.get("threshold", 0.5)).astype(int),
                          labels=[0, 1])
    fig, ax = plt.subplots(figsize=(6, 5))
    ax.imshow(cm, cmap="Blues")
    ax.set_xticks([0, 1]); ax.set_yticks([0, 1])
    ax.set_xticklabels(CLASS_NAMES); ax.set_yticklabels(CLASS_NAMES)
    ax.set_xlabel("Pred"); ax.set_ylabel("True")
    for i in range(2):
        for j in range(2):
            ax.text(j, i, str(cm[i, j]), ha="center", va="center",
                    color="white" if cm[i, j] > cm.max() / 2 else "black")
    auc = "N/A" if metrics["auroc"] is None else f"{metrics['auroc']:.4f}"
    ax.set_title(f"AUROC={auc}  F1={metrics['f1']:.4f}")
    fig.colorbar(ax.images[0])
    fig.tight_layout()
    fig.savefig(run_dir / "confusion_matrix.png", dpi=120)
    plt.close(fig)
    print(f"[saved] {run_dir}")
