"""对主模型测试集指标做 bootstrap 置信区间。

回答"0.8639 这个数有多准"：在 204 张测试集上重采样 5000 次，
给出 macro-F1 / AUROC / 逐类召回的 95% CI。

用法：
    python src/bootstrap_ci.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from sklearn.metrics import f1_score, recall_score, roc_auc_score

ROOT = Path(__file__).resolve().parent.parent
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
HIGH_RISK = {2, 4, 5}
N_BOOT = 5000


def ci(v, lo=2.5, hi=97.5):
    return float(np.percentile(v, lo)), float(np.percentile(v, hi))


def main() -> int:
    z = np.load(ROOT / "cache" / "decision_probs.npz", allow_pickle=True)
    idx = json.loads((ROOT / "datasets/opmd/index.json").read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]
    y = np.array([items[i]["label"] for i in splits["test"]])

    # 主模型（含 TTA）在测试集上的概率
    P = z["test"]
    pred = P.argmax(1) + 1
    risk = P[:, [1, 3, 4]].sum(1)   # 高风险三类概率之和（OLK+OSF+OCA）
    ybin = np.isin(y, list(HIGH_RISK)).astype(int)

    rng = np.random.default_rng(0)
    f1s, aucs, recs = [], [], []
    n = len(y)
    for _ in range(N_BOOT):
        b = rng.integers(0, n, n)
        f1s.append(f1_score(y[b], pred[b], average="macro"))
        if len(np.unique(ybin[b])) > 1:
            aucs.append(roc_auc_score(ybin[b], risk[b]))
        recs.append(recall_score(y[b], pred[b], average=None,
                                 labels=[1, 2, 3, 4, 5], zero_division=0))
    f1s = np.array(f1s); aucs = np.array(aucs); recs = np.array(recs)

    print(f"测试集 n = {n}，bootstrap {N_BOOT} 次\n")
    print(f"{'指标':<12}{'点估计':>9}{'95% CI':>22}{'宽度':>8}")
    print(f"{'macro-F1':<12}{np.mean(f1s):>9.4f}{f'[{ci(f1s)[0]:.4f}, {ci(f1s)[1]:.4f}]':>22}{ci(f1s)[1]-ci(f1s)[0]:>8.4f}")
    print(f"{'高风险 AUROC':<12}{np.mean(aucs):>9.4f}{f'[{ci(aucs)[0]:.4f}, {ci(aucs)[1]:.4f}]':>22}{ci(aucs)[1]-ci(aucs)[0]:>8.4f}")
    print()
    for i, c in enumerate([1, 2, 3, 4, 5]):
        v = recs[:, i]
        l, h = ci(v)
        print(f"{NAMES[c]:<12}{np.mean(v):>9.3f}{f'[{l:.3f}, {h:.3f}]':>22}{h-l:>8.3f}")

    out = ROOT / "results" / "bootstrap_ci.json"
    out.write_text(json.dumps({
        "n": n, "n_boot": N_BOOT,
        "f1": {"mean": float(np.mean(f1s)), "ci": ci(f1s)},
        "auroc": {"mean": float(np.mean(aucs)), "ci": ci(aucs)},
        "recall": {NAMES[c]: {"mean": float(np.mean(recs[:, i])), "ci": ci(recs[:, i])}
                   for i, c in enumerate([1, 2, 3, 4, 5])},
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存 {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
