"""Grad-CAM 定性审计：模型到底在看哪儿？

做三件事：
1. 在**验证集**上抽样（每类 N 张 + 若干判错的样本）
2. 生成 原图 | 热力图 对比图
3. 算三个量化指标，判断热力图是"聚焦病灶"还是"乱看"

指标含义：
- peak_ratio  : 前 1% 像素占了多少热力图权重。越大越聚焦（>0.25 算好）
- border_mass : 落在图像外圈 10% 边框上的权重占比。越大说明越可能在看边缘/背景
- entropy     : 归一化熵，越接近 1 越散（像噪声）

用法：
    .venv-01\\Scripts\\python.exe src\\gradcam_audit.py --ckpt runs/01/.../best.pt --per-class 5
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch
import timm
from PIL import Image
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from predict import DualHead                    # noqa: E402
from gradcam import ViTGradCAM, overlay, side_by_side   # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG_ROOT = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}


def cam_stats(cam: np.ndarray) -> dict:
    """量化热力图是"聚焦"还是"弥散"。

    - peak10      : 前 10% 像素占的权重（均匀分布时应≈0.10，越大越聚焦）
    - peak1       : 前 1% 像素占的权重（均匀时应≈0.01）
    - border_mass : 外圈 10% 边框上的权重（均匀时应≈0.36，远低于此说明偏中心）
    - entropy     : 归一化熵（除以 log(像素总数)），1.0 = 完全均匀
    - centroid_off: 热力图质心到图像中心的距离（0=正中，1=到边角）
    """
    cam = cam.astype(np.float64)
    s = cam.sum()
    if s <= 1e-9:
        return {"peak10": 0.0, "peak1": 0.0, "border_mass": 0.0,
                "entropy": 1.0, "centroid_off": 0.0}
    p = cam / s
    flat = np.sort(p.ravel())[::-1]
    k10 = max(1, int(flat.size * 0.10))
    k1 = max(1, int(flat.size * 0.01))
    peak10 = float(flat[:k10].sum())
    peak1 = float(flat[:k1].sum())

    h, w = cam.shape
    m = int(round(min(h, w) * 0.10))
    mask = np.ones_like(cam)
    mask[m:h - m, m:w - m] = 0.0
    border = float((p * mask).sum())

    q = p[p > 0]
    ent = float(-(q * np.log(q)).sum() / np.log(p.size))

    ys, xs = np.mgrid[0:h, 0:w]
    cy = float((p * ys).sum() / h)
    cx = float((p * xs).sum() / w)
    off = float(np.hypot(cy - 0.5, cx - 0.5) / np.hypot(0.5, 0.5))

    return {"peak10": peak10, "peak1": peak1, "border_mass": border,
            "entropy": ent, "centroid_off": off}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--per-class", type=int, default=5)
    ap.add_argument("--n-errors", type=int, default=6)
    ap.add_argument("--out", default="results/gradcam_audit")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    rng = np.random.default_rng(args.seed)
    ckpt = torch.load(args.ckpt, map_location="cpu", weights_only=False)
    arch, size = ckpt["arch"], ckpt.get("size", 384)
    mean, std = ckpt.get("mean"), ckpt.get("std")
    device = "cuda" if torch.cuda.is_available() else "cpu"

    bb = timm.create_model(arch, pretrained=False, num_classes=0, dynamic_img_size=True)
    model = DualHead(bb, bb.num_features)
    model.load_state_dict(ckpt["state_dict"])
    model.to(device).eval()
    tf = T.Compose([T.Resize((size, size)), T.ToTensor(), T.Normalize(mean, std)])

    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]
    val = splits["val"]

    # ---- 先跑一遍验证集，找出判错的样本 ----
    print("跑验证集，定位判错样本 ...")
    probs, preds = [], []
    with torch.no_grad():
        for st in range(0, len(val), 32):
            batch = val[st:st + 32]
            xs = torch.stack([tf(Image.open(IMG_ROOT / items[i]["path"]).convert("RGB"))
                              for i in batch]).to(device)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, _ = model(xs)
            p = torch.softmax(l5.float(), 1).cpu().numpy()
            probs.append(p)
            preds.extend(p.argmax(1) + 1)
    probs = np.vstack(probs)
    errors = [val[k] for k, (pr, i) in enumerate(zip(preds, val))
              if pr != items[i]["label"]]
    print(f"验证集 {len(val)} 张，判错 {len(errors)} 张")

    # ---- 抽样 ----
    picks: list[int] = []
    for c in range(1, 6):
        pool = [i for i in val if items[i]["label"] == c]
        take = rng.choice(pool, size=min(args.per_class, len(pool)), replace=False)
        picks.extend(int(x) for x in take)
    if errors:
        take = rng.choice(errors, size=min(args.n_errors, len(errors)), replace=False)
        picks.extend(int(x) for x in take)
    picks = sorted(set(picks))

    out_dir = ROOT / args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    cam_tool = ViTGradCAM(model)
    rows = []
    print(f"\n生成热力图：{len(picks)} 张")
    for n, i in enumerate(picks, 1):
        it = items[i]
        img = Image.open(IMG_ROOT / it["path"]).convert("RGB")
        x = tf(img).unsqueeze(0).to(device).float()
        with torch.enable_grad():
            cam = cam_tool(x, class_idx=None)

        st = cam_stats(cam)
        rgb = np.asarray(img.resize((size, size)))
        vis = overlay(rgb, cam)

        k = val.index(i)
        pred = int(preds[k])
        true = it["label"]
        tag = "OK" if pred == true else "ERR"
        name = f"{n:02d}_{NAMES[true]}_pred{NAMES[pred]}_{tag}"
        Image.fromarray(side_by_side(rgb, vis)).save(out_dir / f"{name}.png")

        rows.append({
            "file": it["path"], "true": NAMES[true], "pred": NAMES[pred],
            "correct": pred == true, "conf": float(probs[k].max()),
            **{k2: round(v, 4) for k2, v in st.items()},
        })
        print(f"  [{n:>2}/{len(picks)}] {NAMES[true]:<7} → {NAMES[pred]:<7} {tag}"
              f"  peak10={st['peak10']:.2f}  border={st['border_mass']:.2f}"
              f"  ent={st['entropy']:.2f}")

    cam_tool.remove()

    p10 = np.array([r["peak10"] for r in rows])
    b = np.array([r["border_mass"] for r in rows])
    e = np.array([r["entropy"] for r in rows])
    off = np.array([r["centroid_off"] for r in rows])
    summary = {
        "n": len(rows),
        "peak10_mean": round(float(p10.mean()), 4),
        "peak10_min": round(float(p10.min()), 4),
        "border_mass_mean": round(float(b.mean()), 4),
        "entropy_mean": round(float(e.mean()), 4),
        "centroid_off_mean": round(float(off.mean()), 4),
        "n_uniform_like": int((p10 < 0.20).sum()),   # 接近均匀分布（0.10）算"没聚焦"
        "rows": rows,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2),
                                          encoding="utf-8")

    print("\n" + "=" * 56)
    print("审计汇总")
    print(f"  样本数            = {len(rows)}")
    print(f"  peak10 均值       = {p10.mean():.3f}    (均匀分布=0.10，越大越聚焦)")
    print(f"  border_mass 均值  = {b.mean():.3f}    (均匀分布=0.36，越低越偏中心)")
    print(f"  entropy 均值      = {e.mean():.3f}    (1.0=完全均匀/像噪声)")
    print(f"  质心偏移 均值     = {off.mean():.3f}    (0=正中)")
    print(f"  疑似未聚焦样本    = {(p10 < 0.20).sum()} / {len(rows)}")
    print("=" * 56)
    print(f"\n对比图已存到：{out_dir.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
