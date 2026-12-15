"""亚组公平性（类别内比较）：控制病种构成后，看同一类病变在不同人群的召回差异。

为什么必须这样做：直接比各亚组的 macro-F1 会被“病种构成不同”混淆
（例如嚼槟榔组几乎全是纤维化，导致 F1 天然低）。
公平性要看的是**同一病种**在不同人群中的召回是否一致。
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SL = ROOT / "datasets" / "srilanka"
NAMES = {1: "正常", 2: "白斑", 3: "苔藓", 4: "纤维化", 5: "癌"}


def main() -> int:
    z = np.load(ROOT / "results/sl_fold0_preds.npz", allow_pickle=True)
    P, y, pat = z["P"], z["y"], z["pat"]

    dem = pd.read_csv(SL / "Patientwise_Data.csv")
    dem.columns = [c.strip() for c in dem.columns]
    D = {}
    for _, r in dem.iterrows():
        D[str(r["Patient ID"])] = {
            "age": int(r["Age"]), "sex": str(r["Gender"]).strip().upper()[:1],
            "betel": str(r["Chewing_Betel_Quid"]).strip().lower() == "yes",
        }

    pred = P.argmax(1) + 1
    sex = np.array([D[p]["sex"] for p in pat])
    age = np.array([D[p]["age"] for p in pat])
    betel = np.array([D[p]["betel"] for p in pat])

    def recall(mask):
        out = {}
        for c in [1, 2, 3, 4, 5]:
            k = mask & (y == c)
            out[c] = (float((pred[k] == c).mean()), int(k.sum())) if k.sum() else (None, 0)
        return out

    groups = {
        "男性": sex == "M", "女性": sex == "F",
        "嚼槟榔": betel, "不嚼槟榔": ~betel,
        "<60 岁": age < 60, "≥60 岁": age >= 60,
    }

    res = {}
    print("类别内召回（n 为该组该类样本数）：\n")
    header = "类别      " + "".join(f"{g:<14}" for g in groups)
    print(header)
    for c in [1, 2, 3, 4, 5]:
        line = f"{NAMES[c]:<8}"
        for g, m in groups.items():
            r, n = recall(m)[c]
            if r is None or n < 8:
                line += f"{'—':<14}"
            else:
                line += f"{r:.2f} (n={n:<3})  "
        print(line)

    for g, m in groups.items():
        res[g] = {NAMES[c]: recall(m)[c][0] for c in [1, 2, 3, 4, 5]}

    # 差异量化
    print("\n=== 同一病种的最大召回差异 ===")
    pairs = [("男性", "女性"), ("嚼槟榔", "不嚼槟榔"), ("<60 岁", "≥60 岁")]
    for a, b in pairs:
        diffs = []
        for c in [1, 2, 3, 4, 5]:
            ra, na = recall(groups[a])[c]
            rb, nb = recall(groups[b])[c]
            if ra is not None and rb is not None and na >= 8 and nb >= 8:
                diffs.append((NAMES[c], ra - rb, na + nb))
        if diffs:
            diffs.sort(key=lambda x: -abs(x[1]))
            top = diffs[0]
            print(f"  {a} vs {b}: 最大差异在「{top[0]}」 {top[1]:+.2f}")
            for nm, d, n in diffs:
                print(f"      {nm:<6} {d:+.2f}  (合计 n={n})")

    (ROOT / "results/subgroup_fairness.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n已保存 results/subgroup_fairness.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
