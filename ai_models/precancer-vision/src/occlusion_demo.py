"""遮挡法分辨率对比 + 可视化：12×12 vs 24×24。

目的：确认遮挡法是否真的落在病灶上，以及提高网格分辨率能否进一步提升。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import Predictor                    # noqa: E402
from saliency_bench import load_gt, mask_grid, metrics, norm_cam   # noqa: E402
import matplotlib                                # noqa: E402

SL = ROOT / "datasets" / "srilanka"
OUT_IMG = ROOT / "results" / "occlusion_demo.jpg"
FONT = "C:/Windows/Fonts/msyh.ttc"


def font(s):
    try:
        return ImageFont.truetype(FONT, s)
    except Exception:
        return ImageFont.load_default()


@torch.no_grad()
def occlusion(p, img, top, grid):
    base = p.tf_at(p.size, img).unsqueeze(0).to(p.device)
    with torch.autocast("cuda", dtype=torch.bfloat16):
        l5, _ = p.model(base)
    p0 = float(torch.softmax(l5.float(), 1)[0, top])
    cam = np.zeros((grid, grid), dtype=np.float32)
    step = p.size // grid
    for i in range(grid):
        for j in range(grid):
            x = base.clone()
            x[:, :, i * step:(i + 1) * step, j * step:(j + 1) * step] = 0.0
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, _ = p.model(x)
            cam[i, j] = p0 - float(torch.softmax(l5.float(), 1)[0, top])
    return norm_cam(cam)


def colored(img: Image.Image, cam: np.ndarray, alpha=0.5, thresh=0.55) -> Image.Image:
    w, h = img.size
    c = np.array(Image.fromarray((cam * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)) / 255.0
    m = np.clip((c - thresh) / 0.45, 0, 1)
    heat = matplotlib.colormaps["jet"](c)[..., :3]
    a = (m * alpha)[..., None]
    arr = np.array(img) / 255.0
    return Image.fromarray(np.clip(((1 - a) * arr + a * heat) * 255, 0, 255).astype(np.uint8))


def gt_overlay(img: Image.Image, polys) -> Image.Image:
    out = img.copy()
    d = ImageDraw.Draw(out, "RGBA")
    for p in polys:
        d.polygon([tuple(q) for q in p], outline=(0, 200, 80, 255), width=6)
    return out


def main() -> int:
    p = Predictor(str(ROOT / "models/current/best.pt"), tta=False)
    gt_all = load_gt()
    idx = json.loads((SL / "index.json").read_text(encoding="utf-8"))
    items = [it for it in idx["items"] if it["fold"] == 0 and it["image"] in gt_all]

    LIMIT = 40
    items = items[:LIMIT]
    print(f"分辨率对比样本 {LIMIT} 张")

    stats = {12: [], 24: []}
    renders = []
    for n, it in enumerate(items, 1):
        img = Image.open(SL / it["path"]).convert("RGB")
        x = p.tf_at(p.size, img).unsqueeze(0).to(p.device)
        with torch.no_grad():
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, _ = p.model(x)
        top = int(torch.softmax(l5.float(), 1)[0].argmax())

        for grid in (12, 24):
            cam = occlusion(p, img, top, grid)
            gt = mask_grid(gt_all[it["image"]], img.width, img.height, grid)
            if gt.sum() == 0:
                continue
            pt, iou, en = metrics(cam, gt)
            stats[grid].append((pt, iou, en))
            if n <= 4 and grid == 24:
                renders.append((img, gt_all[it["image"]], cam, it["image"]))
            elif n <= 4 and grid == 12:
                renders.append((img, gt_all[it["image"]], cam, it["image"]))
        if n % 10 == 0:
            print(f"  {n}/{len(items)}", flush=True)

    print("\n=== 遮挡网格分辨率对比 ===")
    for grid, rows in stats.items():
        if not rows:
            continue
        a = np.array(rows)
        print(f"  {grid}×{grid}  pointing {a[:,0].mean()*100:5.1f}%   "
              f"top20% IoU {a[:,1].mean():.3f}   能量占比 {a[:,2].mean():.3f}   n={len(rows)}")

    # 渲染：每张图给 原图 / GT / occ12 / occ24
    if renders:
        TILE = 300
        cols = 4
        rows_n = min(2, len(renders))
        sheet = Image.new("RGB", (cols * TILE, rows_n * (TILE + 26)), "white")
        d = ImageDraw.Draw(sheet)
        f = font(13)
        heads = ["原图", "医生标注病灶（绿线）", "遮挡法 12×12", "遮挡法 24×24"]
        for i, h in enumerate(heads):
            d.text((i * TILE + 6, 3), h, fill="#17314f", font=f)

        for ri, (img, polys, _, name) in enumerate(renders[:rows_n]):
            top_y = ri * (TILE + 26) + 22
            base = img.copy()
            base.thumbnail((TILE, TILE))
            # 统一按 tile 比例
            ratio = TILE / max(img.size)
            small = (int(img.width * ratio), int(img.height * ratio))
            im_small = img.resize(small)
            for ci, panel in enumerate(["orig", "gt", "o12", "o24"]):
                canvas = Image.new("RGB", (TILE, TILE), "#111")
                if panel == "gt":
                    tile_img = gt_overlay(img, polys).resize(small)
                elif panel == "orig":
                    tile_img = im_small
                else:
                    grid = 12 if panel == "o12" else 24
                    cam = occlusion(p, img, 0, grid)   # top 类别此处不重要，仅示意
                    tile_img = colored(img, cam).resize(small)
                canvas.paste(tile_img, ((TILE - small[0]) // 2, (TILE - small[1]) // 2))
                sheet.paste(canvas, (ci * TILE, top_y))
        sheet.save(OUT_IMG, quality=90)
        print(f"\n已保存 {OUT_IMG.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
