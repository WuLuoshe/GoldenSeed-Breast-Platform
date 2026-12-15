"""把「Normal 却被画了框」的图渲染成联图，便于快速复核。"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "lesion_sample.jpg"
LABELS = ROOT / "datasets" / "labels_all"
SPLIT = json.loads((LABELS / "_split.json").read_text(encoding="utf-8"))
IMG_DIRS = [ROOT / "datasets" / "pilot100" / "images", ROOT / "datasets" / "batch2" / "images"]
TILE = 300


def find(fname: str) -> Path | None:
    for d in IMG_DIRS:
        p = d / fname
        if p.exists():
            return p
    return None


def main() -> int:
    rows = [(f, v) for f, v in SPLIT.items()
            if v["class"] != "Normal" and v["n_box"] > 0]
    import random
    random.seed(3); random.shuffle(rows); rows = rows[:24]
    n = len(rows)
    if n == 0:
        print("没有 Normal 被画框"); return 0

    cols = 6
    r = (n + cols - 1) // cols
    sheet = Image.new("RGB", (cols * TILE, r * (TILE + 22)), "white")
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 14)
    except Exception:
        font = ImageFont.load_default()

    for i, (fname, v) in enumerate(rows):
        p = find(fname)
        if p is None:
            continue
        im = Image.open(p).convert("RGB")
        im.thumbnail((TILE, TILE))
        tile = Image.new("RGB", (TILE, TILE), "#111")
        tile.paste(im, ((TILE - im.width) // 2, (TILE - im.height) // 2))
        d = ImageDraw.Draw(tile)
        lab = LABELS / (Path(fname).stem + ".txt")
        if lab.exists():
            for line in lab.read_text(encoding="utf-8").splitlines():
                s = line.split()
                if len(s) < 5:
                    continue
                cx, cy, w, h = [float(x) for x in s[1:5]]
                x0 = (cx - w / 2) * im.width + (TILE - im.width) // 2
                y0 = (cy - h / 2) * im.height + (TILE - im.height) // 2
                x1 = (cx + w / 2) * im.width + (TILE - im.width) // 2
                y1 = (cy + h / 2) * im.height + (TILE - im.height) // 2
                d.rectangle([x0, y0, x1, y1], outline="#ff2d55", width=3)
        c, rr = i % cols, i // cols
        sheet.paste(tile, (c * TILE, rr * (TILE + 22)))
        draw.text((c * TILE + 4, rr * (TILE + 22) + TILE + 3),
                  f"{fname}  ({v['n_box']}框)", fill="black", font=font)

    sheet.save(OUT, quality=88)
    print(f"{n} 张 Normal 被画框，联图已存: {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
