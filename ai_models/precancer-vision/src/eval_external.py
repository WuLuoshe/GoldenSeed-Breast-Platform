"""外部数据集验证：在别的医院/人群的数据上测"癌 vs 非癌"。

⚠️ 只能做"癌 vs 非癌"这一种映射。
BMIOCD 的"非癌"含溃疡、良性肿瘤、囊肿、健康黏膜，我们的 OLK/OSF 在它那里没有对应类别，
硬套五分类是错的。所以这里只评 OCA-vs-rest。

目录结构支持两种：
  A) 子目录即类别：root/Cancer/**, root/Non_Cancer/**
  B) 带标签的 csv：--csv labels.csv，两列 filename,label（label: 1=癌, 0=非癌）

用法：
    # 目录式
    python src/eval_external.py --ckpt runs/01/.../best.pt --root external/BMIOCD

    # csv 式
    python src/eval_external.py --ckpt runs/01/.../best.pt --root external/BMIOCD --csv labels.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np
import torch
import timm
from PIL import Image
from sklearn.metrics import roc_auc_score, roc_curve
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from predict import DualHead            # noqa: E402

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
OCA_IDX = 4      # Normal/OLK/OLP/OSF/OCA → OCA 在第 5 位


def load_model(ckpt_path, device):
    ck = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    m = DualHead(bb, bb.num_features)
    m.load_state_dict(ck["state_dict"])
    return m.to(device).eval(), ck


def guess_label(path: Path, root: Path) -> int | None:
    """从目录名/文件名猜标签：含 cancer 且不含 non → 1。"""
    parts = [p.lower() for p in path.relative_to(root).parts]
    joined = " ".join(parts)
    is_non = any(k in joined for k in ("non_cancer", "non-cancer", "noncancer", "nocancer",
                                       "benign", "healthy", "normal", "non"))
    is_can = (not is_non) and any(k in joined for k in ("cancer", "carcinoma", "malignant", "oscc"))
    if is_can:
        return 1
    if is_non:
        return 0
    return None


def collect(root: Path, csv_path: Path | None):
    """返回 [(路径, 标签, 机构)]。机构用于分站点统计。"""
    items = []
    if csv_path:
        with open(csv_path, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                fn = row.get("filename") or row.get("file") or row.get("path")
                lb = int(row["label"])
                p = root / fn
                if p.exists():
                    items.append((p, lb, "csv"))
    else:
        for p in sorted(root.rglob("*")):
            if p.is_file() and p.suffix.lower() in IMG_EXT:
                lb = guess_label(p, root)
                if lb is not None:
                    rel = p.relative_to(root)
                    # Dataset/<机构>/<类别>/<文件>
                    site = rel.parts[-3] if len(rel.parts) >= 3 else "all"
                    items.append((p, lb, site))
    return items


def sens_at_spec(y, s, spec=0.90):
    fpr, tpr, _ = roc_curve(y, s)
    i = int(np.argmin(np.abs(fpr - (1 - spec))))
    return float(tpr[i]), float(fpr[i])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--root", required=True, help="外部数据集根目录")
    ap.add_argument("--csv", default=None, help="可选：filename,label 的 csv")
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--out", default=None)
    ap.add_argument("--equalize", action="store_true", help="消除长宽比/清晰度差异：短边缩到512再中心裁剪")
    args = ap.parse_args()

    root = Path(args.root)
    if not root.exists():
        print(f"[X] 目录不存在：{root}")
        return 1

    items = collect(root, Path(args.csv) if args.csv else None)
    if not items:
        print("[X] 没找到带标签的图片。检查目录名是否含 cancer / non_cancer，或用 --csv")
        print(f"    目录：{root}")
        return 1

    cnt = Counter(lb for _, lb, _ in items)
    print(f"样本：{len(items)} 张   癌={cnt.get(1,0)}  非癌={cnt.get(0,0)}")
    if cnt.get(1, 0) == 0 or cnt.get(0, 0) == 0:
        print("[X] 某一类为 0，无法计算 AUROC")
        return 1

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model, ck = load_model(args.ckpt, device)
    size = ck.get("size", 384)
    if args.equalize:
        # 先按短边等比缩放，再中心裁剪：消除原始长宽比的影响
        tf = T.Compose([T.Resize(int(size * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                        T.CenterCrop(size), T.ToTensor(),
                        T.Normalize(ck["mean"], ck["std"])])
    else:
        tf = T.Compose([T.Resize((size, size)), T.ToTensor(),
                        T.Normalize(ck["mean"], ck["std"])])
    print(f"模型：{ck['arch']} @{size}  验证集 F1={ck.get('val_macro_f1'):.4f}\n")

    y, score, prob_risk, sites = [], [], [], []
    with torch.no_grad():
        for st in range(0, len(items), args.bs):
            chunk = items[st:st + args.bs]
            xs = []
            for p, _, _ in chunk:
                xs.append(tf(Image.open(p).convert("RGB")))
            x = torch.stack(xs).to(device)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, l2 = model(x)
            p5 = torch.softmax(l5.float(), 1).cpu().numpy()
            p2 = torch.softmax(l2.float(), 1).cpu().numpy()[:, 1]
            y.extend(lb for _, lb, _ in chunk)
            sites.extend(s for _, _, s in chunk)
            score.extend(p5[:, OCA_IDX])
            prob_risk.extend(p2)

    y = np.array(y)
    score = np.array(score)
    prob_risk = np.array(prob_risk)
    sites = np.array(sites)

    auc_oca = float(roc_auc_score(y, score))
    auc_risk = float(roc_auc_score(y, prob_risk))
    sens, spec = sens_at_spec(y, score, 0.90)
    s50, f50 = sens_at_spec(y, score, 0.50)     # 用 0.5 阈值下的 sens/spec 作对照

    print("=" * 56)
    print("外部验证结果（癌 vs 非癌）")
    print(f"  AUROC（OCA 概率） = {auc_oca:.4f}")
    print(f"  AUROC（风险头）    = {auc_risk:.4f}")
    print(f"  灵敏度@特异度90%   = {sens:.4f}")
    print(f"  特异度50%时灵敏度  = {s50:.4f}")

    # 分机构
    by_site = {}
    if len(set(sites)) > 1:
        print("-" * 56)
        print("  分机构（AUROC / 癌数 / 非癌数）：")
        for st_name in sorted(set(sites)):
            m = sites == st_name
            ys, ss = y[m], score[m]
            n1, n0 = int((ys == 1).sum()), int((ys == 0).sum())
            if n1 and n0:
                a = float(roc_auc_score(ys, ss))
                by_site[st_name] = {"auroc": round(a, 4), "n_cancer": n1, "n_non_cancer": n0}
                print(f"    {st_name:<20} {a:.4f}   ({n1} 癌 / {n0} 非癌)")
            else:
                print(f"    {st_name:<20} 单类，跳过   ({n1} 癌 / {n0} 非癌)")
    print("=" * 56)

    out = Path(args.out) if args.out else (
        ROOT / "runs" / "external" / f"{Path(args.ckpt).parent.parent.parent.name}_{datetime.now():%Y%m%d-%H%M}")
    out.mkdir(parents=True, exist_ok=True)
    (out / "external_metrics.json").write_text(json.dumps({
        "ckpt": str(args.ckpt), "external_root": str(root),
        "n": len(y), "n_cancer": int((y == 1).sum()), "n_non_cancer": int((y == 0).sum()),
        "task": "OCA vs rest",
        "auroc_oca": auc_oca, "auroc_risk": auc_risk,
        "sens_at_spec90": sens, "model": ck.get("arch"), "size": size,
        "by_site": by_site,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存：{out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
