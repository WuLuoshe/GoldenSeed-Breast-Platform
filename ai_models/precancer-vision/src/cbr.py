"""相似病例检索（Case-Based Reasoning）——可解释性的替代方案。

思路：把图送进模型，取 [CLS] 特征向量；在已知诊断的病例库里找最相似的 K 例，
      连同它们的真实诊断一起呈现。医生看到的不是"一块红"，而是"这 5 个病人和它最像，
      其中 4 个是白斑、1 个是苔藓"。

与热力图的区别：
    热力图 = 模型内部归因，难以验证、我们实测接近随机
    相似病例 = 外部证据，可直接核对，且**可量化**（检索是否返回同类病例）

指标：top-1 / top-5 同类率（检索库为训练+验证集，查询为测试集，无重叠）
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
from predict import Predictor                     # noqa: E402

NAMES = {1: "正常", 2: "口腔白斑", 3: "扁平苔藓", 4: "黏膜下纤维化", 5: "口腔癌"}
CACHE = ROOT / "results" / "cbr_index.npz"
OUT_IMG = ROOT / "results" / "cbr_demo.jpg"
FONT = "C:/Windows/Fonts/msyh.ttc"


def font(s):
    try:
        return ImageFont.truetype(FONT, s)
    except Exception:
        return ImageFont.load_default()


def build_or_load(p, items, base, keys):
    if CACHE.exists():
        z = np.load(CACHE, allow_pickle=True)
        if list(z["keys"]) == keys:
            return z["emb"], z["labels"]
    emb, labels = [], []
    for n, it in enumerate(items, 1):
        img = Image.open(base / it["path"]).convert("RGB")
        emb.append(p.embed(img))
        labels.append(it["label"])
        if n % 300 == 0:
            print(f"  索引 {n}/{len(items)}", flush=True)
    E, L = np.array(emb), np.array(labels)
    np.savez(CACHE, emb=E, labels=L, keys=np.array(keys))
    return E, L


def main() -> int:
    p = Predictor(str(ROOT / "models/current/best.pt"), tta=False)
    o = json.loads((ROOT / "datasets/opmd/index.json").read_text(encoding="utf-8"))
    items = o["items"]
    base = ROOT / "datasets/opmd/raw/mouth_data"

    gallery_idx = o["splits"]["train"] + o["splits"]["val"]
    query_idx = o["splits"]["test"]
    gallery = [items[i] for i in gallery_idx]
    queries = [items[i] for i in query_idx]

    keys = [it["path"] for it in gallery]
    print(f"检索库 {len(gallery)} 张（train+val），查询 {len(queries)} 张（test，无重叠）")
    E, L = build_or_load(p, gallery, base, keys)
    E = E / (np.linalg.norm(E, axis=1, keepdims=True) + 1e-8)

    top1 = top5 = 0
    per_class = {}
    samples = []
    for it in queries:
        img = Image.open(base / it["path"]).convert("RGB")
        q = p.embed(img)
        q = q / (np.linalg.norm(q) + 1e-8)
        sims = E @ q
        order = np.argsort(-sims)[:5]
        same = [int(L[k]) == it["label"] for k in order]
        top1 += int(same[0])
        top5 += int(any(same))
        d = per_class.setdefault(it["label"], [0, 0, 0])
        d[0] += int(same[0]); d[1] += int(any(same)); d[2] += 1
        if len(samples) < 4:
            samples.append((it, img, [(gallery[k], float(sims[k]), int(L[k])) for k in order]))

    n = len(queries)
    print(f"\n=== 检索质量（同类率）===")
    print(f"  top-1 同类：{top1}/{n} = {top1/n*100:.1f}%")
    print(f"  top-5 同类：{top5}/{n} = {top5/n*100:.1f}%")
    print("\n逐类 top-1 / top-5：")
    for c in sorted(per_class):
        a, b, t = per_class[c]
        print(f"  {NAMES[c]:<7} {a/t*100:5.1f}% / {b/t*100:5.1f}%  (n={t})")

    (ROOT / "results" / "cbr_eval.json").write_text(json.dumps({
        "n_query": n, "gallery": len(gallery),
        "top1_same_class": top1 / n, "top5_same_class": top5 / n,
        "per_class": {NAMES[c]: {"top1": v[0] / v[2], "top5": v[1] / v[2], "n": v[2]}
                      for c, v in per_class.items()},
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    # 渲染：查询图 + top-5 检索结果
    TILE, COLS = 190, 6
    rows = len(samples)
    sheet = Image.new("RGB", (COLS * TILE, rows * (TILE + 24)), "white")
    d = ImageDraw.Draw(sheet)
    f = font(12)
    for r, (it, img, hits) in enumerate(samples):
        y = r * (TILE + 24) + 20
        q = img.copy(); q.thumbnail((TILE, TILE))
        canvas = Image.new("RGB", (TILE, TILE), "#111")
        canvas.paste(q, ((TILE - q.width) // 2, (TILE - q.height) // 2))
        sheet.paste(canvas, (0, y))
        d.rectangle([0, y, TILE - 1, y + TILE - 1], outline="#165dd8", width=3)
        d.text((4, y - 16), f"查询：{NAMES[it['label']]}", fill="#17314f", font=f)

        for k, (g, sim, glabel) in enumerate(hits):
            gi = Image.open(base / g["path"]).convert("RGB")
            gi.thumbnail((TILE, TILE))
            c2 = Image.new("RGB", (TILE, TILE), "#111")
            c2.paste(gi, ((TILE - gi.width) // 2, (TILE - gi.height) // 2))
            x = (k + 1) * TILE
            sheet.paste(c2, (x, y))
            ok = glabel == it["label"]
            d.text((x + 4, y - 16), f"{k+1}. {NAMES[glabel]} {sim:.3f}",
                   fill=(28, 124, 70) if ok else (180, 35, 53), font=f)

    sheet.save(OUT_IMG, quality=90)
    print(f"\n已保存 {OUT_IMG.relative_to(ROOT)}（左为查询，右为最相似 5 例；绿色=同类）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
