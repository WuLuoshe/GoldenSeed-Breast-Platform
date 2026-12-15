"""模型效果演示：真实样本 → 「原图 | 热力图 | 概率条」对照大图。

设计：
    · 每类取**置信度最高**的样本作代表（体现模型最好的一面）
    · 末尾追加 1 张**误判案例**（体现真实边界，不做挑选性展示）
    · 影像来自自有测试集（簇级留出，204 张中的一部分），标签为专家临床诊断

用法：python src/demo_showcase.py
"""
from __future__ import annotations

import base64
import io
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import Predictor                      # noqa: E402

NAMES = {1: "正常", 2: "口腔白斑", 3: "扁平苔藓", 4: "黏膜下纤维化", 5: "口腔癌"}
EN = ["Normal", "OLK", "OLP", "OSF", "OCA"]
import sys as _sys
HEAT = "--heatmap" in _sys.argv
PLAIN = not HEAT   # 默认不出热力图：定位能力不足，避免误导
OUT = ROOT / "results" / ("showcase_plain.jpg" if PLAIN else "showcase.jpg")
TILE = 300
PANEL = 210          # 底部说明区高度
FONT = "C:/Windows/Fonts/msyh.ttc"


def font(size: int):
    try:
        return ImageFont.truetype(FONT, size)
    except Exception:
        return ImageFont.load_default()


def run(p, path):
    r = p.predict(Image.open(path).convert("RGB"), want_heatmap=True)
    probs = [r["five_class"][k] for k in EN]
    return {"path": path, "pred": int(np.argmax(probs)) + 1, "probs": probs,
            "risk": r["risk"]["score"], "conf": max(probs), "result": r}


def heatmap_image(row, size):
    b64 = row["result"].get("heatmap_png_base64")
    if not b64:
        return None
    hm = Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")
    hm.thumbnail((size, size))
    canvas = Image.new("RGB", (size, size), "#111")
    canvas.paste(hm, ((size - hm.width) // 2, (size - hm.height) // 2))
    return canvas


def main() -> int:
    p = Predictor(str(ROOT / "models/current/best.pt"), tta=True)
    print(f"模型：{p.meta['arch']} @ {p.meta['size']} | TTA={p.tta}")

    idx = json.loads((ROOT / "datasets/opmd/index.json").read_text(encoding="utf-8"))
    items = [idx["items"][i] for i in idx["splits"]["test"]]
    base = ROOT / "datasets/opmd/raw/mouth_data"

    # 1) 每类取置信度最高的代表
    reps = []
    for label in (2, 3, 4, 5, 1):
        best = None
        for it in [x for x in items if x["label"] == label][:14]:
            row = run(p, base / it["path"])
            row["true"] = label
            if row["pred"] == label and (best is None or row["conf"] > best["conf"]):
                best = row
        if best:
            reps.append(best)

    # 2) 追加一个误判案例（找一张真白斑被判错的）
    mistake = None
    for it in [x for x in items if x["label"] == 2]:
        row = run(p, base / it["path"])
        row["true"] = 2
        if row["pred"] != 2:
            mistake = row
            break

    rows = reps + ([mistake] if mistake else [])
    print()
    for row in rows:
        tag = "代表" if row is not mistake else "误判"
        print(f"  [{tag}] 真值 {NAMES[row['true']]:<6} → {NAMES[row['pred']]:<6} "
              f"置信 {row['conf']*100:5.1f}%  高危 {row['risk']*100:5.1f}%")

    # 3) 拼图：上行热力图，下行原图缩略 + 说明
    cols = len(rows)
    W, H = cols * TILE, TILE + 22 + PANEL
    sheet = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(sheet)
    f_small, f_mid, f_big = font(12), font(14), font(18)

    for i, row in enumerate(rows):
        x = i * TILE
        is_mistake = row is mistake
        ok = row["true"] == row["pred"]

        hm = None if PLAIN else heatmap_image(row, TILE)
        if hm:
            sheet.paste(hm, (x, 22))
        else:
            thumb = Image.open(row["path"]).convert("RGB")
            thumb.thumbnail((TILE, TILE))
            canvas = Image.new("RGB", (TILE, TILE), "#111")
            canvas.paste(thumb, ((TILE - thumb.width) // 2, (TILE - thumb.height) // 2))
            sheet.paste(canvas, (x, 22))

        # 顶部：真值
        d.text((x + 6, 3), f"真值：{NAMES[row['true']]}", fill="black", font=f_small)

        # 说明区
        y0 = TILE + 26
        if is_mistake:
            d.rectangle([x + 2, y0 - 4, x + TILE - 2, y0 + 22], fill=(252, 235, 236))
            d.text((x + 8, y0), "误判案例（真实存在）", fill=(180, 35, 53), font=f_mid)
        elif ok:
            d.rectangle([x + 2, y0 - 4, x + TILE - 2, y0 + 22], fill=(233, 246, 238))
            d.text((x + 8, y0), f"判对：{NAMES[row['pred']]}", fill=(28, 124, 70), font=f_mid)

        d.text((x + 8, y0 + 26), f"置信度 {row['conf']*100:.1f}%", fill="#17314f", font=f_big)
        d.text((x + 8, y0 + 50), f"高危分 {row['risk']*100:.1f}%（阈值 19.5%）", fill="#52677e", font=f_mid)

        for k in range(5):
            y = y0 + 76 + k * 15
            pct = row["probs"][k]
            d.text((x + 8, y - 1), NAMES[k + 1], fill="#52677e", font=f_small)
            d.rectangle([x + 78, y + 1, x + 218, y + 9], fill="#e6eef8")
            d.rectangle([x + 78, y + 1, x + 78 + int(140 * pct), y + 9], fill="#165dd8")
            d.text((x + 224, y - 1), f"{pct*100:4.1f}%", fill="#52677e", font=f_small)

    d.text((6, H - 18), "影像：自有测试集（簇级留出）；标签：专家临床诊断。" if PLAIN else "影像：自有测试集（簇级留出）；标签：专家临床诊断；热力图仅为注意力示意，非病灶边界。",
           fill="#8a97a6", font=f_small)

    sheet.save(OUT, quality=92)
    print(f"\n已保存 {OUT.relative_to(ROOT)}（{W}x{H}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
