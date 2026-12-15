"""Grad-CAM 与真实病灶掩膜的定量对比。

用 SMART-OM 的 VIA 多边形标注（OPMD 125 张 + Oral Cancer 20 张）作为真值，
衡量现有分类模型的热力图到底落在病灶上还是别处。

三个指标：
1. 空击率（pointing game）：CAM 最大值点是否落在病灶内，越大越好
2. CAM 落在病灶内的质量占比
3. IoU：CAM 前 20% 区域 与 病灶掩膜 的交并比

用法：
    python src/cam_vs_mask.py --ckpt models/current/best.pt
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
import timm
from PIL import Image, ImageDraw
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from predict import DualHead                              # noqa: E402
from gradcam import ViTGradCAM, overlay, side_by_side     # noqa: E402

SMART = ROOT / "datasets" / "smart_om" / "raw" / "SMART-OM"
EX = {".jpg", ".jpeg", ".png"}
CLASSES = ["02. Variation from normal", "03. OPMD", "04. Oral Cancer"]
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}


def load_polys() -> dict[str, list[list[tuple[int, int]]]]:
    """filename -> [polygon, ...]"""
    out: dict[str, list[list[tuple[int, int]]]] = defaultdict(list)
    for cls in CLASSES:
        d = SMART / cls / "04. Lesion annotation"
        if not d.exists():
            continue
        for f in d.rglob("*.json"):
            try:
                j = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                continue
            for _, v in j.get("_via_img_metadata", {}).items():
                fn = v.get("filename", "")
                for r in v.get("regions", []):
                    sa = r.get("shape_attributes", {})
                    if sa.get("name") != "polygon":
                        continue
                    pts = list(zip(sa.get("all_points_x", []), sa.get("all_points_y", [])))
                    if len(pts) >= 3:
                        out[fn].append(pts)
    return out


def find_image(fn: str) -> Path | None:
    """在 01. Unannotated 下按文件名找原图。"""
    for cls in CLASSES:
        base = SMART / cls / "01. Unannotated"
        if not base.exists():
            continue
        for p in base.rglob(fn):
            if p.is_file():
                return p
        # 大小写不敏感兜底
        low = fn.lower()
        for p in base.rglob("*"):
            if p.is_file() and p.name.lower() == low:
                return p
    return None


def build_mask(polys, size_wh) -> Image.Image:
    m = Image.new("L", size_wh, 0)
    d = ImageDraw.Draw(m)
    for pts in polys:
        d.polygon(pts, fill=255)
    return m


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="models/current/best.pt")
    ap.add_argument("--out", default="results/cam_vs_mask")
    ap.add_argument("--save-vis", type=int, default=12, help="保存多少张对比图")
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    ck = torch.load(args.ckpt, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    model = DualHead(bb, bb.num_features)
    model.load_state_dict(ck["state_dict"])
    model.to(device).eval()
    size = ck.get("size", 384)
    mean, std = ck["mean"], ck["std"]
    lb = bool(ck.get("letterbox", True))

    if lb:
        tf = T.Compose([T.Resize(int(size * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                        T.CenterCrop(size), T.ToTensor(), T.Normalize(mean, std)])
        mask_tf = T.Compose([T.Resize(int(size * 1.33), interpolation=T.InterpolationMode.NEAREST),
                             T.CenterCrop(size)])
    else:
        tf = T.Compose([T.Resize((size, size)), T.ToTensor(), T.Normalize(mean, std)])
        mask_tf = T.Compose([T.Resize((size, size), interpolation=T.InterpolationMode.NEAREST)])

    polys = load_polys()
    print(f"带病灶多边形的图片：{len(polys)} 张")

    out_dir = ROOT / args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    cam_tool = ViTGradCAM(model)
    rows = []
    missing = 0
    for i, (fn, pl) in enumerate(sorted(polys.items()), 1):
        img_path = find_image(fn)
        if img_path is None:
            missing += 1
            continue
        img = Image.open(img_path).convert("RGB")
        x = tf(img).unsqueeze(0).to(device)
        with torch.no_grad():
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, _ = model(x)
            prob = torch.softmax(l5.float(), 1)[0].cpu().numpy()
        pred = int(prob.argmax())

        with torch.enable_grad():
            cam = cam_tool(x.clone().float(), class_idx=pred)
        cam_t = torch.from_numpy(cam)[None, None]

        mk = mask_tf(build_mask(pl, img.size))
        m = (np.asarray(mk) > 127).astype(np.uint8)
        if m.sum() < 10:
            continue
        cam_r = torch.nn.functional.interpolate(cam_t, size=m.shape[-2:], mode="bilinear",
                                                align_corners=False)[0, 0].numpy()
        cam_r = (cam_r - cam_r.min()) / max(cam_r.max() - cam_r.min(), 1e-8)

        # 1) pointing game
        py, px = np.unravel_index(int(cam_r.argmax()), cam_r.shape)
        hit = bool(m[py, px])
        # 2) CAM 质量落在病灶内的比例
        mass_in = float(cam_r[m > 0].sum() / max(cam_r.sum(), 1e-8))
        # 3) IoU：CAM 前 20%
        thr = np.quantile(cam_r, 0.80)
        cb = cam_r >= thr
        inter = (cb & (m > 0)).sum()
        union = (cb | (m > 0)).sum()
        iou = float(inter / max(union, 1))

        rows.append({"file": fn, "pred": NAMES[int(pred) + 1], "conf": float(prob.max()),
                     "hit": hit, "mass_in": round(mass_in, 4), "iou": round(iou, 4)})

        if len(rows) <= args.save_vis:
            rgb = np.asarray(img.convert("RGB").resize((size, size)))
            vis = overlay(rgb, cam)
            mt = np.asarray(mk.resize((size, size)))[:, :, None]
            masked = (rgb * (0.35 + 0.65 * (mt / 255.0))).astype(np.uint8)
            combo = np.concatenate([rgb, np.full((size, 8, 3), 255, np.uint8), vis,
                                    np.full((size, 8, 3), 255, np.uint8), masked], axis=1)
            Image.fromarray(combo).save(out_dir / f"{i:03d}_{Path(fn).stem}.png")

        if i % 20 == 0:
            print(f"  已处理 {i}/{len(polys)}", flush=True)

    cam_tool.remove()

    n = len(rows)
    hits = sum(r["hit"] for r in rows)
    mass = np.array([r["mass_in"] for r in rows])
    iou = np.array([r["iou"] for r in rows])

    print("\n" + "=" * 58)
    print(f"样本：{n} 张（未找到原图 {missing} 张）")
    print(f"① 空击率（CAM 峰值落在病灶内） = {hits}/{n} = {hits/max(n,1)*100:.1f}%")
    print(f"② CAM 质量落在病灶内            = {mass.mean():.3f}  (随机约 {np.mean([( (np.asarray(mask_tf(build_mask(pl, Image.open(find_image(fn)).size)))).astype(bool).mean()) for fn,pl in list(sorted(polys.items()))[:0] ]) if False else '见下'})")
    print(f"③ IoU（CAM 前20% vs 病灶）      = {iou.mean():.3f}  中位 {np.median(iou):.3f}")
    print("=" * 58)

    # 按预测类别拆开看
    by = defaultdict(list)
    for r in rows:
        by[r["pred"]].append(r)
    print("\n按预测类别：")
    for k in sorted(by):
        rs = by[k]
        print(f"  {k:<7} n={len(rs):>3}  命中率 {sum(x['hit'] for x in rs)/len(rs)*100:5.1f}%"
              f"  质量占比 {np.mean([x['mass_in'] for x in rs]):.3f}")

    (out_dir / "summary.json").write_text(json.dumps({
        "ckpt": args.ckpt, "n": n, "missing": missing,
        "hit_rate": hits / max(n, 1),
        "mass_in_mean": float(mass.mean()),
        "iou_mean": float(iou.mean()), "iou_median": float(np.median(iou)),
        "rows": rows,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n对比图与明细：{out_dir.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
