"""用人工标注的自有域数据构建 YOLO 数据集（验证域适配是否有效）。

组成：
    train = 原有外部数据（2,861 张）+ 自有训练集 70 张（Label Studio 导出）
    val   = 自有测试集 30 张（Label Studio 导出）  ← 直接衡量自有域

产出：datasets/yolo_det_ours/data.yaml
"""
from __future__ import annotations

import csv
import shutil
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
PILOT = ROOT / "datasets" / "pilot100"
LS_LABELS = PILOT / "final_labels_ls"
BASE = ROOT / "datasets" / "yolo_det"
OUT = ROOT / "datasets" / "yolo_det_ours"
LONG = 800


def main() -> int:
    if OUT.exists():
        shutil.rmtree(OUT)
    for s in ("images/train", "images/val", "labels/train", "labels/val"):
        (OUT / s).mkdir(parents=True, exist_ok=True)

    # 1) 外部数据全进 train
    for f in (BASE / "images/train").iterdir():
        shutil.copy2(f, OUT / "images/train" / f.name)
    for f in (BASE / "labels/train").iterdir():
        shutil.copy2(f, OUT / "labels/train" / f.name)
    n_base = len(list((OUT / "images/train").iterdir()))
    print(f"外部训练图 {n_base}")

    # 2) 自有数据按 split 放
    man = list(csv.DictReader((PILOT / "manifest.csv").open(encoding="utf-8-sig")))
    n_tr = n_va = 0
    for r in man:
        stem = Path(r["file"]).stem
        lab = LS_LABELS / f"{stem}.txt"
        if not lab.exists():
            continue                      # 没标的跳过
        split = "train" if r["split"] == "train" else "val"
        src = PILOT / "images" / r["file"]
        im = Image.open(src).convert("RGB")
        w0, h0 = im.size
        sc = LONG / max(w0, h0)
        name = f"our_{stem}.jpg"
        im.resize((max(1, int(w0 * sc)), max(1, int(h0 * sc))), Image.BICUBIC) \
          .save(OUT / "images" / split / name, quality=90)
        shutil.copy2(lab, OUT / "labels" / split / f"our_{stem}.txt")
        if split == "train":
            n_tr += 1
        else:
            n_va += 1

    (OUT / "data.yaml").write_text(
        f"path: {OUT.as_posix()}\ntrain: images/train\nval: images/val\nnames:\n  0: lesion\n",
        encoding="utf-8")
    print(f"自有训练图 {n_tr} / 自有验证图 {n_va}")
    print(f"训练集合计 {len(list((OUT / 'images/train').iterdir()))}")
    print(f"已写入 {OUT.relative_to(ROOT)}/data.yaml")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
