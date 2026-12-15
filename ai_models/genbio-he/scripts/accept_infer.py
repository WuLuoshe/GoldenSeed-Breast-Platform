"""A 组最终权重的工程验收推理：逐片候选、热图叠加、坐标回读证明。

产物：
- {out}/probs/{sid}_idx.npy|_logit.npy|_prob.npy|_s{seed}_logit.npy
- {out}/candidates.csv：每片前 8 个候选的 L0 坐标、分数、病灶归属与面积
- {out}/heat_{sid}.jpg：组织缩略图 + 分数热图 + 病灶轮廓 + 前 2 候选方框
- {out}/jump_{sid}_{rank}.jpg：以候选坐标为中心回读原图，画出读窗边框，用于确认坐标能跳回原位
"""
import argparse
import csv
import json
import os

import numpy as np
import torch
from PIL import Image, ImageDraw

import eval_froc_ab as V
import train_genbio_folds_v3 as T

ROOT = T.ROOT
RES = os.path.join(ROOT, "数据", "features", "genbio_final")
OUTD = T.OUTD
FEAT = V.FEAT
IMG = V.IMG
TOP_N = 8
GRID = 512
MAX_SIDE = 3000


def load_models(weights_dir=None, device=T.DEV):
    weights_dir = weights_dir or os.path.join(RES, "models")
    ms = []
    for seed in T.SEEDS:
        m = T.Head().to(device)
        m.load_state_dict(torch.load(os.path.join(weights_dir, "s%d.pt" % seed),
                                     map_location=device, weights_only=True))
        m.eval()
        ms.append(m)
    return ms


def score_slide(ms, sid):
    x, ok, _, _ = T.load_parts(sid, "")
    return score_features(ms, x, ok)


def score_features(ms, x, ok, device=T.DEV):
    idx = np.where(ok)[0]
    out = np.zeros((len(ms), len(idx)), dtype=np.float32)
    with torch.no_grad():
        for s in range(0, len(idx), T.SCORE_BATCH):
            a = np.array(x[idx[s:s + T.SCORE_BATCH]], dtype=np.float32, copy=True)
            t = torch.from_numpy(a).to(device)
            for k, m in enumerate(ms):
                out[k, s:s + T.SCORE_BATCH] = m(t).cpu().numpy()
    return idx, out


def heat_panel(sid, meta, coords, idx, logit, polys, quick, expanded, outdir):
    import openslide
    sl = openslide.OpenSlide(os.path.join(IMG, sid + ".tif"))
    W, H = sl.dimensions
    thumb = sl.get_thumbnail((MAX_SIDE, MAX_SIDE)).convert("RGB")
    sl.close()
    img = render_heatmap(thumb, (W, H), meta, coords, idx, logit, polys, quick, expanded)
    path = os.path.join(outdir, "heat_%s.jpg" % sid)
    img.save(path, quality=88)
    return path


