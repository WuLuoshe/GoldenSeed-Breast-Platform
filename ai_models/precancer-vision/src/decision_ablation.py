"""消融：单独看"逐类偏置"和"OCA 提升"各自在测试集上的效果。"""
import json
from pathlib import Path

import numpy as np
from sklearn.metrics import f1_score, recall_score

ROOT = Path(__file__).resolve().parent.parent
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
PRE = [2, 3, 4]

z = np.load(ROOT / "cache" / "decision_probs.npz", allow_pickle=True)
idx = json.loads((ROOT / "datasets/opmd/index.json").read_text(encoding="utf-8"))
items, splits = idx["items"], idx["splits"]
Y = {
    "val": np.array([items[i]["label"] for i in splits["val"]]),
    "test": np.array([items[i]["label"] for i in splits["test"]]),
}
mf = json.loads((ROOT / "datasets/smart_split/test_manifest.json").read_text(encoding="utf-8"))
Y["phone"] = np.array([it["label"] for it in mf["items"]])
P = {k: z[k] for k in ("val", "test", "phone")}

BIAS = np.array([0.2, 0.2, -0.3, -0.3, 0.0])


def f1(y, p):
    return f1_score(y, p, average="macro")


def oca_prec(y, p):
    return int(sum(1 for a, b in zip(y, p) if a == 5 and b in PRE))


def decide(k, bias=None, t_oca=0.0):
    q = P[k]
    lg = np.log(np.clip(q, 1e-9, None)) + (BIAS if bias else 0.0)
    pred = lg.argmax(1) + 1
    if t_oca:
        m = np.isin(pred, PRE) & (q[:, 4] >= t_oca)
        pred = np.where(m, 5, pred)
    return pred


print(f"{'配置':<34}{'val F1':>9}{'test F1':>9}{'phone F1':>10}{'test 癌→癌前':>13}")
configs = [
    ("基线 argmax", None, 0.0),
    ("仅逐类偏置", True, 0.0),
    ("仅 OCA 提升 t=0.32", None, 0.32),
    ("仅 OCA 提升 t=0.50", None, 0.50),
    ("偏置 + 提升 0.32（验证集最优）", True, 0.32),
]
for name, b, t in configs:
    vals = []
    for k in ("val", "test", "phone"):
        p = decide(k, b, t)
        vals.append(f1(Y[k], p))
    ptest = decide("test", b, t)
    print(f"{name:<34}{vals[0]:>9.4f}{vals[1]:>9.4f}{vals[2]:>10.4f}{oca_prec(Y['test'], ptest):>9}/42")

print("\n测试集逐类召回（仅 OCA 提升 0.32）：")
p = decide("test", None, 0.32)
rec = recall_score(Y["test"], p, average=None, labels=[1, 2, 3, 4, 5], zero_division=0)
print("  " + "  ".join(f"{NAMES[c]} {rec[int(c)-1]:.2f}" for c in [1, 2, 3, 4, 5]))
