"""完整管线测试：自动生成的框 → SAM2 精修。

两条臂：
    A. CAM 粗框 → SAM           （分类模型自带，零额外成本）
    B. YOLO 检测框 → SAM        （专门训练的检测器）

对比真值框→SAM 的 0.610 上限，看自动管线能到多少。

用法：python src/pipeline_sam.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import torch
import timm
from PIL import Image, ImageDraw
from ultralytics import SAM, YOLO

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import DualHead                       # noqa: E402
from gradcam import ViTGradCAM                     # noqa: E402

SL = ROOT / "datasets" / "srilanka"
OUT = ROOT / "results" / "pipeline_sam.json"
S = 512
CAM_THR = 0.6          # CAM 归一化后取 Top 40%
PAD = 0.15             # 框外扩比例


def gt_polys():
    an = json.loads((SL / "Annotation.json").read_text(encoding="utf-8"))
    id2name = {im["id"]: Path(im["file_name"]).stem for im in an["images"]}
    gt = {}
    for a in an["annotations"]:
        if a["category_id"] != 1:
            continue
        seg = a.get("segmentation")
        if isinstance(seg, list) and seg and isinstance(seg[0], (int, float)):
            gt.setdefault(id2name[a["image_id"]], []).append(
                np.array(seg, dtype=np.float32).reshape(-1, 2))
    return gt


def cam_box(cam: np.ndarray, W: int, H: int, letterbox: bool = True):
    """CAM(24x24) → 原图坐标的框。"""
    g = cam.shape[0]
    thr = np.quantile(cam, CAM_THR)
    m = cam >= thr
    if m.sum() == 0:
        return None
    ys, xs = np.where(m)
    # 网格 → 384 输入坐标
    x0, x1 = xs.min() * 16, (xs.max() + 1) * 16
    y0, y1 = ys.min() * 16, (ys.max() + 1) * 16
    if letterbox:
        Sr = int(384 * 1.33)
        sc = Sr / min(W, H)
        W2, H2 = W * sc, H * sc
        ox, oy = (W2 - 384) / 2, (H2 - 384) / 2
        x0, x1 = (x0 + ox) / sc, (x1 + ox) / sc
        y0, y1 = (y0 + oy) / sc, (y1 + oy) / sc
    else:
        x0, x1 = x0 / 384 * W, x1 / 384 * W
        y0, y1 = y0 / 384 * H, y1 / 384 * H
    bw, bh = x1 - x0, y1 - y0
    x0, y0 = max(0, x0 - bw * PAD), max(0, y0 - bh * PAD)
    x1, y1 = min(W, x1 + bw * PAD), min(H, y1 + bh * PAD)
    if x1 - x0 < 8 or y1 - y0 < 8:
        return None
    return [float(x0), float(y0), float(x1), float(y1)]


def iou_after_sam(sam, path, box, gtm):
    try:
        r = sam.predict(str(path), bboxes=[box], verbose=False)[0]
        if r.masks is None or len(r.masks.data) == 0:
            return 0.0
        mk = r.masks.data[0].cpu().numpy().astype(bool)
        mki = np.asarray(Image.fromarray(mk.astype(np.uint8) * 255).resize((S, S),
                                                                         Image.NEAREST)) > 127
        u = (mki | gtm).sum()
        return float((mki & gtm).sum() / u) if u else 0.0
    except Exception:
        return 0.0


def main() -> int:
    idx = json.loads((SL / "index.json").read_text(encoding="utf-8"))
    fold0 = [it for it in idx["items"] if it["fold"] == 0 and it["image"] != "N-260-01"]
    gt = gt_polys()
    items = [it for it in fold0 if it["image"] in gt]
    print(f"测试图：{len(items)}")

    device = "cuda" if torch.cuda.is_available() else "cpu"
    ck = torch.load(ROOT / "models/current/best.pt", map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    clf = DualHead(bb, bb.num_features)
    clf.load_state_dict(ck["state_dict"])
    clf.to(device).eval()
    from torchvision import transforms as T
    tf = T.Compose([T.Resize(int(384 * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                    T.CenterCrop(384), T.ToTensor(),
                    T.Normalize(ck["mean"], ck["std"])])
    cam_tool = ViTGradCAM(clf)
    sam = SAM("sam2_t.pt")
    import os
    yolo = YOLO(os.environ.get("YOLO_W", str(ROOT / "runs/yolo/lesion/weights/best.pt")))

    res = {"cam_sam": [], "yolo_sam": [], "cam_box_only": [], "detail": []}
    for n, it in enumerate(items, 1):
        name, p = it["image"], SL / it["path"]
        try:
            im = Image.open(p).convert("RGB")
        except Exception:
            continue
        W, H = im.size
        m = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(m)
        for poly in gt[name]:
            d.polygon([tuple(q) for q in poly], fill=255)
        gtm = np.asarray(m.resize((S, S), Image.NEAREST)) > 127

        # --- A. CAM ---
        x = tf(im).unsqueeze(0).to(device)
        with torch.no_grad():
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, _ = clf(x)
            top = int(torch.softmax(l5.float(), 1)[0].argmax())
        with torch.enable_grad():
            cam = cam_tool(x.clone().float(), class_idx=top)
        cb = cam_box(cam, W, H)
        if cb:
            res["cam_sam"].append(iou_after_sam(sam, p, cb, gtm))
            # 仅框本身的 IoU（不精修）
            bx = np.zeros((S, S), bool)
            sc = S / max(W, H)
            bx[int(cb[1] * sc):int(cb[3] * sc), int(cb[0] * sc):int(cb[2] * sc)] = True
            u = (bx | gtm).sum()
            res["cam_box_only"].append(float((bx & gtm).sum() / u) if u else 0.0)
        else:
            res["cam_sam"].append(0.0); res["cam_box_only"].append(0.0)

        # --- B. YOLO ---
        yb = None
        try:
            r = yolo.predict(str(p), imgsz=640, conf=0.1, verbose=False)[0]
            if len(r.boxes):
                k = int(r.boxes.conf.argmax())
                yb = [float(v) for v in r.boxes.xyxy[k].cpu().numpy()]
        except Exception:
            yb = None
        res["yolo_sam"].append(iou_after_sam(sam, p, yb, gtm) if yb else 0.0)

        res["detail"].append({"image": name})
        if n % 50 == 0:
            print(f"  {n}/{len(items)}  cam→sam {np.mean(res['cam_sam']):.3f}  "
                  f"yolo→sam {np.mean(res['yolo_sam']):.3f}", flush=True)

    cam_tool.remove()
    print("\n" + "=" * 60)
    rows = [("CAM 框本身（不精修）", res["cam_box_only"]),
            ("CAM 框 → SAM 精修", res["cam_sam"]),
            ("YOLO 框 → SAM 精修", res["yolo_sam"])]
    for label, v in rows:
        v = np.array(v)
        print(f"{label:<22} IoU 均值 {v.mean():.3f}  中位 {np.median(v):.3f}  "
              f">0.5 占比 {(v > 0.5).mean()*100:5.1f}%")
    print("=" * 60)
    print(f"对照：真值框 → SAM = 0.610；U-Net = 0.37；Grad-CAM = 0.28")

    best = np.mean(res["cam_sam"])
    print()
    if best >= 0.5:
        print("→ ✅ 完整管线 IoU ≥ 0.5，可以做「参考区域标注」")
    elif best >= 0.4:
        print("→ ⚠️ 0.4~0.5，只能显示为「参考区域」，不能叫病灶范围")
    else:
        print("→ ❌ 低于 0.4，自动管线不可用")

    OUT.write_text(json.dumps({
        "n": len(res["cam_sam"]),
        "cam_box_only": float(np.mean(res["cam_box_only"])),
        "cam_sam": float(np.mean(res["cam_sam"])),
        "yolo_sam": float(np.mean(res["yolo_sam"])),
        "oracle_box_sam": 0.610,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存 {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
