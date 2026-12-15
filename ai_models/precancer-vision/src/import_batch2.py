"""把第二批 200 张导入 Label Studio 项目 2（含预标注）。"""
from __future__ import annotations

import csv
import os
from pathlib import Path

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "label_studio.core.settings.label_studio")

ROOT = Path(__file__).resolve().parent.parent
B2 = ROOT / "datasets" / "batch2"
PROJ_ID = 2
BASE = "http://127.0.0.1:8091"


def main() -> int:
    import django
    django.setup()
    from django.apps import apps
    from PIL import Image
    Task = apps.get_model("tasks", "Task")
    Prediction = apps.get_model("tasks", "Prediction")
    Project = apps.get_model("projects", "Project")

    proj = Project.objects.get(id=PROJ_ID)
    rows = list(csv.DictReader((B2 / "manifest.csv").open(encoding="utf-8-sig")))
    added, n_pred = 0, 0
    for r in rows:
        fname = r["file"]
        url = f"{BASE}/{fname}"
        t = Task.objects.filter(project=proj, data__image=url).first()
        if t is None:
            t = Task.objects.create(project=proj, data={"image": url})
            added += 1
        lab = B2 / "draft_labels" / (Path(fname).stem + ".txt")
        if not lab.exists() or lab.stat().st_size == 0:
            continue
        if Prediction.objects.filter(task=t, model_version="ai-draft-b2").exists():
            continue
        W, H = Image.open(B2 / "images" / fname).size
        result = []
        for line in lab.read_text(encoding="utf-8").splitlines():
            s = line.split()
            if len(s) < 5:
                continue
            cx, cy, w, h = [float(x) for x in s[1:5]]
            result.append({"from_name": "label", "to_name": "image",
                           "type": "rectanglelabels",
                           "value": {"x": (cx - w / 2) * 100, "y": (cy - h / 2) * 100,
                                     "width": w * 100, "height": h * 100, "rotation": 0,
                                     "rectanglelabels": ["lesion"],
                                     "original_width": W, "original_height": H}})
        if result:
            Prediction.objects.create(task=t, project=proj, result=result,
                                      model_version="ai-draft-b2", score=0.5)
            n_pred += 1

    print(f"新增 task {added} 个，预标注 {n_pred} 张")
    print(f"项目任务总数 {Task.objects.filter(project=proj).count()}")
    print(f"打开 http://127.0.0.1:8081/projects/{PROJ_ID}/data")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
