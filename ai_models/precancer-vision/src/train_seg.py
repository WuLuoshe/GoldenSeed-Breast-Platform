"""斯里兰卡病灶分割：可行性验证。

目标：用 1,495 张病灶掩膜 + 728 张正常（空掩膜）训练 U-Net，
      看 Dice 能否 > 0.6。达到才值得做后续的 ROI 裁剪 / 注意力监督。

划分：沿用 index.json 的患者级 5 折，fold 0 作测试（113 位患者，未参与训练）。

用法：
    python src/train_seg.py --epochs 20
"""
from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import segmentation_models_pytorch as smp
from PIL import Image, ImageDraw
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "datasets" / "srilanka"
IDX = SRC / "index.json"
ANN = SRC / "Annotation.json"
SIZE = 384


def build_masks() -> dict[str, list[np.ndarray]]:
    """file_name -> 多边形列表（像素坐标）"""
    print("解析 COCO 标注 ...", flush=True)
    an = json.loads(ANN.read_text(encoding="utf-8"))
    id2name = {im["id"]: Path(im["file_name"]).stem for im in an["images"]}
    lesion = {}
    for a in an["annotations"]:
        if a["category_id"] != 1:          # 1 = Lesion
            continue
        fn = id2name[a["image_id"]]
        seg = a.get("segmentation")
        if isinstance(seg, dict):          # RLE，跳过（本数据集未出现）
            continue
        if isinstance(seg, list) and seg and isinstance(seg[0], (int, float)):
            poly = seg                       # 扁平坐标 [x1,y1,x2,y2,...]
            if len(poly) >= 6:
                lesion.setdefault(fn, []).append(
                    np.array(poly, dtype=np.float32).reshape(-1, 2))
        elif isinstance(seg, list):
            for poly in seg:                 # 嵌套多边形
                if isinstance(poly, list) and len(poly) >= 6:
                    lesion.setdefault(fn, []).append(
                        np.array(poly, dtype=np.float32).reshape(-1, 2))
    print(f"  有病灶标注的图：{len(lesion)} 张")
    return lesion


class SegDS(Dataset):
    def __init__(self, items, polys, train: bool):
        self.items, self.polys, self.train = items, polys, train
        self.norm = T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        it = self.items[i]
        img = Image.open(SRC / it["path"]).convert("RGB")
        w, h = img.size
        m = Image.new("L", (w, h), 0)
        d = ImageDraw.Draw(m)
        for pts in self.polys.get(it["image"], []):
            d.polygon([tuple(p) for p in pts], fill=255)

        img = img.resize((SIZE, SIZE), Image.BICUBIC)
        m = m.resize((SIZE, SIZE), Image.NEAREST)
        if self.train and random.random() < 0.5:
            img = img.transpose(Image.FLIP_LEFT_RIGHT)
            m = m.transpose(Image.FLIP_LEFT_RIGHT)

        x = self.norm(T.functional.to_tensor(img))
        y = (T.functional.to_tensor(m) > 0.5).float()
        return x, y, it["image"]


def dice_iou(pred, target, thr=0.5):
    p = (pred > thr).float()
    t = target.float()
    inter = (p * t).sum((1, 2, 3))
    union = ((p + t) > 0).float().sum((1, 2, 3))
    dice = (2 * inter / (p.sum((1, 2, 3)) + t.sum((1, 2, 3)) + 1e-6)).mean().item()
    iou = (inter / (union + 1e-6)).mean().item()
    return dice, iou


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--bs", type=int, default=8)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--out", default="results/seg_srilanka.json")
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    d = json.loads(IDX.read_text(encoding="utf-8"))
    items = [it for it in d["items"] if it["image"] != "N-260-01"]
    polys = build_masks()

    tr = [it for it in items if it["fold"] != 0]
    te = [it for it in items if it["fold"] == 0]
    print(f"训练 {len(tr)}（有病灶 {sum(1 for i in tr if i['image'] in polys)}）"
          f" / 测试 {len(te)}（有病灶 {sum(1 for i in te if i['image'] in polys)}）")

    dl_tr = DataLoader(SegDS(tr, polys, True), batch_size=args.bs, shuffle=True,
                       num_workers=4, pin_memory=True, drop_last=True)
    dl_te = DataLoader(SegDS(te, polys, False), batch_size=args.bs,
                       num_workers=4, pin_memory=True)

    model = smp.Unet(encoder_name="resnet34", encoder_weights="imagenet",
                     in_channels=3, classes=1).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=args.epochs)
    bce = nn.BCEWithLogitsLoss()
    dloss = smp.losses.DiceLoss(mode="binary")

    best_dice, best_state = -1, None
    t0 = time.time()
    for ep in range(1, args.epochs + 1):
        model.train(); run = 0.0
        for x, y, _ in dl_tr:
            x, y = x.to(device), y.to(device)
            opt.zero_grad(set_to_none=True)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                out = model(x)
                loss = bce(out, y) + dloss(out, y)
            loss.backward(); opt.step()
            run += float(loss.item())
        sched.step()
        model.eval()
        ds, iu, nb = 0.0, 0.0, 0
        with torch.no_grad():
            for x, y, _ in dl_te:
                x, y = x.to(device), y.to(device)
                out = model(x)
                dd, ii = dice_iou(torch.sigmoid(out.float()), y)
                ds += dd; iu += ii; nb += 1
        ds /= max(nb, 1); iu /= max(nb, 1)
        mark = ""
        if ds > best_dice:
            best_dice, mark = ds, "  *"
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
        print(f"  ep{ep:>2} loss={run/len(dl_tr):.3f}  test Dice={ds:.3f}  IoU={iu:.3f}{mark}", flush=True)

    print(f"\n最优 Dice = {best_dice:.3f}   训练 {(time.time()-t0)/60:.1f} min")

    # 分「有病灶 / 无病灶」统计
    model.load_state_dict(best_state); model.eval()
    SRC_HAS, SRC_NONE = [], []
    with torch.no_grad():
        for st in range(0, len(te), args.bs):
            chunk = te[st:st + args.bs]
            xs, ys = [], []
            for it in chunk:
                seg = SegDS([it], polys, False)[0]
                xs.append(seg[0]); ys.append(seg[1])
            x = torch.stack(xs).to(device); y = torch.stack(ys).to(device)
            out = torch.sigmoid(model(x).float())
            for i, it in enumerate(chunk):
                dd, ii = dice_iou(out[i:i + 1], y[i:i + 1])
                (SRC_HAS if it["image"] in polys else SRC_NONE).append((dd, ii))

    def stat(name, arr):
        if not arr:
            print(f"  {name}: 无样本"); return None
        a = np.array(arr)
        print(f"  {name} n={len(a)}  Dice={a[:,0].mean():.3f}  IoU={a[:,1].mean():.3f}")
        return {"n": len(a), "dice": float(a[:, 0].mean()), "iou": float(a[:, 1].mean())}

    print("\n分组：")
    r_has = stat("有病灶", SRC_HAS)
    r_none = stat("正常（空掩膜）", SRC_NONE)

    out = ROOT / args.out
    out.write_text(json.dumps({
        "best_dice": best_dice, "has_lesion": r_has, "normal": r_none,
        "epochs": args.epochs, "note": "fold0 测试，患者级隔离",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    torch.save({"state_dict": best_state}, ROOT / "runs" / "seg_srilanka.pt")
    print(f"\n已保存 {out.relative_to(ROOT)} 与 runs/seg_srilanka.pt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
