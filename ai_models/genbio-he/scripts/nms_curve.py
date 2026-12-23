"""候选空间抑制（NMS）对照：提交的仍是单个读窗，但相邻高分块不再各占一个名额。

做法：按分数从高到低扫描，选中一个块就抑制它周围 r 个网格单元内的所有块，
再取前 k 个。r=1 等于 3x3 邻域，r=2 等于 5x5 邻域。
与区域合并相比，这里提交的还是一块 224 像素读窗，不会把大片组织算成一个候选。
"""
import csv
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eval_froc_ab as V  # noqa: E402

ROOT = V.ROOT
PROBS = os.path.join(ROOT, "数据", "features", "genbio_folds_a", "probs")
OUT = os.path.join(ROOT, "数据", "features", "genbio_dev_budget")
FEAT = V.FEAT
GRID = 512
RS = (0, 1, 2, 3)
KS = (1, 2, 8, 20, 30)


def nms_pick(coords_idx, logit, r, k):
    """返回按 NMS 规则选出的前 k 个块在 logit 数组中的下标。"""
    order = np.argsort(-logit)
    cell = {}
    picked = []
    blocked = set()
    for i in order:
        x, y = int(coords_idx[i][0]) // GRID, int(coords_idx[i][1]) // GRID
        if (x, y) in blocked:
            continue
        picked.append(int(i))
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                blocked.add((x + dx, y + dy))
        if len(picked) >= k:
            break
    return picked


def main():
    rows = [r for r in csv.DictReader(open(V.CSV_PATH, encoding="utf-8-sig")) if r["use"] == "dev"]
    slides = []
    for r in rows:
        s = V.build_slide(r["slide_id"], int(r["label"]), PROBS)
        if s is None:
            continue
        idx = np.load(os.path.join(PROBS, s["slide"] + "_idx.npy"))
        coords = np.load(os.path.join(FEAT, "coords", s["slide"] + ".npy"))
        s["cidx"] = coords[idx]
        s["logit"] = np.array([r0[0] for r0 in s["rows"]], dtype=np.float32)
        slides.append(s)
    n_les = sum(len(s["lesion_area"]) for s in slides)
    n_slides = len(slides)
    print("片 %d 病灶 %d" % (n_slides, n_les), flush=True)

    res = {}
    for r in RS:
        for k in KS:
            det, fp, hit_slides = set(), 0, 0
            small = 0
            for s in slides:
                pick = nms_pick(s["cidx"], s["logit"], r, k)
                seen = set()
                for i in pick:
                    lid = s["rows"][i][1]
                    if lid and lid not in seen:
                        seen.add(lid)
                        if float(s["lesion_area"][lid]) < 0.5:
                            small += 1
                    else:
                        fp += 1
                if seen:
                    hit_slides += 1
                det |= {(s["slide"], l) for l in seen}
            res["r%d_k%d" % (r, k)] = {"r": r, "k": k, "hits": len(det),
                                       "sens": round(len(det) / n_les, 4),
                                       "small": small, "fp_per_slide": round(fp / n_slides, 2),
                                       "slides_hit": hit_slides}
            print("  抑制半径 %d 前 %-2d 候选：命中 %3d (%.3f) 小于0.5 命中 %3d 误报/片 %.2f 有命中片 %d" % (
                r, k, len(det), len(det) / n_les, small, fp / n_slides, hit_slides), flush=True)
    with open(os.path.join(OUT, "nms_curve.json"), "w", encoding="utf-8") as f:
        json.dump({"slides": n_slides, "lesions": n_les, "grid": GRID, "res": res},
                  f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
