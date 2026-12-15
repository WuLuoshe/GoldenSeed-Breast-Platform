"""遮挡敏感性（Occlusion）审计：用"遮住这块，预测掉多少"来反推模型依赖哪些区域。

不依赖梯度，是检验 Grad-CAM 是否可信的基准。

做法：
- 把图切成 G×G 网格（默认 8×8 = 64 块）
- 逐块用灰色遮挡，看目标类概率下降多少 → 重要性图
- 与 Grad-CAM 对比：Spearman 相关、前 10% 区域 IoU

用法：
    .venv-01\\Scripts\\python.exe src\\occlusion_audit.py --ckpt runs/01/.../best.pt --n 12 --grid 8
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch
import timm
from PIL import Image
from scipy.stats import spearmanr
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from predict import DualHead                    # noqa: E402
from gradcam import ViTGradCAM, overlay, side_by_side   # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG_ROOT = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}


@torch.no_grad()
def classify(model, x, device):
    with torch.autocast("cuda", dtype=torch.bfloat16):
        l5, _ = model(x)
    return torch.softmax(l5.float(), 1)


@torch.no_grad()
def occlusion_map(model, x, cls, grid, device, bs=16):
    """返回 grid×grid 的重要性图（目标类概率的下降量）。"""
    x = x.clone()
    _, _, H, W = x.shape
    gh, gw = H // grid, W // grid
    base = classify(model, x, device)[0, cls].item()

    variants = []
    for gi in range(grid):
        for gj in range(grid):
            v = x.clone()
            v[:, :, gi * gh:(gi + 1) * gh, gj * gw:(gj + 1) * gw] = 0.0   # 归一化后的 0 = 均值灰
            variants.append(v)

    drops = []
    for st in range(0, len(variants), bs):
        chunk = torch.cat(variants[st:st + bs], 0)
        p = classify(model, chunk, device)[:, cls]
        drops.extend((base - p).cpu().numpy())

    m = np.array(drops).reshape(grid, grid)
    m = np.clip(m, 0, None)
    return m, base


def top_mask(arr, frac=0.10):
    k = max(1, int(arr.size * frac))
    thr = np.sort(arr.ravel())[::-1][k - 1]
    return arr >= thr


def cam_to_grid(cam, grid):
    """把 HxW 的 CAM 降采样到 grid×grid 便于比较。"""
    h, w = cam.shape
    gh, gw = h // grid, w // grid
    return cam[:gh * grid, :gw * grid].reshape(grid, gh, grid, gw).mean(axis=(1, 3))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--grid", type=int, default=8)
    ap.add_argument("--per-class", type=int, default=2)
    ap.add_argument("--n-errors", type=int, default=2)
    ap.add_argument("--out", default="results/occlusion_audit")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    rng = np.random.default_rng(args.seed)
    ckpt = torch.load(args.ckpt, map_location="cpu", weights_only=False)
    arch, size = ckpt["arch"], ckpt.get("size", 384)
    mean, std = ckpt.get("mean"), ckpt.get("std")
    device = "cuda" if torch.cuda.is_available() else "cpu"

    bb = timm.create_model(arch, pretrained=False, num_classes=0, dynamic_img_size=True)
    model = DualHead(bb, bb.num_features)
    model.load_state_dict(ckpt["state_dict"])
    model.to(device).eval()
    tf = T.Compose([T.Resize((size, size)), T.ToTensor(), T.Normalize(mean, std)])

    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]
    val = splits["val"]

    # 找判错样本
    picks_err = []
    for i in val:
        x = tf(Image.open(IMG_ROOT / items[i]["path"]).convert("RGB")).unsqueeze(0).to(device)
        if int(classify(model, x, device).argmax(1)) + 1 != items[i]["label"]:
            picks_err.append(i)
    print(f"验证集判错 {len(picks_err)} 张")

    picks = []
    for c in range(1, 6):
        pool = [i for i in val if items[i]["label"] == c]
        picks.extend(int(x) for x in rng.choice(pool, min(args.per_class, len(pool)), replace=False))
    if picks_err:
        picks.extend(int(x) for x in rng.choice(picks_err, min(args.n_errors, len(picks_err)),
                                                replace=False))
    picks = sorted(set(picks))[:args.n]
    print(f"抽样 {len(picks)} 张，网格 {args.grid}×{args.grid}\n")

    out_dir = ROOT / args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    cam_tool = ViTGradCAM(model)

    rows = []
    for n, i in enumerate(picks, 1):
        it = items[i]
        img = Image.open(IMG_ROOT / it["path"]).convert("RGB")
        x = tf(img).unsqueeze(0).to(device)
        prob = classify(model, x, device)
        pred = int(prob.argmax(1)) + 1
        true = it["label"]

        occl, base = occlusion_map(model, x, pred - 1, args.grid, device)
        with torch.enable_grad():
            cam = cam_tool(x.float(), class_idx=pred - 1)
        cam_g = cam_to_grid(cam, args.grid)

        rho = float(spearmanr(occl.ravel(), cam_g.ravel()).correlation)
        iou = float((top_mask(occl) & top_mask(cam_g)).sum() /
                    max((top_mask(occl) | top_mask(cam_g)).sum(), 1))

        # 归一化后可视化
        o = occl / (occl.max() + 1e-9)
        o_img = np.array(Image.fromarray((o * 255).astype(np.uint8)).resize((size, size),
                                                                            Image.BICUBIC)) / 255.0
        rgb = np.asarray(img.resize((size, size)))
        vis_o = overlay(rgb, o_img)
        vis_c = overlay(rgb, cam)
        combo = np.concatenate([rgb,
                                np.full((size, 8, 3), 255, np.uint8), vis_c,
                                np.full((size, 8, 3), 255, np.uint8), vis_o], axis=1)
        tag = "OK" if pred == true else "ERR"
        Image.fromarray(combo).save(out_dir / f"{n:02d}_{NAMES[true]}_pred{NAMES[pred]}_{tag}.png")

        rows.append({"file": it["path"], "true": NAMES[true], "pred": NAMES[pred],
                     "correct": pred == true, "conf": round(float(prob.max()), 4),
                     "spearman": round(rho, 4), "iou_top10": round(iou, 4),
                     "occl_peak10": round(float(np.sort(occl.ravel())[::-1][:max(1,int(occl.size*0.1))].sum()
                                                / max(occl.sum(), 1e-9)), 4)})
        print(f"  [{n:>2}/{len(picks)}] {NAMES[true]:<7}→{NAMES[pred]:<7} {tag}"
              f"  ρ={rho:+.3f}  IoU@10%={iou:.2f}")

    cam_tool.remove()

    rhos = np.array([r["spearman"] for r in rows])
    ious = np.array([r["iou_top10"] for r in rows])
    summary = {
        "n": len(rows), "grid": args.grid,
        "spearman_mean": round(float(np.nanmean(rhos)), 4),
        "spearman_median": round(float(np.nanmedian(rhos)), 4),
        "iou_mean": round(float(ious.mean()), 4),
        "n_positive_corr": int((rhos > 0).sum()),
        "rows": rows,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2),
                                          encoding="utf-8")

    print("\n" + "=" * 56)
    print("遮挡 vs Grad-CAM 一致性")
    print(f"  样本数          = {len(rows)}")
    print(f"  Spearman 均值   = {np.nanmean(rhos):+.3f}   >0.5 才算「两者说的是同一件事」")
    print(f"  Spearman 中位   = {np.nanmedian(rhos):+.3f}")
    print(f"  前10%区域 IoU   = {ious.mean():.3f}   (随机约 0.05)")
    print(f"  正相关样本数    = {(rhos > 0).sum()} / {len(rows)}")
    print("=" * 56)
    print(f"\n三栏对比图（原图 | Grad-CAM | 遮挡）：{out_dir.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
