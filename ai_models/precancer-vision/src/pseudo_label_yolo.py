"""伪标签自训练：用现有检测器给自有 1,348 张图生成框，加入训练集后重训。

关键设计：
    只加入"检测出至少一个框"的图（正样本），**跳过全空的图**——
    否则等于教模型"我们这域都是没病灶的"，会严重伤害性能。

产出：datasets/yolo_det_pl/data.yaml（原有数据 + 伪标签自有数据）
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from PIL import Image
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "datasets" / "opmd" / "index.json"
IMG = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
BASE = ROOT / "datasets" / "yolo_det"
OUT = ROOT / "datasets" / "yolo_det_pl"
W = ROOT / "runs" / "yolo" / "lesion" / "weights" / "best.pt"
CONF = 0.15
LONG = 800


def main() -> int:
    if OUT.exists():
        shutil.rmtree(OUT)
    for s in ("images/train", "images/val", "labels/train", "labels/val"):
        (OUT / s).mkdir(parents=True, exist_ok=True)

    # 1) 复制原有数据
    for s in ("images/train", "images/val", "labels/train", "labels/val"):
        for f in (BASE / s).iterdir():
            shutil.copy2(f, OUT / s / f.name)
    n_base = len(list((OUT / "images/train").iterdir()))
    print(f"原有训练图 {n_base}")

    # 2) 伪标注自有数据
    idx = json.loads(SRC.read_text(encoding="utf-8"))
    model = YOLO(W)
    added, skipped = 0, 0
    for k, it in enumerate(idx["items"], 1):
        p = IMG / it["path"]
        try:
            im = Image.open(p).convert("RGB")
        except Exception:
            continue
        w0, h0 = im.size
        r = model.predict(str(p), imgsz=640, conf=CONF, max_det=3, verbose=False)[0]
        if r.boxes is None or len(r.boxes) == 0:
            skipped += 1
            continue
        lines = []
        for b in r.boxes:
            x0, y0, x1, y1 = [float(v) for v in b.xyxy[0].cpu().numpy()]
            cx, cy = (x0 + x1) / 2 / w0, (y0 + y1) / 2 / h0
            bw, bh = (x1 - x0) / w0, (y1 - y0) / h0
            if 0 < bw <= 1 and 0 < bh <= 1:
                lines.append(f"0 {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}")
        if not lines:
            skipped += 1
            continue
        sc = LONG / max(w0, h0)
        im.resize((max(1, int(w0 * sc)), max(1, int(h0 * sc))), Image.BICUBIC) \
          .save(OUT / "images/train" / f"pl_{k:05d}.jpg", quality=90)
        (OUT / "labels/train" / f"pl_{k:05d}.txt").write_text("\n".join(lines), encoding="utf-8")
        added += 1
        if k % 200 == 0:
            print(f"  {k}/{len(idx['items'])}  已加入 {added}", flush=True)

    (OUT / "data.yaml").write_text(
        f"path: {OUT.as_posix()}\ntrain: images/train\nval: images/val\nnames:\n  0: lesion\n",
        encoding="utf-8")
    print(f"\n伪标签加入 {added} 张，跳过（无检测）{skipped} 张")
    print(f"新训练集 {len(list((OUT / 'images/train').iterdir()))} 张")
    print(f"已写入 {OUT.relative_to(ROOT)}/data.yaml")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
