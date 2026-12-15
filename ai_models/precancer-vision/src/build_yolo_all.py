"""用全部人工标注构建训练集（Normal 图上的误框作废，转为负样本）。

train = 外部 2,861 + 人工标注 train 部分
val   = 人工标注 test 部分（自有域留出）

产出：datasets/yolo_det_all/data.yaml
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
LABELS = ROOT / "datasets" / "labels_all"
SPLIT = json.loads((LABELS / "_split.json").read_text(encoding="utf-8"))
BASE = ROOT / "datasets" / "yolo_det"
OUT = ROOT / "datasets" / "yolo_det_all"
IMG_DIRS = [ROOT / "datasets" / "pilot100" / "images", ROOT / "datasets" / "batch2" / "images"]
LONG = 800


def find_img(fname: str) -> Path | None:
    for d in IMG_DIRS:
        p = d / fname
        if p.exists():
            return p
    return None


def main() -> int:
    if OUT.exists():
        shutil.rmtree(OUT)
    for s in ("images/train", "images/val", "labels/train", "labels/val"):
        (OUT / s).mkdir(parents=True, exist_ok=True)

    for f in (BASE / "images/train").iterdir():
        shutil.copy2(f, OUT / "images/train" / f.name)
    for f in (BASE / "labels/train").iterdir():
        shutil.copy2(f, OUT / "labels/train" / f.name)
    print(f"外部训练图 {len(list((OUT / 'images/train').iterdir()))}")

    n_tr = n_va = dropped = 0
    for fname, info in SPLIT.items():
        src = find_img(fname)
        if src is None:
            continue
        split = "train" if info["split"] == "train" else "val"
        lab = LABELS / (Path(fname).stem + ".txt")
        lines = []
        if lab.exists():
            lines = [ln for ln in lab.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if info["class"] == "Normal" and lines:
            dropped += len(lines)
            lines = []                       # 正常图的框作废

        im = Image.open(src).convert("RGB")
        w0, h0 = im.size
        sc = LONG / max(w0, h0)
        name = f"an_{Path(fname).stem}.jpg"
        im.resize((max(1, int(w0 * sc)), max(1, int(h0 * sc))), Image.BICUBIC) \
          .save(OUT / "images" / split / name, quality=90)
        (OUT / "labels" / split / f"an_{Path(fname).stem}.txt").write_text(
            "\n".join(lines), encoding="utf-8")
        if split == "train":
            n_tr += 1
        else:
            n_va += 1

    (OUT / "data.yaml").write_text(
        f"path: {OUT.as_posix()}\ntrain: images/train\nval: images/val\nnames:\n  0: lesion\n",
        encoding="utf-8")
    print(f"人工标注：train {n_tr} / val {n_va}")
    print(f"作废的 Normal 误框 {dropped} 个 → 这 {dropped} 个位置变为负样本")
    print(f"训练集合计 {len(list((OUT / 'images/train').iterdir()))}")
    print(f"已写入 {OUT.relative_to(ROOT)}/data.yaml")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