def render_heatmap(thumb, dimensions, meta, coords, idx, logit, polys=(), quick=(), expanded=()):
    W, H = dimensions
    mw, mh = thumb.size
    stepx, stepy = W / mw, H / mh

    win = int(meta["read_l0"])
    off = int(meta["offset_l0"])
    # 片内分位归一：绝对 logit 跨片不可比，热图用片内排名百分比着色
    order = np.argsort(np.argsort(logit))
    pct_tile = (order.astype(np.float32) + 1) / len(logit)
    hi = np.full((mh, mw), np.nan, dtype=np.float32)
    for j, q in zip(idx, pct_tile):
        x0 = int(coords[j, 0]) + off
        y0 = int(coords[j, 1]) + off
        a, b = max(0, int(x0 / stepx)), max(0, int(y0 / stepy))
        c = min(mw, int(np.ceil((x0 + win) / stepx)))
        d = min(mh, int(np.ceil((y0 + win) / stepy)))
        if c > a and d > b:
            hi[b:d, a:c] = np.fmax(hi[b:d, a:c], q)

    mask = ~np.isnan(hi)
    t = np.zeros_like(hi)
    t[mask] = np.clip((hi[mask] - 0.9) / 0.1, 0.0, 1.0)
    base = np.asarray(thumb).astype(np.float32)
    hot = base.copy()
    r = np.zeros_like(t)
    g = np.zeros_like(t)
    bch = np.zeros_like(t)
    stops = np.array([0.0, 0.33, 0.66, 1.0])
    for ch, vals in ((r, [0, 60, 255, 255]), (g, [180, 230, 210, 40]), (bch, [255, 90, 0, 0])):
        ch[mask] = np.interp(t[mask], stops, vals)
    alpha = np.zeros_like(t)
    alpha[mask] = 0.85 * t[mask]
    for ch in range(3):
        src = (r, g, bch)[ch]
        hot[..., ch] = base[..., ch] * (1 - alpha) + src * alpha
    hot = np.clip(hot, 0, 255).astype(np.uint8)
    hot[t < 0.001] = base[t < 0.001].astype(np.uint8)
    img = Image.fromarray(hot)
    d = ImageDraw.Draw(img)
    for poly in polys:
        d.line([(x / stepx, y / stepy) for x, y in poly] + [(poly[0][0] / stepx, poly[0][1] / stepy)],
               fill=(0, 255, 255), width=2)
    for t in expanded:
        x0, y0 = t["x_l0"] / stepx, t["y_l0"] / stepy
        d.rectangle([x0, y0, x0 + win / stepx, y0 + win / stepy], outline=(0, 255, 0), width=1)
    for rank, t in enumerate(quick, start=1):
        x0, y0 = t["x_l0"] / stepx, t["y_l0"] / stepy
        box = [x0, y0, x0 + win / stepx, y0 + win / stepy]
        d.rectangle(box, outline=(255, 255, 0), width=3)
        d.text((x0 + 4, max(0, y0 - 12)), "#%d" % rank, fill=(255, 255, 0))
    return img


