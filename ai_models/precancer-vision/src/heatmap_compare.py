"""热力图显示对照：现有参数 vs 收紧参数，同一批图并排。

目的：确认"像乱标"是显示参数问题，还是模型定位能力问题。
      收紧只改显示（不改模型、不改 CAM 计算），因此不影响任何指标。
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
from predict import Predictor                      # noqa: E402
from gradcam import ViTGradCAM                     # noqa: E402

NAMES = {1: "正常", 2: "口腔白斑", 3: "扁平苔藓", 4: "黏膜下纤维化", 5: "口腔癌"}
EN = ["Normal", "OLK", "OLP", "OSF", "OCA"]
OUT = ROOT / "results" / "heatmap_compare.jpg"
TILE = 300
FONT = "C:/Windows/Fonts/msyh.ttc"


def font(s):
    try:
        return ImageFont.truetype(FONT, s)
    except Exception:
        return ImageFont.load_default()


def overlay_custom(img_rgb: np.ndarray, cam: np.ndarray, alpha: float,
                   gamma: float, thresh: float, stretch: float, do_sqrt: bool):
    import matplotlib
    h, w = img_rgb.shape[:2]
    cam = np.array(torch.nn.functional.interpolate(
        torch.from_numpy(cam)[None, None].float(), size=(h, w),
        mode="bilinear", align_corners=False)[0, 0])
    cam = np.clip(cam, 0, 1)
    p = float(np.percentile(cam, stretch))
    if p > 1e-6:
        cam = np.clip(cam / p, 0, 1)
    cam = cam ** gamma
    mask = np.clip((cam - thresh) / max(1e-6, 1.0 - thresh), 0, 1)
    if do_sqrt:
        mask = np.sqrt(mask)
    heat = matplotlib.colormaps["jet"](cam)[..., :3]
    a = (mask * alpha)[..., None]
    return np.clip(((img_rgb / 255.0) * (1 - a) + heat * a) * 255, 0, 255).astype(np.uint8)


def tile_of(arr, size=TILE):
    im = Image.fromarray(arr).convert("RGB")
    im.thumbnail((size, size))
    canvas = Image.new("RGB", (size, size), "#111")
    canvas.paste(im, ((size - im.width) // 2, (size - im.height) // 2))
    return canvas


def main() -> int:
    p = Predictor(str(ROOT / "models/current/best.pt"), tta=False)
    cam_tool = ViTGradCAM(p.model)

    idx = json.loads((ROOT / "datasets/opmd/index.json").read_text(encoding="utf-8"))
    items = [idx["items"][i] for i in idx["splits"]["test"]]
    base = ROOT / "datasets/opmd/raw/mouth_data"

    picks = []
    for label in (2, 3, 4, 5, 1):
        for it in [x for x in items if x["label"] == label][:4]:
            picks.append((label, base / it["path"]))
            if len([x for x in picks if x[0] == label]) >= 1:
                break

    cols = len(picks)
    W, H = cols * TILE, TILE * 3 + 24 + 3 * 22
    sheet = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(sheet)
    f = font(13)

    heads = ["原图", "当前参数（thresh .25 / p95 / √）", "收紧后（thresh .65 / p99 / γ2.5）"]
    for i, h in enumerate(heads):
        d.text((6, 4 + i * 22), h, fill="#17314f", font=f)

    for ci, (label, path) in enumerate(picks):
        img = Image.open(path).convert("RGB")
        x = ci * TILE

        # 1 原图
        sheet.paste(tile_of(np.array(img)), (x, 24))

        # 推理 + CAM
        with torch.no_grad():
            xin = p.tf_at(p.size, img).unsqueeze(0).to(p.device)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, _ = p.model(xin)
            top = int(torch.softmax(l5.float(), 1)[0].argmax())
        with torch.enable_grad():
            cam = cam_tool(xin.clone().float(), class_idx=top)
        rgb = np.array(img.resize((TILE, TILE)))

        cur = overlay_custom(rgb, cam, alpha=0.55, gamma=1.1, thresh=0.25,
                             stretch=95, do_sqrt=True)
        tight = overlay_custom(rgb, cam, alpha=0.45, gamma=2.5, thresh=0.65,
                               stretch=99, do_sqrt=False)
        sheet.paste(tile_of(cur), (x, 24 + TILE + 22))
        sheet.paste(tile_of(tight), (x, 24 + 2 * (TILE + 22)))
        d.text((x + 4, 24 + 3 * (TILE + 22) - 20), f"真值 {NAMES[label]}",
               fill="black", font=f)

    cam_tool.remove()
    sheet.save(OUT, quality=92)
    print(f"已保存 {OUT.relative_to(ROOT)}（{W}x{H}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
