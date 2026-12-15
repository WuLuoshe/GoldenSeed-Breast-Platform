"""显著性方法横向对比：在同一批真值掩膜上比 Grad-CAM / LayerCAM / 遮挡法。

背景：热力图定位不准（pointing 62.1%、IoU 0.281）。先确认是"方法选错"还是"能力上限"。
      如果某个方法明显更好，就换掉；如果都不行，说明是数据/任务定义问题。

数据：斯里兰卡 fold0 有病灶多边形的图（COCO category 1），GT 为临床标注。
指标：① pointing（峰值格是否落在病灶内）② top-20% IoU ③ 能量落在病灶内的比例

用法：python src/saliency_bench.py --limit 100
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import Predictor                    # noqa: E402
from gradcam import ViTGradCAM                   # noqa: E402

SL = ROOT / "datasets" / "srilanka"
GRID = 24            # CAM 网格
OCC = 12             # 遮挡网格
OUT = ROOT / "results" / "saliency_bench.json"


def load_gt():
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


def mask_grid(polys, w, h, grid):
    """多边形坐标是原图像素，先按原尺寸栅格化，再缩到 grid×grid。"""
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    for p in polys:
        d.polygon([tuple(q) for q in p], fill=255)
    small = np.asarray(m.resize((grid, grid), Image.BOX)) > 127
    return small


def norm_cam(c):
    c = np.clip(c, 0, None)
    mx = c.max()
    return c / mx if mx > 1e-8 else np.zeros_like(c)


def layercam(act, grad):
    """LayerCAM：逐位置 relu(grad) 加权。act/grad: [C, H, W]"""
    w = np.clip(grad, 0, None)
    cam = (np.clip(act, 0, None) * w).sum(0)
    return norm_cam(cam)


def gradcam(act, grad):
    w = grad.mean(axis=(1, 2), keepdims=True)
    cam = (w * act).sum(0)
    return norm_cam(cam)


@torch.no_grad()
def occlusion(p, img, top, grid=OCC):
    """遮挡法：逐块遮住，看目标类概率下降多少。"""
    base = p.tf_at(p.size, img).unsqueeze(0).to(p.device)
    with torch.autocast("cuda", dtype=torch.bfloat16):
        l5, _ = p.model(base)
    p0 = float(torch.softmax(l5.float(), 1)[0, top])
    cam = np.zeros((grid, grid), dtype=np.float32)
    step = p.size // grid
    for i in range(grid):
        for j in range(grid):
            x = base.clone()
            x[:, :, i * step:(i + 1) * step, j * step:(j + 1) * step] = 0.0
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, _ = p.model(x)
            cam[i, j] = p0 - float(torch.softmax(l5.float(), 1)[0, top])
    return norm_cam(cam)


def metrics(cam, gt):
    """pointing / top-20% IoU / energy-in-mask。"""
    h, w = cam.shape
    if cam.shape != gt.shape:
        cam = np.array(torch.nn.functional.interpolate(
            torch.from_numpy(cam)[None, None], size=gt.shape, mode="bilinear",
            align_corners=False)[0, 0])
    peak = np.unravel_index(int(np.argmax(cam)), cam.shape)
    pointing = 1.0 if gt[peak] else 0.0

    k = max(1, int(0.2 * cam.size))
    thr = np.partition(cam.ravel(), -k)[-k]
    top = cam >= thr
    inter = float((top & gt).sum())
    union = float((top | gt).sum())
    iou = inter / union if union else 0.0
    energy = float(cam[gt].sum() / (cam.sum() + 1e-8))
    return pointing, iou, energy


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=100)
    a = ap.parse_args()

    p = Predictor(str(ROOT / "models/current/best.pt"), tta=False)
    cam_tool = ViTGradCAM(p.model)
    gt_all = load_gt()

    idx = json.loads((SL / "index.json").read_text(encoding="utf-8"))
    items = [it for it in idx["items"]
             if it["fold"] == 0 and it["image"] in gt_all][: a.limit]
    print(f"样本 {len(items)} 张（斯里兰卡 fold0，有病灶多边形）\n")

    acc = {k: {"point": [], "iou": [], "energy": []} for k in ("gradcam", "layercam", "occlusion")}

    for n, it in enumerate(items, 1):
        img = Image.open(SL / it["path"]).convert("RGB")
        x = p.tf_at(p.size, img).unsqueeze(0).to(p.device)
        with torch.enable_grad():
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, _ = p.model(x)
            top = int(torch.softmax(l5.float(), 1)[0].argmax())
            cam = cam_tool(x.clone().float(), class_idx=top)     # 触发 hook

        # 从 hook 取最后一层激活与梯度，算 LayerCAM
        act = cam_tool.feat.detach()[0, 5:].float().cpu().numpy()          # 去掉 cls+4 register
        grad = cam_tool.grad.detach()[0, 5:].float().cpu().numpy()
        side = int(round(np.sqrt(act.shape[0])))
        act2 = act[: side * side].reshape(side, side, -1).transpose(2, 0, 1)
        grad2 = grad[: side * side].reshape(side, side, -1).transpose(2, 0, 1)

        gt = mask_grid(gt_all[it["image"]], img.width, img.height, side)
        if gt.sum() == 0:
            print(f"  跳过（掩膜为空）: {it['image']}", flush=True)
            continue
        cams = {"gradcam": cam, "layercam": layercam(act2, grad2)}
        for k, c in cams.items():
            pt, iou, en = metrics(c, gt)
            acc[k]["point"].append(pt); acc[k]["iou"].append(iou); acc[k]["energy"].append(en)

        occ = occlusion(p, img, top)
        pt, iou, en = metrics(occ, gt)
        acc["occlusion"]["point"].append(pt)
        acc["occlusion"]["iou"].append(iou)
        acc["occlusion"]["energy"].append(en)

        if n % 20 == 0:
            print(f"  {n}/{len(items)}", flush=True)

    cam_tool.remove()
    print("\n=== 定位指标（越大越好）===")
    print(f"{'方法':<12}{'pointing':>10}{'top20% IoU':>12}{'能量占比':>10}")
    res = {}
    for k, label in (("gradcam", "Grad-CAM"), ("layercam", "LayerCAM"), ("occlusion", "遮挡法")):
        pt = np.mean(acc[k]["point"]) * 100
        iou = np.mean(acc[k]["iou"])
        en = np.mean(acc[k]["energy"])
        print(f"{label:<12}{pt:>9.1f}%{iou:>12.3f}{en:>9.3f}")
        res[label] = {"pointing": float(pt), "iou": float(iou), "energy": float(en)}

    base = res["Grad-CAM"]["pointing"]
    best = max(res, key=lambda x: res[x]["pointing"])
    print(f"\n最佳：{best}（pointing {res[best]['pointing']:.1f}%，"
          f"相对 Grad-CAM {res[best]['pointing']-base:+.1f} 点）")

    OUT.write_text(json.dumps({"n": len(items), "methods": res}, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"已保存 {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
