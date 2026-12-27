"""A/B 两组定位评估：同分数候选整批纳入，按每片误报预算比较小病灶检出。

排序分数用 logit，避免 sigmoid 饱和。阈值扫描时把相同分数的候选一次全部纳入，
再统计病灶检出与误报，工作点取每片平均误报不超过 1 次时检出最高的阈值。
"""
import argparse
import csv
import json
import os
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FEAT = os.path.join(ROOT, "数据", "features", "Camelyon16_MIL")
ANN = os.path.join(ROOT, "数据", "CAMELYON16", "annotations")
IMG = os.path.join(ROOT, "数据", "CAMELYON16", "images")
OUTD = os.path.join(ROOT, "数据", "features", "pathfm_dev")
CSV_PATH = os.path.join(ROOT, "张斌_HE模型启动", "名单_v9_40张.csv")
MAX_SIDE = 8192
FP_BUDGETS = [0.25, 0.5, 1, 2, 4, 8]
MM_BUCKETS = [(0.5, "<0.5mm2"), (5, "0.5-5mm2"), (51, "5-51mm2"), (float("inf"), ">51mm2")]


def read_polys(path):
    polys = []
    for ann in ET.parse(path).getroot().iter("Annotation"):
        if ann.get("PartOfGroup", "").lower() != "tumor":
            continue
        pts = [(float(c.get("X")), float(c.get("Y"))) for c in ann.iter("Coordinate")]
        if len(pts) >= 3:
            polys.append(pts)
    return polys


