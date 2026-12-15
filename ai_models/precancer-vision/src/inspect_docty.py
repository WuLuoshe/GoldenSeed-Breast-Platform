import io
from pathlib import Path

import pandas as pd
from PIL import Image

df = pd.read_parquet("datasets/docty/test.parquet")
print("形状:", df.shape, "列:", list(df.columns))
print("标签分布:", df["label"].value_counts().to_dict())

out = Path("results/_docty")
out.mkdir(parents=True, exist_ok=True)
for i in range(6):
    row = df.iloc[i]
    img = row["image"]
    b = img.get("bytes") if isinstance(img, dict) else None
    im = Image.open(io.BytesIO(b)) if b else img
    print(f"#{i} label={row['label']} size={im.size} mode={im.mode}")
    im.convert("RGB").save(out / f"sample_{i}.jpg", quality=92)

# 统计尺寸
sizes = []
for i in range(len(df)):
    img = df.iloc[i]["image"]
    b = img.get("bytes") if isinstance(img, dict) else None
    if b:
        im = Image.open(io.BytesIO(b))
        sizes.append(im.size)
import numpy as np
w = np.array([s[0] for s in sizes]); h = np.array([s[1] for s in sizes])
print(f"尺寸：宽 {w.min()}-{w.max()} 中位 {int(np.median(w))}；高 {h.min()}-{h.max()} 中位 {int(np.median(h))}")
print(f"长宽比中位 {np.median(w/h):.3f}")
