import json
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path("datasets/srilanka")

print("=" * 62)
print("① Patientwise_Data.csv")
pw = pd.read_csv(ROOT / "Patientwise_Data.csv")
print("形状:", pw.shape)
print("列名:", list(pw.columns))
print(pw.head(4).to_string(max_colwidth=18))

for c in pw.columns:
    if pw[c].dtype == object and pw[c].nunique() <= 12:
        print(f"\n  {c} 取值分布: {pw[c].value_counts(dropna=False).to_dict()}")

print("\n" + "=" * 62)
print("② Imagewise_Data.csv")
iw = pd.read_csv(ROOT / "Imagewise_Data.csv")
print("形状:", iw.shape)
print("列名:", list(iw.columns))
print(iw.head(4).to_string(max_colwidth=22))

for c in iw.columns:
    if iw[c].dtype == object and iw[c].nunique() <= 30:
        print(f"\n  {c} 分布: {iw[c].value_counts(dropna=False).to_dict()}")

print("\n" + "=" * 62)
print("③ Annotation.json（COCO）")
with open(ROOT / "Annotation.json", encoding="utf-8") as f:
    an = json.load(f)
print("顶层键:", list(an.keys()))
print("images:", len(an.get("images", [])))
print("annotations:", len(an.get("annotations", [])))
cats = an.get("categories", [])
print("categories:", [(c.get("id"), c.get("name")) for c in cats])
if an.get("images"):
    print("image 字段示例:", an["images"][0])
if an.get("annotations"):
    a0 = an["annotations"][0]
    print("annotation 字段:", list(a0.keys()))
    print("  bbox:", a0.get("bbox"), " area:", a0.get("area"),
          " iscrowd:", a0.get("iscrowd"))
    seg = a0.get("segmentation")
    print("  segmentation 类型:", type(seg).__name__,
          " 点数:", (len(seg[0]) if isinstance(seg, list) and seg and isinstance(seg[0], list) else "n/a"))

# 每张图标注数
cnt = Counter(a["image_id"] for a in an.get("annotations", []))
print("\n有标注的图片数:", len(cnt))
print("每图标注数分布:", Counter(cnt.values()))
