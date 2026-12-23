"""
pCR 表格模型基线（训练 + 独立评测）。

用法:
  python src/tabular_baseline.py --data data/breast_cases.json --model lr --seed 0
  python src/tabular_baseline.py --data data/breast_cases.json --model hgb --seed 0

数据就绪前可编译通过；接入数据后直接出指标。
划分：优先读记录自带 split 字段（train/val/test），否则按 seed 分层划分，默认 60/20/20。
"""
from __future__ import annotations

import argparse
import time
from datetime import datetime
from pathlib import Path

import numpy as np
from sklearn.model_selection import train_test_split

from datasets import load_records, build_dataset, _encode
from models import get_model
from common import compute_metrics, save_run

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs" / "02"


def _split(splits, y, seed, val_size, test_size=0.2):
    """返回有效记录的 train、val、test 下标，显式划分不重排。"""
    if any(splits):
        if not set(splits) <= {"train", "val", "test"}:
            raise ValueError("有效记录的 split 必须全部填写 train、val 或 test")
        return tuple([i for i, value in enumerate(splits) if value == part]
                     for part in ("train", "val", "test"))

    if not (val_size > 0 and test_size > 0 and val_size + test_size < 1):
        raise ValueError("验证集与测试集比例必须为正且之和小于 1")

    def partition(idx, size):
        try:
            return train_test_split(idx, test_size=size, random_state=seed, stratify=y[idx])
        except ValueError:  # 少数类或留出样本不足以分层
            return train_test_split(idx, test_size=size, random_state=seed)

    n_val = max(1, round(len(y) * val_size))
    n_test = max(1, round(len(y) * test_size))
    if len(y) - n_val - n_test < 2:
        raise ValueError("划分后训练集不足两个样本")
    tr, held = partition(np.arange(len(y)), n_val + n_test)
    if len(np.unique(y[tr])) == 1 and len(np.unique(y)) == 2:
        # 单例少数类必须留在训练集，否则二分类器无法拟合。
        rare = np.flatnonzero(y[held] != y[tr[0]])[0]
        tr[0], held[rare] = held[rare], tr[0]
    va, te = partition(held, n_test)
    return tr.tolist(), va.tolist(), te.tolist()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="病例 json/csv 路径")
    ap.add_argument("--model", default="lr", choices=["lr", "hgb", "lightgbm", "xgboost"])
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--val-size", type=float, default=0.2)
    ap.add_argument("--test-size", type=float, default=0.2)
    args = ap.parse_args()

    records = load_records(args.data)
    df, y, ids, splits, dropped = build_dataset(records)
    print(f"有效样本={len(y)}  剔除={len(dropped)}")
    for d in dropped:
        print(f"  [drop] {d['patient_id']}: {d['reason']}")

    if len(y) < 10:
        print("样本过少，不足以训练评测。")
        return

    tr, va, te = _split(splits, y, args.seed, args.val_size, args.test_size)
    if len(np.unique(y[tr])) < 2 or not (va or te):
        print("训练集缺少类别或没有独立评测样本，无法训练评测。")
        return
    X, feature_names = _encode(df, tr)
    Xtr, ytr = X[tr], y[tr]

    device_model = get_model(args.model, args.seed)
    t0 = time.time()
    device_model.fit(Xtr, ytr)
    train_minutes = (time.time() - t0) / 60

    date = datetime.now().strftime("%Y%m%d_%H%M")
    run_dir = RUNS / args.model / f"seed{args.seed}_{date}"
    config = {
        "model": args.model, "task": "pcr_binary", "seed": args.seed,
        "n_train": len(tr), "n_val": len(va), "n_test": len(te), "n_features": len(feature_names),
        "train_minutes": round(train_minutes, 2),
    }
    for part, idx in (("val", va), ("test", te)):
        if not idx:
            continue
        prob = device_model.predict_proba(X[idx])[:, 1]
        metrics, _ = compute_metrics(y[idx], prob)
        save_run(run_dir if part == "val" else run_dir / part, config | {"split": part},
                 metrics, y[idx], prob, [ids[i] for i in idx],
                 model=device_model, feature_names=feature_names)
        auc = "N/A" if metrics["auroc"] is None else f"{metrics['auroc']:.4f}"
        print(f"\n[{args.model} seed={args.seed} {part}] "
              f"AUROC={auc} F1={metrics['f1']:.4f} "
              f"sens={metrics['sensitivity_pcr']:.4f} spec={metrics['specificity_nonpcr']:.4f}")


if __name__ == "__main__":
    main()
