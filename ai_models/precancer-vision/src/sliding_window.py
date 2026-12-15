"""滑窗分类定位：把图切成重叠小块，逐块分类，得到"每块像不像癌前"的热图。

与 CAM 的区别：
    CAM 问的是"分类器做整体决策时注意力落在哪里"（归因，间接）
    滑窗问的是"这块区域单独拿出来看，像不像癌前"（直接，可解释）

高价值：每块的数值是模型对一个真实局部图像的判断，语义清楚。
代价：需要 N 次前向（7×7=49 次），延迟约 0.6 秒。

用法：python src/sliding_window.py --limit 40
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont
import matplotlib

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import Predictor                                  # noqa: E402
from saliency_bench import load_gt, mask_grid, metrics, norm_cam   # noqa: E402

SL = ROOT / "datasets" / "srilanka"
OUT_IMG = ROOT / "results" / "sliding_window.jpg"
HIGH = [1, 3, 4]          # OLK / OSF / OCA 的索引
FONT = "C:/Windows/Fonts/msyh.ttc"


def font(s):
    try:
        return ImageFont.truetype(FONT, s)
    except Exception:
        return ImageFont.load_default()


@torch.no_grad()
def window_map(p, img: Image.Image, grid: int = 7, overlap: float = 1.8) -> np.ndarray:
    """返回 grid×grid 的「该块像癌前的概率」图。"""
    W, H = img.size
    cell_w, cell_h = W / grid, H / grid
    win_w, win_h = cell_w * overlap, cell_h * overlap
    out = np.zeros((grid, grid), dtype=np.float32)
    batch, coords = [], []

    for i in range(grid):
        for j in range(grid):
            cx = (j + 0.5) * cell_w
            cy = (i + 0.5) * cell_h
            x0 = max(0, int(cx - win_w / 2)); y0 = max(0, int(cy - win_h / 2))
            x1 = min(W, int(cx + win_w / 2)); y1 = min(H, int(cy + win_h / 2))
            if x1 - x0 < 32 or y1 - y0 < 32:
                coords.append((i, j, None))
                continue
            crop = img.crop((x0, y0, x1, y1))
            batch.append(p.tf_at(p.size, crop))
            coords.append((i, j, len(batch) - 1))
            if len(batch) == 32:
                x = torch.stack(batch).to(p.device)
                with torch.autocast("cuda", dtype=torch.bfloat16):
                    l5, _ = p.model(x)
                pr = torch.softmax(l5.float(), 1).cpu().numpy()
                for (ii, jj, k) in coords:
                    if k is not None:
                        out[ii, jj] = float(pr[k][HIGH].sum())
                batch, coords = [], []
    if batch:
        x = torch.stack(batch).to(p.device)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            l5, _ = p.model(x)
        pr = torch.softmax(l5.float(), 1).cpu().numpy()
        for (ii, jj, k) in coords:
            if k is not None:
                out[ii, jj] = float(pr[k][HIGH].sum())
    return norm_cam(out)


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
    for p_ in polys:
        d.polygon([tuple(q) for q in p_], outline=(0, 220, 90, 255), width=max(3, img.width // 300))
    return out


def main() -> int:
    limit = 40
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])

    p = Predictor(str(ROOT / "models/current/best.pt"), tta=False)
    gt_all = load_gt()
    idx = json.loads((SL / "index.json").read_text(encoding="utf-8"))
    items = [it for it in idx["items"] if it["fold"] == 0 and it["image"] in gt_all][:limit]

    rows, samples = [], []
    for n, it in enumerate(items, 1):
        img = Image.open(SL / it["path"]).convert("RGB")
        cam = window_map(p, img, grid=7)
        gt = mask_grid(gt_all[it["image"]], img.width, img.height, 7)
        if gt.sum() == 0:
            continue
        pt, iou, en = metrics(cam, gt)
        rows.append((pt, iou, en))
        if len(samples) < 4:
            samples.append((img, gt_all[it["image"]], cam))
        if n % 10 == 0:
            print(f"  {n}/{len(items)}", flush=True)

    a = np.array(rows)
    print("\n=== 滑窗分类定位（7×7，重叠 1.8×） ===")
    print(f"  pointing {a[:,0].mean()*100:5.1f}%   top20% IoU {a[:,1].mean():.3f}   "
          f"能量占比 {a[:,2].mean():.3f}   n={len(rows)}")
    print("\n对照（同一批数据、同一评估）：")
    print("  Grad-CAM  17.3% / 0.083 / 0.141")
    print("  遮挡法24  47.5% / 0.134 / 0.258")

    TILE = 320
    cols = 3
    sheet = Image.new("RGB", (cols * TILE, len(samples) * (TILE + 26)), "white")
    d = ImageDraw.Draw(sheet)
    f = font(13)
    heads = ["原图", "医生标注（绿线）", "滑窗：每块像癌前的概率"]
    for i, h in enumerate(heads):
        d.text((i * TILE + 6, 3), h, fill="#17314f", font=f)

    for ri, (img, polys, cam) in enumerate(samples):
        y0 = ri * (TILE + 26) + 22
        ratio = TILE / max(img.size)
        small = (max(1, int(img.width * ratio)), max(1, int(img.height * ratio)))
        for ci, panel in enumerate(["orig", "gt", "map"]):
            canvas = Image.new("RGB", (TILE, TILE), "#111")
            if panel == "orig":
                t = img.resize(small)
            elif panel == "gt":
                t = gt_overlay(img, polys).resize(small)
            else:
                t = colored(img, cam).resize(small)
            canvas.paste(t, ((TILE - small[0]) // 2, (TILE - small[1]) // 2))
            sheet.paste(canvas, (ci * TILE, y0))
    sheet.save(OUT_IMG, quality=90)
    print(f"\n已保存 {OUT_IMG.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
