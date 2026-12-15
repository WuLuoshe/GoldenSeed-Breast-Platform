"""用 Label Studio API 一键配好项目：
    1. 建项目 + 矩形框标签 lesion
    2. 挂本地图片目录（100 张）并同步
    3. 把我们的 AI 预标注作为 prediction 导入
    4. 打印项目地址

用法：python src/setup_labelstudio.py
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = "http://127.0.0.1:8081"
DB = ROOT / ".labelstudio" / "label_studio.sqlite3"
IMG_DIR = ROOT / "datasets" / "pilot100" / "images"
DRAFT = ROOT / "datasets" / "pilot100" / "draft_labels"
PROJ_NAME = "口腔病灶试点100"

CONFIG = """<View>
  <Image name="image" value="$image"/>
  <RectangleLabels name="label" toName="image">
    <Label value="lesion" background="#FFA39E"/>
  </RectangleLabels>
</View>"""


def get_token() -> str:
    con = sqlite3.connect(str(DB))
    cur = con.cursor()
    cur.execute("select key from authtoken_token order by created desc limit 1")
    row = cur.fetchone()
    con.close()
    if not row:
        raise SystemExit("没找到 API token，请先在网页里 Account & Settings → 复制 Access Token")
    return row[0]


def api(method: str, path: str, token: str, payload=None):
    url = BASE + path
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Authorization": f"Token {token}",
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            body = r.read().decode("utf-8", "ignore")
            return json.loads(body) if body.strip().startswith(("{", "[")) else body
    except urllib.error.HTTPError as e:
        print(f"  !! {method} {path} → HTTP {e.code}: {e.read().decode('utf-8','ignore')[:300]}")
        return None


def yolo_to_ls(cx, cy, w, h, W, H):
    return {"x": (cx - w / 2) * 100, "y": (cy - h / 2) * 100,
            "width": w * 100, "height": h * 100, "rotation": 0,
            "rectanglelabels": ["lesion"]}


def main() -> int:
    token = get_token()
    print(f"token 读取成功（{token[:8]}...）")

    # 找是否已有同名项目
    projects = api("GET", "/api/projects/", token) or {}
    pid = None
    for p in projects.get("results", []):
        if p["title"] == PROJ_NAME:
            pid = p["id"]; break
    if pid:
        print(f"项目已存在 id={pid}")
    else:
        r = api("POST", "/api/projects/", token,
                {"title": PROJ_NAME, "label_config": CONFIG,
                 "description": "AI 预标注草稿，需人工修正；类别 lesion"})
        if not r:
            return 1
        pid = r["id"]
        print(f"项目已创建 id={pid}")
    print(f"  项目地址：{BASE}/projects/{pid}/data")

    # 挂本地存储
    storages = api("GET", f"/api/storages/localfiles/?project={pid}", token) or {}
    if storages.get("count", 0) == 0:
        s = api("POST", "/api/storages/localfiles/", token, {
            "project": pid, "title": "pilot100-images",
            "path": str(IMG_DIR), "regex_filter": ".*\\.(jpg|jpeg|png|JPG|JPEG)$",
            "use_blob_urls": False,
        })
        if not s:
            return 1
        sid = s["id"]
        print(f"本地存储已创建 id={sid}")
    else:
        sid = storages["results"][0]["id"]
        print(f"本地存储已存在 id={sid}")

    print("同步图片…")
    api("POST", f"/api/storages/localfiles/{sid}/sync", token)
    for _ in range(30):
        time.sleep(2)
        tasks = api("GET", f"/api/tasks/?project={pid}&page_size=1", token) or {}
        if tasks.get("count", 0) >= 90:
            break
    tasks = api("GET", f"/api/tasks/?project={pid}&page_size=1000", token) or {}
    print(f"  已导入 {tasks.get('count', 0)} 个任务")

    # 导入预标注
    n_pred = 0
    for t in tasks.get("results", []):
        url = t["data"].get("image", "")
        fname = url.split("d=")[-1].split("/")[-1] if "d=" in url else url.split("/")[-1]
        stem = Path(fname).stem
        lab = DRAFT / f"{stem}.txt"
        if not lab.exists() or lab.stat().st_size == 0:
            continue
        from PIL import Image
        W, H = Image.open(IMG_DIR / fname).size
        result = []
        for line in lab.read_text(encoding="utf-8").splitlines():
            p = line.split()
            if len(p) < 5:
                continue
            cx, cy, w, h = [float(x) for x in p[1:5]]
            v = yolo_to_ls(cx, cy, w, h, W, H)
            v.update({"original_width": W, "original_height": H})
            result.append({"from_name": "label", "to_name": "image",
                           "type": "rectanglelabels", "value": v})
        if not result:
            continue
        r = api("POST", "/api/predictions/", token,
                {"task": t["id"], "result": result,
                 "model_version": "ai-draft", "score": 0.5})
        if r:
            n_pred += 1
    print(f"  预标注导入 {n_pred} 张")

    print(f"\n完成。打开：{BASE}/projects/{pid}/data")
    print("提示：AI 预标注显示为虚线框，需要你确认/修正；正常图应保持空白。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
