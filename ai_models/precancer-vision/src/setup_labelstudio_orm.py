"""用 Django ORM 直接配置 Label Studio（绕过被禁用的旧 token）。

做三件事：
    1. 建/复用项目，配置矩形框标签 lesion
    2. 把 100 张图挂成 task（本地文件 URL）
    3. 把 AI 预标注写成 prediction（虚线框，等人确认）

用法（需先设好环境变量，见下面注释）：
    python src/setup_labelstudio_orm.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMG_DIR = ROOT / "datasets" / "pilot100" / "images"
DRAFT = ROOT / "datasets" / "pilot100" / "draft_labels"
PROJ_NAME = "口腔病灶试点100"

CONFIG = """<View>
  <Image name="image" value="$image"/>
  <RectangleLabels name="label" toName="image">
    <Label value="lesion" background="#FFA39E"/>
  </RectangleLabels>
</View>"""


def main() -> int:
    import django
    django.setup()
    from django.apps import apps
    Project = apps.get_model("projects", "Project")
    Task = apps.get_model("tasks", "Task")
    User = apps.get_model("users", "User")
    from PIL import Image

    user = User.objects.first()
    if user is None:
        print("没有用户，请先在网页注册"); return 1

    proj = Project.objects.filter(title=PROJ_NAME).first()
    if proj is None:
        proj = Project.objects.create(title=PROJ_NAME, created_by=user,
                                      label_config=CONFIG,
                                      description="AI 预标注草稿，需人工修正")
        print(f"已创建项目 id={proj.id}")
    else:
        print(f"复用已有项目 id={proj.id}")
    proj.label_config = CONFIG
    proj.save()

    # 现有 task 的图片 URL
    existing = {t.data.get("image") for t in Task.objects.filter(project=proj)}
    imgs = sorted([p for p in IMG_DIR.iterdir()
                   if p.suffix.lower() in {".jpg", ".jpeg", ".png"}])
    added = 0
    task_of = {}
    for p in imgs:
        url = f"/data/local-files/?d=images/{p.name}"
        t = Task.objects.filter(project=proj, data__image=url).first()
        if t is None:
            t = Task.objects.create(project=proj, data={"image": url})
            added += 1
        task_of[p.name] = t
    print(f"图片 {len(imgs)} 张，新建 task {added} 个")

    # 导预标注
    Prediction = apps.get_model("tasks", "Prediction")
    n = 0
    for p in imgs:
        lab = DRAFT / (p.stem + ".txt")
        if not lab.exists() or lab.stat().st_size == 0:
            continue
        W, H = Image.open(p).size
        result = []
        for line in lab.read_text(encoding="utf-8").splitlines():
            s = line.split()
            if len(s) < 5:
                continue
            cx, cy, w, h = [float(x) for x in s[1:5]]
            result.append({
                "from_name": "label", "to_name": "image", "type": "rectanglelabels",
                "value": {"x": (cx - w / 2) * 100, "y": (cy - h / 2) * 100,
                          "width": w * 100, "height": h * 100, "rotation": 0,
                          "rectanglelabels": ["lesion"],
                          "original_width": W, "original_height": H},
            })
        if not result:
            continue
        t = task_of[p.name]
        if Prediction.objects.filter(task=t, model_version="ai-draft").exists():
            continue
        Prediction.objects.create(task=t, project=proj, result=result,
                                  model_version="ai-draft", score=0.5)
        n += 1
    print(f"预标注写入 {n} 张")

    print(f"\n完成。打开 http://127.0.0.1:8081/projects/{proj.id}/data")
    print("说明：虚线框 = AI 预测，点一下可确认/修改；正常图保持空白。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
