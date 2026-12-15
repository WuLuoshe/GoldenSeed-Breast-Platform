"""准备第二批待标注图像（200 张），与第一批簇不重叠。

输出：
    datasets/batch2/images/       200 张图（用第二个静态服务 8091 提供）
    datasets/batch2/draft_labels/ 用最新检测器（ours2）生成的预标注
    datasets/batch2/manifest.csv  清单
"""
from __future__ import annotations

import csv
import json
import random
import shutil
from collections import defaultdict
from pathlib import Path

from PIL import Image
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent.parent
IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
PILOT = ROOT / "datasets" / "pilot100"
OUT = ROOT / "datasets" / "batch2"
W = ROOT / "runs" / "yolo" / "ours2" / "weights" / "best.pt"

NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
PLAN = {1: 30, 2: 45, 3: 40, 4: 55, 5: 30}      # 合计 200


def main() -> int:
    random.seed(77)
    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, clusters = idx["items"], idx["cluster"]

    used = {int(r["cluster"]) for r in csv.DictReader((PILOT / "manifest.csv").open(encoding="utf-8-sig"))}
    print(f"第一批已用簇 {len(used)} 个")

    by_cls = defaultdict(list)
    for i, it in enumerate(items):
        if clusters[i] in used:
            continue
        by_cls[it["label"]].append(i)

    picked = []
    for cls, k in PLAN.items():
        cand = by_cls[cls][:]
        random.shuffle(cand)
        seen, take = set(), []
        for i in cand:
            c = clusters[i]
            if c in seen:
                continue
            seen.add(c)
            take.append(i)
            if len(take) >= k:
                break
        picked.extend(take)
        print(f"  {NAMES[cls]}: {len(take)} 张（要求 {k}）")

    (OUT / "images").mkdir(parents=True, exist_ok=True)
    (OUT / "draft_labels").mkdir(parents=True, exist_ok=True)

    model = YOLO(W)
    rows, nbox = [], 0
    for k, i in enumerate(sorted(picked), 1):
        it = items[i]
        src = IMG / it["path"]
        name = Path(it["path"]).with_suffix("").as_posix().replace("/", "_") + ".jpg"
        dst = OUT / "images" / name
        shutil.copy2(src, dst)
        Wd, Hd = Image.open(dst).size
        lines = []
        try:
            r = model.predict(str(dst), imgsz=640, conf=0.15, max_det=3, verbose=False)[0]
            for b in r.boxes:
                x0, y0, x1, y1 = [float(v) for v in b.xyxy[0].cpu().numpy()]
                cx, cy = (x0 + x1) / 2 / Wd, (y0 + y1) / 2 / Hd
                bw, bh = (x1 - x0) / Wd, (y1 - y0) / Hd
                if 0 < bw <= 1 and 0 < bh <= 1:
                    lines.append(f"0 {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}")
        except Exception:
            pass
        (OUT / "draft_labels" / (Path(name).stem + ".txt")).write_text("\n".join(lines),
                                                                       encoding="utf-8")
        nbox += len(lines)
        rows.append({"file": name, "class": NAMES[it["label"]], "cluster": clusters[i],
                     "draft_boxes": len(lines), "width": Wd, "height": Hd})
        if k % 50 == 0:
            print(f"  预标注 {k}/{len(picked)}", flush=True)

    with open(OUT / "manifest.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)

    has = sum(1 for r in rows if r["draft_boxes"] > 0)
    print(f"\n共 {len(rows)} 张，预标注 {nbox} 个框（{has} 张有框）")
    print(f"已写入 {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