def jump_shot(sid, x_l0, y_l0, win, outdir, rank):
    import openslide
    sl = openslide.OpenSlide(os.path.join(IMG, sid + ".tif"))
    W, H = sl.dimensions
    side = 1400
    cx, cy = x_l0 + win // 2, y_l0 + win // 2
    x0 = max(0, min(W - side, cx - side // 2))
    y0 = max(0, min(H - side, cy - side // 2))
    im = sl.read_region((x0, y0), 0, (min(side, W - x0), min(side, H - y0))).convert("RGB")
    im = im.resize((700, 700), Image.BILINEAR)
    sc = 700.0 / side
    d = ImageDraw.Draw(im)
    d.rectangle([(x_l0 - x0) * sc, (y_l0 - y0) * sc,
                 (x_l0 - x0 + win) * sc, (y_l0 - y0 + win) * sc], outline=(255, 0, 0), width=4)
    d.text((8, 8), "x%d y%d box%d" % (x_l0, y_l0, win), fill=(255, 0, 0))
    sl.close()
    p = os.path.join(outdir, "jump_%s_%d.jpg" % (sid, rank))
    im.save(p, quality=90)
    return p


def nms_pick(coords_sel, logit, r, k):
    """按分数降序选块，选中即抑制周围 r 个 512 像素单元，返回选中的下标。"""
    order = np.argsort(-logit)
    blocked = set()
    picked = []
    for i in order:
        x, y = int(coords_sel[i][0]) // GRID, int(coords_sel[i][1]) // GRID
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
    ap = argparse.ArgumentParser()
    ap.add_argument("--slides", required=True, help="逗号分隔")
    ap.add_argument("--out", default="", help="输出目录名，默认 genbio_accept")
    ap.add_argument("--radius", type=int, default=3, help="扩展复核用的空间抑制半径，0 为不抑制")
    ap.add_argument("--topn", type=int, default=30, help="扩展复核每片候选数")
    ap.add_argument("--quick", type=int, default=2, help="快速浏览候选数，固定不抑制")
    args = ap.parse_args()
    sids = [s.strip() for s in args.slides.split(",") if s.strip()]
    name = args.out or "genbio_accept"
    outdir = os.path.join(ROOT, "数据", "features", name)
    probs = os.path.join(outdir, "probs")
    os.makedirs(probs, exist_ok=True)

    man = {r["slide_id"]: r for r in csv.DictReader(open(V.CSV_PATH, encoding="utf-8-sig"))}
    ms = load_models()
    cand_rows = []
    for sid in sids:
        meta = json.load(open(os.path.join(OUTD, sid + "_meta.json"), encoding="utf-8"))
        coords = np.load(os.path.join(FEAT, "coords", sid + ".npy"))
        idx, lg = score_slide(ms, sid)
        avg = lg.mean(axis=0)
        np.save(os.path.join(probs, sid + "_idx.npy"), idx)
        np.save(os.path.join(probs, sid + "_logit.npy"), avg)
        np.save(os.path.join(probs, sid + "_prob.npy"),
                (1.0 / (1.0 + np.exp(-avg.astype(np.float64)))).astype(np.float32))
        for k, seed in enumerate(T.SEEDS):
            np.save(os.path.join(probs, sid + "_s%d_logit.npy" % seed), lg[k])
        print("%s 有效块 %d logit 最高 %.2f 概率最高 %.4f" % (
            sid, len(idx), float(avg.max()), float(1 / (1 + np.exp(-avg.max())))))
        print("", flush=True)

        label = int(man[sid]["label"])
        s = V.build_slide(sid, label, probs)
        csel = coords[idx]

        def build(pick, mode):
            out = []
            for rank, j in enumerate(pick, start=1):
                lid = s["rows"][int(j)][1]
                out.append({"slide": sid, "label": label, "mode": mode, "rank": rank,
                            "x_l0": int(csel[j, 0]), "y_l0": int(csel[j, 1]),
                            "logit": round(float(avg[j]), 4),
                            "prob": round(float(1 / (1 + np.exp(-avg[j]))), 4),
                            "lesion_id": int(lid),
                            "lesion_mm2": round(float(s["lesion_area"].get(int(lid), 0.0)), 4)})
            return out

        quick = build(list(np.argsort(-avg)[:args.quick]), "quick")
        exp_ = build(nms_pick(csel, avg, args.radius, args.topn), "expanded")
        for t in quick + exp_:
            cand_rows.append(t)
        hits_q = len({t["lesion_id"] for t in quick if t["lesion_id"]})
        hits_e = len({t["lesion_id"] for t in exp_ if t["lesion_id"]})
        print("  快速 %d 候选 命中病灶 %d；扩展 %d 候选 抑制半径 %d 命中病灶 %d" % (
            len(quick), hits_q, len(exp_), args.radius, hits_e), flush=True)

        polys = V.read_polys(os.path.join(V.ANN, sid + ".xml")) if label == 1 else []
        heat = heat_panel(sid, meta, coords, idx, avg, polys, quick, exp_, outdir)
        print("  热图 %s" % heat, flush=True)
        for rank, t in enumerate(quick, start=1):
            p = jump_shot(sid, t["x_l0"], t["y_l0"], int(meta["read_l0"]), outdir, rank)
            print("  坐标回读 %s" % p, flush=True)
        for rank, t in enumerate(exp_[:2], start=1):
            p = jump_shot(sid, t["x_l0"], t["y_l0"], int(meta["read_l0"]), outdir, 10 + rank)
            print("  扩展坐标回读 %s" % p, flush=True)

    cpath = os.path.join(outdir, "candidates.csv")
    with open(cpath, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(cand_rows[0].keys()))
        w.writeheader()
        w.writerows(cand_rows)
    print("写入 %s" % cpath, flush=True)


if __name__ == "__main__":
    main()
