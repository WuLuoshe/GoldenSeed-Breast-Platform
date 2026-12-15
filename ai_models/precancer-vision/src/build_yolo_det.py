"""构建 YOLO 病灶检测数据集（把已有框/掩膜转成 YOLO 格式）。

正样本：
    斯里兰卡 1,495 张（COCO category 1 = Lesion，直接用 bbox）
    SMART-OM 145 张（VIA 多边形 → bbox，只取 OPMD + 口腔癌）
负样本（空标签）：
    自有 Normal 286 / 斯里兰卡 Healthy 728 / SMART Normal 抽样 800

图像统一缩放到长边 800，避免每次读 4608px 原图。
划分：斯里兰卡按患者 fold0 留出；SMART 按患者 20% 留出；自有 Normal 全进训练。

产出：datasets/yolo_det/{images,labels}/{train,val} + data.yaml
"""
from __future__ import annotations

import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SL = ROOT / "datasets" / "srilanka"
SMART = ROOT / "datasets" / "smart_om" / "raw" / "SMART-OM"
OURS = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
OUT = ROOT / "datasets" / "yolo_det"
LONG = 800
N_SMART_NEG = 800


def main() -> int:
    random.seed(42)
    for sub in ("images/train", "images/val", "labels/train", "labels/val"):
        (OUT / sub).mkdir(parents=True, exist_ok=True)

    samples = []          # (src_path, boxes[[x,y,w,h]], split)

    # ---------- 斯里兰卡 ----------
    idx = json.loads((SL / "index.json").read_text(encoding="utf-8"))
    fold_of = {it["image"]: it["fold"] for it in idx["items"]}
    cls_of = {it["image"]: it["class"] for it in idx["items"]}
    an = json.loads((SL / "Annotation.json").read_text(encoding="utf-8"))
    id2name = {im["id"]: Path(im["file_name"]).stem for im in an["images"]}
    boxes: dict[str, list] = defaultdict(list)
    for a in an["annotations"]:
        if a["category_id"] != 1:              # 只要病灶
            continue
        fn = id2name[a["image_id"]]
        x, y, w, h = a["bbox"]
        if w > 2 and h > 2:
            boxes[fn].append([x, y, w, h])

    n_sl_pos = 0
    for name, bx in boxes.items():
        p = SL / "Images" / f"{name}.jpg"
        if not p.exists() or name == "N-260-01":
            continue
        split = "val" if fold_of.get(name, 0) == 0 else "train"
        samples.append((p, bx, split))
        n_sl_pos += 1

    sl_neg = 0
    for name, c in cls_of.items():
        if c == 1 and name not in boxes and name != "N-260-01":
            p = SL / "Images" / f"{name}.jpg"
            if p.exists():
                split = "val" if fold_of.get(name, 0) == 0 else "train"
                samples.append((p, [], split))
                sl_neg += 1

    # ---------- SMART ----------
    smart_pos = 0
    for cls_dir in ("03. OPMD", "04. Oral Cancer"):
        d = SMART / cls_dir / "04. Lesion annotation"
        if not d.exists():
            continue
        for jf in d.rglob("*.json"):
            try:
                j = json.loads(jf.read_text(encoding="utf-8"))
            except Exception:
                continue
            for _, v in j.get("_via_img_metadata", {}).items():
                fn = v.get("filename", "")
                bx = []
                for r in v.get("regions", []):
                    sa = r.get("shape_attributes", {})
                    if sa.get("name") != "polygon":
                        continue
                    xs, ys = sa.get("all_points_x", []), sa.get("all_points_y", [])
                    if len(xs) >= 3:
                        bx.append([min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)])
                if not bx:
                    continue
                cand = list((SMART / cls_dir / "01. Unannotated").rglob(fn))
                if not cand:
                    continue
                pid = fn.split("_")[0]
                split = "val" if (hash(pid) % 5 == 0) else "train"
                samples.append((cand[0], bx, split))
                smart_pos += 1

    smart_neg = 0
    nrm = [p for p in (SMART / "01. Normal" / "01. Unannotated").rglob("*")
           if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}]
    random.shuffle(nrm)
    for p in nrm[:N_SMART_NEG]:
        pid = p.stem.split("_")[0]
        split = "val" if (hash(pid) % 5 == 0) else "train"
        samples.append((p, [], split))
        smart_neg += 1

    # ---------- 自有正常 ----------
    ours_neg = 0
    for p in (OURS / "Normal").iterdir():
        if p.is_file():
            samples.append((p, [], "train"))
            ours_neg += 1

    print(f"正样本：斯里兰卡 {n_sl_pos} / SMART {smart_pos}")
    print(f"负样本：斯里兰卡健康 {sl_neg} / SMART {smart_neg} / 自有正常 {ours_neg}")
    print(f"合计 {len(samples)}")

    # ---------- 写盘（缩放 + 标签） ----------
    cnt = Counter()
    for i, (src, bx, split) in enumerate(samples):
        try:
            im = Image.open(src).convert("RGB")
        except Exception:
            continue
        w0, h0 = im.size
        scale = LONG / max(w0, h0)
        nw, nh = max(1, int(w0 * scale)), max(1, int(h0 * scale))
        im = im.resize((nw, nh), Image.BICUBIC)
        name = f"{split}_{i:05d}.jpg"
        im.save(OUT / "images" / split / name, quality=90)

        lines = []
        for x, y, bw, bh in bx:
            cx = (x + bw / 2) / w0
            cy = (y + bh / 2) / h0
            nwz = bw / w0
            nhz = bh / h0
            if 0 < nwz <= 1 and 0 < nhz <= 1:
                lines.append(f"0 {cx:.6f} {cy:.6f} {nwz:.6f} {nhz:.6f}")
        (OUT / "labels" / split / f"{name[:-4]}.txt").write_text("\n".join(lines), encoding="utf-8")
        cnt[split] += 1
        if (i + 1) % 500 == 0:
            print(f"  已处理 {i+1}", flush=True)

    (OUT / "data.yaml").write_text(
        f"path: {OUT.as_posix()}\ntrain: images/train\nval: images/val\n"
        f"names:\n  0: lesion\n", encoding="utf-8")
    print(f"\n写盘完成：train {cnt['train']} / val {cnt['val']}")
    print(f"已写入 {OUT.relative_to(ROOT)}/data.yaml")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
