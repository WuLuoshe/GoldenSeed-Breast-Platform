"""把试点集打包成 MaskFlow 可导入的 YOLO 数据集 zip。

产出：datasets/pilot100_for_maskflow.zip
结构：
    data.yaml
    images/train/*.jpg   images/val/*.jpg
    labels/train/*.txt   labels/val/*.txt   （AI 预标注草稿）
"""
from __future__ import annotations

import csv
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PILOT = ROOT / "datasets" / "pilot100"
STAGE = ROOT / "datasets" / "_pilot_zip"
OUTZIP = ROOT / "datasets" / "pilot100_for_maskflow.zip"


def main() -> int:
    if STAGE.exists():
        shutil.rmtree(STAGE)
    for sub in ("images/train", "images/val", "labels/train", "labels/val"):
        (STAGE / sub).mkdir(parents=True, exist_ok=True)

    rows = list(csv.DictReader((PILOT / "manifest.csv").open(encoding="utf-8-sig")))
    n = {"train": 0, "val": 0, "lab": 0}
    for r in rows:
        split = "train" if r["split"] == "train" else "val"
        src_img = PILOT / "images" / r["file"]
        if not src_img.exists():
            continue
        shutil.copy2(src_img, STAGE / "images" / split / r["file"])
        n[split] += 1
        lab = PILOT / "draft_labels" / (Path(r["file"]).stem + ".txt")
        dst_lab = STAGE / "labels" / split / (Path(r["file"]).stem + ".txt")
        if lab.exists() and lab.stat().st_size > 0:
            shutil.copy2(lab, dst_lab)
            n["lab"] += 1
        else:
            dst_lab.write_text("", encoding="utf-8")

    (STAGE / "data.yaml").write_text(
        "path: .\ntrain: images/train\nval: images/val\nnames:\n  0: lesion\n",
        encoding="utf-8")
    (STAGE / "README.txt").write_text(
        "MaskFlow 导入用：YOLO 检测格式。\n"
        "labels/ 里是 AI 预标注草稿，多数为空，需要人工补画。\n"
        "类别只有一个：lesion。\n", encoding="utf-8")

    if OUTZIP.exists():
        OUTZIP.unlink()
    with zipfile.ZipFile(OUTZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for p in STAGE.rglob("*"):
            if p.is_file():
                z.write(p, p.relative_to(STAGE).as_posix())
    shutil.rmtree(STAGE)

    print(f"train {n['train']} / val {n['val']}，带预标注框的 {n['lab']} 张")
    print(f"已生成 {OUTZIP.relative_to(ROOT)}  ({OUTZIP.stat().st_size/1024/1024:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
