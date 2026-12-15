"""导出 Label Studio 全部标注（第一批 + 第二批），并做质量检查。

产出：
    datasets/labels_all/<stem>.txt      YOLO 标签
    datasets/labels_all/_split.json     每张图的 batch / class / split
"""
from __future__ import annotations

import csv
import json
import os
from pathlib import Path

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "label_studio.core.settings.label_studio")

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "datasets" / "labels_all"
PROJ_ID = 2
BATCHES = {
    "batch1": ROOT / "datasets" / "pilot100" / "manifest.csv",
    "batch2": ROOT / "datasets" / "batch2" / "manifest.csv",
}
EVAL_FRAC = 0.25


def main() -> int:
    import django
    django.setup()
    from django.apps import apps
    A = apps.get_model("tasks", "Annotation")
    T = apps.get_model("tasks", "Task")

    OUT.mkdir(parents=True, exist_ok=True)
    meta = {}
    for b, p in BATCHES.items():
        for r in csv.DictReader(p.open(encoding="utf-8-sig")):
            meta[r["file"]] = {"batch": b, "class": r["class"],
                               "cluster": int(r.get("cluster", -1)),
                               "split": r.get("split", "")}

    latest = {}
    for a in A.objects.filter(project_id=PROJ_ID, was_cancelled=False).order_by("created_at"):
        latest[a.task_id] = a

    n_img = n_box = n_empty = 0
    per_cls, normal_with_box = {}, []
    split_map = {}
    for tid, a in latest.items():
        t = T.objects.get(id=tid)
        fname = t.data.get("image", "").split("/")[-1]
        m = meta.get(fname)
        if m is None:
            continue
        lines = []
        for r in (a.result or []):
            if r.get("type") != "rectanglelabels":
                continue
            v = r["value"]
            cx = (v["x"] + v["width"] / 2) / 100
            cy = (v["y"] + v["height"] / 2) / 100
            w, h = v["width"] / 100, v["height"] / 100
            if w > 0 and h > 0:
                lines.append(f"0 {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")
        (OUT / (Path(fname).stem + ".txt")).write_text("\n".join(lines), encoding="utf-8")
        n_img += 1
        n_box += len(lines)
        if not lines:
            n_empty += 1
        per_cls[m["class"]] = per_cls.get(m["class"], 0) + len(lines)
        if m["class"] == "Normal" and lines:
            normal_with_box.append((fname, len(lines)))
        # 划分：batch1 沿用原 split；batch2 按簇哈希 25% 进测试
        if m["batch"] == "batch1":
            split = m["split"] or "train"
        else:
            split = "test" if (m["cluster"] % 4 == 0) else "train"
        split_map[fname] = {"batch": m["batch"], "class": m["class"],
                            "split": split, "n_box": len(lines)}

    (OUT / "_split.json").write_text(json.dumps(split_map, ensure_ascii=False, indent=1),
                                     encoding="utf-8")

    print(f"导出 {n_img} 张，{n_box} 个框，空标注 {n_empty} 张")
    print("按类别框数:", per_cls)
    if normal_with_box:
        print(f"\n⚠️ {len(normal_with_box)} 张 Normal 被画了框：")
        for f, k in normal_with_box[:12]:
            print(f"   {f}  {k} 个")
    n_tr = sum(1 for v in split_map.values() if v["split"] == "train")
    print(f"\n划分：train {n_tr} / test {len(split_map)-n_tr}")
    print(f"已写入 {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
