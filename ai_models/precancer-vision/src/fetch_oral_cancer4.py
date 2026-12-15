"""下载并解包第 4 域：Praharshita2007/Oral-Cancer（OSCC / Normal，5,192 张）。

产出：
    datasets/oral_cancer4/raw/*.jpg     图像
    datasets/oral_cancer4/index.json    索引（image / label / domain）
"""
from __future__ import annotations

import io
import json
import os
from pathlib import Path

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "datasets" / "oral_cancer4"
RAW = OUT / "raw"
REPO = "Praharshita2007/Oral-Cancer"


def main() -> int:
    from huggingface_hub import list_repo_files, hf_hub_download
    import pyarrow.parquet as pq

    RAW.mkdir(parents=True, exist_ok=True)
    files = [f for f in list_repo_files(REPO, repo_type="dataset")
             if f.startswith("data/") and f.endswith(".parquet")]
    print(f"共 {len(files)} 个 parquet 分片")

    items, n = [], 0
    for k, f in enumerate(sorted(files), 1):
        p = hf_hub_download(REPO, f, repo_type="dataset",
                            cache_dir=str(OUT / ".cache"))
        tbl = pq.read_table(p, columns=["image", "label"])
        print(f"  分片 {k}/{len(files)}: {len(tbl)} 行", flush=True)
        for row in tbl.to_pylist():
            img = row["image"]
            name = f"oc4_{n:05d}.jpg"
            try:
                if isinstance(img, dict) and img.get("bytes"):
                    (RAW / name).write_bytes(img["bytes"])
                elif isinstance(img, dict) and img.get("path"):
                    from PIL import Image
                    Image.open(img["path"]).convert("RGB").save(RAW / name, quality=92)
                else:
                    continue
            except Exception as e:
                print(f"   跳过一行: {e}")
                continue
            items.append({"image": name, "label": int(row["label"])})
            n += 1
            if n % 500 == 0:
                print(f"    已解包 {n}", flush=True)

    from collections import Counter
    cnt = Counter(i["label"] for i in items)
    print(f"\n解包 {len(items)} 张，标签分布 {dict(cnt)}（0=OSCC, 1=Normal）")

    (OUT / "index.json").write_text(json.dumps({
        "items": items,
        "names": {"0": "OSCC", "1": "Normal"},
        "n": len(items),
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"已写入 {(OUT/'index.json').relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