def build_slide(sid, label, probs_dir):
    lp = os.path.join(probs_dir, sid + "_logit.npy")
    if not os.path.exists(lp):
        return None
    meta = json.load(open(os.path.join(OUTD, sid + "_meta.json"), encoding="utf-8"))
    coords = np.load(os.path.join(FEAT, "coords", sid + ".npy"))
    idx = np.load(os.path.join(probs_dir, sid + "_idx.npy"))
    logit = np.load(lp)
    if idx.ndim != 1 or logit.ndim != 1 or idx.size != logit.size:
        raise ValueError(f"Expected equal-length 1D idx/logit arrays in slide {sid}")
    if (not np.issubdtype(idx.dtype, np.integer) or np.any(idx < 0)
            or np.any(idx >= len(coords)) or np.unique(idx).size != idx.size):
        raise ValueError(f"Expected unique in-range integer indices in slide {sid}")
    if not np.all(np.isfinite(logit)):
        raise ValueError(f"Non-finite score in slide {sid}")
    win, off = int(meta["read_l0"]), int(meta["offset_l0"])
    mpp0 = float(meta["level_mpp"]) / float(meta["scale"])

    import openslide
    sl = openslide.OpenSlide(os.path.join(IMG, sid + ".tif"))
    W, H = sl.dimensions
    sl.close()

    polys = read_polys(os.path.join(ANN, sid + ".xml")) if label == 1 else []
    lesion_area, cover = {}, {}
    if polys:
        step = max(1, int(np.ceil(max(W, H) / MAX_SIDE)))
        mw, mh = (W + step - 1) // step, (H + step - 1) // step
        img = Image.new("I", (mw, mh), 0)
        d = ImageDraw.Draw(img)
        for k, poly in enumerate(polys, start=1):
            d.polygon([(x / step, y / step) for x, y in poly], fill=k)
        raster = np.asarray(img, dtype=np.int32)
        ids, cnts = np.unique(raster[raster > 0], return_counts=True)
        lesion_area = {int(i): int(c) * step * step * mpp0 * mpp0 / 1e6 for i, c in zip(ids, cnts)}
        cover = {k: 0 for k in lesion_area}
    else:
        raster, step, mw, mh = None, 1, 0, 0

    rows = []
    for j, lg in zip(idx, logit):
        lid = 0
        if raster is not None:
            x0, y0 = int(coords[j, 0]) + off, int(coords[j, 1]) + off
            a, b = max(0, x0 // step), max(0, y0 // step)
            c = min(mw, -(-(x0 + win) // step))
            d2 = min(mh, -(-(y0 + win) // step))
            if c > a and d2 > b:
                sub = raster[b:d2, a:c]
                if sub.any():
                    u, cn = np.unique(sub[sub > 0], return_counts=True)
                    if len(u):
                        lid = int(u[np.argmax(cn)])
                        for k in u:
                            cover[int(k)] = cover.get(int(k), 0) + 1
        rows.append((float(lg), lid))
    return {"slide": sid, "label": label, "rows": rows, "lesion_area": lesion_area,
            "cover": cover, "blocks": len(rows)}


def _candidates(slides):
    """Validate scores and flatten to (score, lesion_id, slide_index) candidates."""
    cand = []
    for si, s in enumerate(slides):
        for score, lid in s["rows"]:
            if not np.isfinite(score):
                raise ValueError(f"Non-finite score in slide {s.get('slide')!r}: {score!r}")
            cand.append((float(score), lid, si))
    return cand


def sweep(slides):
    """同分数整批纳入的阈值扫描，返回每个不同分数的累计点。"""
    cand = _candidates(slides)
    cand.sort(key=lambda x: -x[0])
    detected = set()
    fp = 0
    points = []
    i = 0
    n = len(cand)
    while i < n:
        score = cand[i][0]
        j = i
        while j < n and cand[j][0] == score:
            _, lid, si = cand[j]
            key = (si, lid)
            if lid and key not in detected:
                detected.add(key)
            else:
                fp += 1
            j += 1
        points.append({"score": score, "fp_total": fp, "detected": len(detected)})
        i = j
    return points, len(slides)


def operating_point(slides, threshold):
    """Return (detected_keys, fp_total) for all candidates with score >= threshold.

    ``threshold=None`` (no threshold satisfies the FP budget) yields an empty
    detection set and zero false positives.
    """
    detected = set()
    fp = 0
    if threshold is None:
        return detected, fp
    cand = _candidates(slides)
    cand.sort(key=lambda x: -x[0])
    i = 0
    n = len(cand)
    while i < n and cand[i][0] >= threshold:
        score = cand[i][0]
        j = i
        while j < n and cand[j][0] == score:
            _, lid, si = cand[j]
            key = (si, lid)
            if lid and key not in detected:
                detected.add(key)
            else:
                fp += 1
            j += 1
        i = j
    return detected, fp


def topk_curve(slides, n_les, ks=(1, 2, 4, 8, 16), missing=None):
    n_slides = len(slides)
    if n_slides == 0:
        detail = ", ".join(missing) if missing else "no slides supplied"
        raise ValueError(f"Cannot compute per-slide top-k metrics with zero slides (missing: {detail})")
    topk = []
    for k in ks:
        det, fpk = 0, 0
        for si, s in enumerate(slides):
            top = sorted(s["rows"], key=lambda r: -r[0])[:k]
            seen = set()
            for score, lid in top:
                if lid and lid not in seen:
                    seen.add(lid)
                else:
                    fpk += 1
            det += len(seen)
        topk.append({"top_k": k, "fp_per_slide": round(fpk / n_slides, 2),
                     "lesions_detected": det, "lesion_sens": round(det / max(1, n_les), 4)})
    return topk


def evaluate_slides(slides, budgets=FP_BUDGETS, missing=None):
    """Pure in-memory FROC evaluation over slide dicts."""
    n_slides = len(slides)
    if n_slides == 0:
        detail = ", ".join(missing) if missing else "no slides supplied"
        raise ValueError(f"Cannot evaluate FROC with zero slides; missing slides: {detail}")
    points, _ = sweep(slides)
    n_les = sum(len(s["lesion_area"]) for s in slides)
    curve = []
    for b in budgets:
        allowed = b * n_slides
        best = None
        for p in points:
            if p["fp_total"] <= allowed:
                best = p
        curve.append({"fp_per_slide": b, "threshold": best["score"] if best else None,
                      "lesions_detected": best["detected"] if best else 0,
                      "lesion_sens": round((best["detected"] if best else 0) / max(1, n_les), 4)})
    op = None
    for p in points:
        if p["fp_total"] <= 1.0 * n_slides:
            op = p
    op_thr = op["score"] if op else None
    detected, fp = operating_point(slides, op_thr)

    buckets = {name: {"lesions": 0, "no_cover": 0, "covered_missed": 0, "detected": 0}
               for _, name in MM_BUCKETS}
    for si, s in enumerate(slides):
        for lid, area in s["lesion_area"].items():
            name = next(nm for lim, nm in MM_BUCKETS if area < lim)
            b = buckets[name]
            b["lesions"] += 1
            if s["cover"].get(lid, 0) == 0:
                b["no_cover"] += 1
            elif (si, lid) in detected:
                b["detected"] += 1
            else:
                b["covered_missed"] += 1

    topk = topk_curve(slides, n_les, missing=missing)
    return {
        "slides": n_slides,
        "lesions": n_les,
        "froc_by_budget": curve,
        "operating_point_1fp": {"threshold": op_thr,
                                "fp_total": fp,
                                "lesions_detected": len(detected),
                                "lesion_sens": round(len(detected) / max(1, n_les), 4)},
        "topk": topk,
        "small_lesion": buckets,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", default="A", choices=["A", "B"])
    args = ap.parse_args()
    probs_dir = os.path.join(ROOT, "数据", "features", "genbio_folds_" + args.group.lower(), "probs")
    out_dir = os.path.dirname(probs_dir)

    rows = [r for r in csv.DictReader(open(CSV_PATH, encoding="utf-8-sig")) if r["use"] == "dev"]
    slides = []
    missing = []
    for r in rows:
        s = build_slide(r["slide_id"], int(r["label"]), probs_dir)
        if s is None:
            missing.append(r["slide_id"])
        else:
            slides.append(s)
    result = evaluate_slides(slides, missing=missing)
    n_slides = result["slides"]
    n_les = result["lesions"]
    curve = result["froc_by_budget"]
    op_block = result["operating_point_1fp"]
    buckets = result["small_lesion"]

    out = {"group": args.group, "slides": n_slides, "lesions": n_les,
           "protocol": {"ranking": "logit", "tie": "同分数整批纳入",
                        "froc": "全部切片汇总，横轴总误报/总片数",
                        "operating_point": "每片平均误报不超过 1 次"},
           "froc_by_budget": curve,
           "operating_point_1fp": op_block,
           "topk": result["topk"],
           "small_lesion": buckets}
    with open(os.path.join(out_dir, "froc.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    md = ["# %s 组定位评估" % args.group, "",
          "切片 %d，病灶 %d，排序分数为 logit，同分数整批纳入。" % (n_slides, n_les), "",
          "| 每片误报 | 阈值 | 检出病灶 | 病灶敏感度 |", "| --- | --- | --- | --- |"]
    for c in curve:
        md.append("| %s | %s | %d | %.4f |" % (c["fp_per_slide"], c["threshold"],
                                             c["lesions_detected"], c["lesion_sens"]))
    md += ["", "| 面积区间 | 病灶数 | 无窗口覆盖 | 覆盖未检出 | 已检出 |", "| --- | --- | --- | --- | --- |"]
    for _, nm in MM_BUCKETS:
        b = buckets[nm]
        md.append("| %s | %d | %d | %d | %d |" % (nm, b["lesions"], b["no_cover"],
                                                 b["covered_missed"], b["detected"]))
    with open(os.path.join(out_dir, "froc.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md))

    print("%s 组 病灶 %d 片数 %d" % (args.group, n_les, n_slides), flush=True)
    for c in curve:
        print("  FP/片 %-5s 阈值 %-10s 敏感度 %.4f (%d/%d)" % (
            c["fp_per_slide"], c["threshold"], c["lesion_sens"], c["lesions_detected"], n_les),
            flush=True)
    print("  工作点 1 FP/片：阈值 %s 检出 %d/%d 敏感度 %.4f，实际误报 %d 次" % (
        op_block["threshold"],
        op_block["lesions_detected"], n_les, op_block["lesion_sens"], op_block["fp_total"]),
        flush=True)
    for _, nm in MM_BUCKETS:
        b = buckets[nm]
        print("  %-9s 病灶 %3d 无覆盖 %3d 覆盖未检出 %3d 已检出 %3d" % (
            nm, b["lesions"], b["no_cover"], b["covered_missed"], b["detected"]), flush=True)
    print("写入 %s" % out_dir, flush=True)


if __name__ == "__main__":
    main()
