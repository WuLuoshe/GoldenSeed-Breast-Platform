"""嘴部区域裁剪：用 MediaPipe 人脸关键点定位嘴唇，把图裁到口腔区域。

动机：热力图会跑到眼睛、额头、皮肤上，说明模型利用了嘴外信息。
      如果输入里根本没有眼睛，模型就不可能看眼睛。

策略：
    1. 检测到人脸 → 取嘴唇关键点包围盒，按比例外扩（margin）
    2. 未检测到人脸（多数口腔特写没有完整脸）→ 返回原图
    3. 结果再做一次正方形化，保证与训练一致的 letterbox 预处理

用法：python src/mouth_crop.py --demo 8
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "models" / "face" / "face_landmarker.task"

# MediaPipe FaceMesh 唇部轮廓（外唇 + 内唇）
LIP_IDX = [
    61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0,
    37, 39, 40, 185,
    78, 95, 88, 178, 87, 14, 317, 402, 318, 324, 308, 191, 80, 81, 82, 13,
    312, 311, 310, 415,
]

_DETECTOR = None


def _detector():
    global _DETECTOR
    if _DETECTOR is None:
        import mediapipe as mp
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision
        opts = vision.FaceLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=str(MODEL)),
            num_faces=1, min_face_detection_confidence=0.3,
            min_face_presence_confidence=0.3, min_tracking_confidence=0.3)
        _DETECTOR = vision.FaceLandmarker.create_from_options(opts)
    return _DETECTOR


def mouth_box(img: Image.Image, margin: float = 1.7):
    """返回嘴部包围盒 (x0,y0,x1,y1) 与检测状态；检测不到返回 None。"""
    import mediapipe as mp
    try:
        arr = np.array(img.convert("RGB"))
        mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=arr)
        res = _detector().detect(mp_img)
        if not res.face_landmarks:
            return None
        lm = res.face_landmarks[0]
        pts = np.array([[lm[i].x * img.width, lm[i].y * img.height] for i in LIP_IDX])
        x0, y0 = float(pts[:, 0].min()), float(pts[:, 1].min())
        x1, y1 = float(pts[:, 0].max()), float(pts[:, 1].max())
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        w, h = (x1 - x0) * margin, (y1 - y0) * margin
        side = max(w, h)
        # 正方形化（与训练时的中心裁剪口径一致）
        return (max(0, int(cx - side / 2)), max(0, int(cy - side / 2)),
                min(img.width, int(cx + side / 2)), min(img.height, int(cy + side / 2)))
    except Exception:
        return None


def crop_to_mouth(img: Image.Image, margin: float = 1.7) -> tuple[Image.Image, bool]:
    """返回（裁剪后图像, 是否检测到人脸）。检测不到则原样返回。"""
    box = mouth_box(img, margin)
    if box is None:
        return img, False
    x0, y0, x1, y1 = box
    if x1 - x0 < 48 or y1 - y0 < 48:
        return img, False
    return img.crop((x0, y0, x1, y1)), True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", type=int, default=8)
    a = ap.parse_args()

    idx = json.loads((ROOT / "datasets/opmd/index.json").read_text(encoding="utf-8"))
    items = [idx["items"][i] for i in idx["splits"]["test"]][: a.demo]
    base = ROOT / "datasets/opmd/raw/mouth_data"

    out_dir = ROOT / "results" / "mouth_crop"
    out_dir.mkdir(parents=True, exist_ok=True)
    hits = 0
    for it in items:
        img = Image.open(base / it["path"]).convert("RGB")
        cropped, ok = crop_to_mouth(img)
        hits += int(ok)
        print(f"  {'命中' if ok else '未检出'}  {img.size} → {cropped.size}  {it['path']}")
        cropped.thumbnail((512, 512))
        cropped.save(out_dir / Path(it["path"]).name)
    print(f"\n检出率 {hits}/{len(items)}")
    print(f"裁剪样例已存 {out_dir.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
