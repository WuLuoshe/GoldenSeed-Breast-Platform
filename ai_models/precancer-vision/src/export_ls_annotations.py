"""从 Label Studio 数据库导出标注为 YOLO txt。

用法：python src/export_ls_annotations.py
输出：datasets/pilot100/final_labels_ls/*.txt
"""
from __future__ import annotations

import csv
import os
from pathlib import Path

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "label_studio.core.settings.label_studio")

ROOT = Path(__file__).resolve().parent.parent
PILOT = ROOT / "datasets" / "pilot100"
OUT = PILOT / "final_labels_ls"
PROJ_ID = 2


def main() -> int:
    import django
    django.setup()
    from django.apps import apps
    A = apps.get_model("tasks", "Annotation")
    T = apps.get_model("tasks", "Task")

    OUT.mkdir(parents=True, exist_ok=True)
    man = {r["file"]: r for r in csv.DictReader((PILOT / "manifest.csv").open(encoding="utf-8-sig"))}

    # 取每个任务最新一次标注
    latest = {}
    for a in A.objects.filter(project_id=PROJ_ID, was_cancelled=False).order_by("created_at"):
        latest[a.task_id] = a

    n_img, n_box, n_empty = 0, 0, 0
    per_cls = {}
    zero_on_normal = []
    for tid, a in latest.items():
        t = T.objects.get(id=tid)
        url = t.data.get("image", "")
        fname = url.split("/")[-1]
        lines = []
        for r in (a.result or []):
            if r.get("type") != "rectanglelabels":
                continue
            v = r["value"]
            cx = (v["x"] + v["width"] / 2) / 100
            cy = (v["y"] + v["height"] / 2) / 100
            w = v["width"] / 100
            h = v["height"] / 100
            if w > 0 and h > 0:
                lines.append(f"0 {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")
        (OUT / (Path(fname).stem + ".txt")).write_text("\n".join(lines), encoding="utf-8")
        n_img += 1
        n_box += len(lines)
        if not lines:
            n_empty += 1
        cls = man.get(fname, {}).get("class", "?")
        per_cls[cls] = per_cls.get(cls, 0) + len(lines)
        if cls == "Normal" and lines:
            zero_on_normal.append((fname, len(lines)))

    print(f"导出 {n_img} 张，共 {n_box} 个框，其中空标注 {n_empty} 张")
    print("按类别（框数）:", per_cls)
    if zero_on_normal:
        print(f"\n⚠️ 有 {len(zero_on_normal)} 张 Normal 被画了框（应为空）：")
        for f, k in zero_on_normal[:10]:
            print(f"   {f}  {k} 个框")
    print(f"\n已写入 {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
