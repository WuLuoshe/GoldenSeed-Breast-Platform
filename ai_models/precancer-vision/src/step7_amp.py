"""频域域泛化增强（Amp）+ 微调。

思路（文献依据）：
    - Frequency-aware domain randomization for single-source DG (2025)
    - The Devil is in the Frequency (IEEE 2025)
    不同"拍摄中心"的差异集中在图像低频幅度谱上。
    把内容图的低频幅度换成另一个域（SMART-OM 手机图）的幅度，
    模型就学会忽略这类风格差异，只依赖结构信息。

做法：
    训练时以 p=0.5 对每张图做 Amp：
        内容 = 自有数据图像
        风格 = 随机一张 SMART-OM 手机图像
        低频幅度替换 beta=0.1

用法：
    python src/step7_amp.py --seed 0
"""
from __future__ import annotations

import argparse
import json
import random
import time
from datetime import datetime
from pathlib import Path
import sys

import numpy as np
import torch
import torch.nn as nn
import timm
from PIL import Image
from sklearn.metrics import f1_score, recall_score, roc_auc_score
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms as T
from torchvision.transforms import RandAugment

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from step2_finetune import DualHead, set_unfreeze      # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
SMART = ROOT / "datasets" / "smart_om" / "raw" / "SMART-OM"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
HIGH_RISK = {2, 4, 5}


def amp(content: torch.Tensor, style: torch.Tensor, beta: float = 0.1) -> torch.Tensor:
    """低频幅度替换。输入 (B,3,H,W) 的 [0,1] 张量。"""
    h, w = content.shape[-2:]
    fc = torch.fft.rfft2(content, norm="ortho")
    fs = torch.fft.rfft2(style, norm="ortho")
    b = max(1, int(beta * min(h, w)))
    fc[:, :, :b, :b] = fs[:, :, :b, :b]
    out = torch.fft.irfft2(fc, s=(h, w), norm="ortho")
    return out.clamp(0, 1)


class AmpDS(Dataset):
    def __init__(self, items, indices, tf, style_paths, p_amp=0.5, train=True):
        self.items, self.idx, self.tf = items, indices, tf
        self.styles, self.p, self.train = style_paths, p_amp, train

    def __len__(self):
        return len(self.idx)

    def __getitem__(self, i):
        it = self.items[self.idx[i]]
        img = Image.open(IMG / it["path"]).convert("RGB")
        x = self.tf(img)
        if self.train and self.styles and random.random() < self.p:
            sp = random.choice(self.styles)
            try:
                s = self.tf(Image.open(sp).convert("RGB"))
                if s.shape == x.shape:
                    x = amp(x.unsqueeze(0), s.unsqueeze(0))[0]
            except Exception:
                pass
        return x, it["label"] - 1, it["path"]


def build_tfs(size, mean, std):
    train_tf = T.Compose([
        T.RandomResizedCrop(size, scale=(0.7, 1.0), ratio=(0.85, 1.18)),
        T.RandomHorizontalFlip(0.5),
        RandAugment(num_ops=2, magnitude=9),
        T.ColorJitter(0.3, 0.3, 0.3, 0.02),
        T.ToTensor(), T.Normalize(mean, std), T.RandomErasing(p=0.25),
    ])
    val_tf = T.Compose([T.Resize(int(size * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                        T.CenterCrop(size), T.ToTensor(), T.Normalize(mean, std)])
    return train_tf, val_tf


@torch.no_grad()
def evaluate(model, loader, device):
    model.eval()
    P5, PR, Y = [], [], []
    for x, y, _ in loader:
        x = x.to(device, non_blocking=True)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            l5, l2 = model(x)
        P5.append(torch.softmax(l5.float(), 1).cpu().numpy())
        PR.append(torch.softmax(l2.float(), 1).cpu().numpy()[:, 1])
        Y.append(y.numpy())
    return np.vstack(P5), np.concatenate(PR), np.concatenate(Y)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--init", default="models/current/best.pt")
    ap.add_argument("--size", type=int, default=384)
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--epochs", type=int, default=25)
    ap.add_argument("--patience", type=int, default=6)
    ap.add_argument("--lr-head", type=float, default=5e-4)
    ap.add_argument("--lr-bb", type=float, default=3e-5)
    ap.add_argument("--p-amp", type=float, default=0.5)
    ap.add_argument("--unfreeze", type=int, default=2)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    random.seed(args.seed); np.random.seed(args.seed); torch.manual_seed(args.seed)
    torch.cuda.manual_seed_all(args.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"

    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]
    styles = [p for p in (SMART / "01. Normal" / "01. Unannotated").rglob("*")
              if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}]
    print(f"自有数据 train {len(splits['train'])}，风格源（SMART 手机图）{len(styles)} 张")

    ck = torch.load(args.init, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    model = DualHead(bb, bb.num_features)
    model.load_state_dict(ck["state_dict"])
    model.to(device)
    set_unfreeze(bb, args.unfreeze)
    mean, std = ck["mean"], ck["std"]

    train_tf, val_tf = build_tfs(args.size, mean, std)
    dl_tr = DataLoader(AmpDS(items, splits["train"], train_tf, styles, args.p_amp),
                       batch_size=args.bs, shuffle=True, num_workers=args.workers,
                       pin_memory=True, drop_last=True)
    dl_va = DataLoader(AmpDS(items, splits["val"], val_tf, None, train=False),
                       batch_size=args.bs, shuffle=False, num_workers=args.workers, pin_memory=True)
    dl_te = DataLoader(AmpDS(items, splits["test"], val_tf, None, train=False),
                       batch_size=args.bs, shuffle=False, num_workers=args.workers, pin_memory=True)

    head_ids = {id(p) for n, p in model.named_parameters() if n.startswith(("five", "risk"))}
    head = [p for p in model.parameters() if id(p) in head_ids]
    bbp = [p for p in model.parameters() if p.requires_grad and id(p) not in head_ids]
    opt = torch.optim.AdamW([{"params": head, "lr": args.lr_head},
                             {"params": bbp, "lr": args.lr_bb}], weight_decay=0.05)
    steps = len(dl_tr)
    total, warm = args.epochs * steps, 2 * steps
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, s / max(1, warm)) * 0.5 *
        (1 + np.cos(np.pi * max(0, s - warm) / max(1, total - warm))))
    ce5 = nn.CrossEntropyLoss(label_smoothing=0.1)
    ce2 = nn.CrossEntropyLoss(label_smoothing=0.1)

    best, best_ep, best_state = -1, -1, None
    t0 = time.time()
    for ep in range(1, args.epochs + 1):
        model.train(); run = 0.0
        for x, y, _ in dl_tr:
            x, y = x.to(device, non_blocking=True), y.to(device, non_blocking=True)
            yr = torch.where(torch.isin(y, torch.tensor([c - 1 for c in HIGH_RISK], device=device)),
                             torch.ones_like(y), torch.zeros_like(y))
            opt.zero_grad(set_to_none=True)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, l2 = model(x)
                loss = ce5(l5, y) + 0.5 * ce2(l2, yr)
            loss.backward(); opt.step(); sched.step()
            run += float(loss.item())
        p5, pr, yv = evaluate(model, dl_va, device)
        f1 = f1_score(yv + 1, p5.argmax(1) + 1, average="macro")
        mark = ""
        if f1 > best:
            best, best_ep = f1, ep
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            mark = "  *"
        print(f"   ep{ep:>3} loss={run/steps:.3f} val_f1={f1:.4f}{mark}", flush=True)
        if ep - best_ep >= args.patience:
            print("   早停"); break

    model.load_state_dict(best_state)
    train_min = (time.time() - t0) / 60

    p5, pr, yv = evaluate(model, dl_te, device)
    pred, y5 = p5.argmax(1) + 1, yv + 1
    f1_te = float(f1_score(y5, pred, average="macro"))
    rec = recall_score(y5, pred, average=None, labels=[1, 2, 3, 4, 5], zero_division=0)
    auc = float(roc_auc_score(np.isin(y5, list(HIGH_RISK)).astype(int), pr))
    oca_pre = int(sum(1 for a, b in zip(y5, pred) if a == 5 and b in (2, 3, 4)))

    print("\n" + "=" * 56)
    print(f"Amp 频域增强   最优 epoch {best_ep}")
    print(f"  自有测试集 macro-F1 = {f1_te:.4f}   （对照 v1.3 = 0.8538）")
    print(f"  高风险 AUROC        = {auc:.4f}")
    print(f"  逐类召回: " + "  ".join(f"{NAMES[c]}={rec[i]:.2f}" for i, c in enumerate([1, 2, 3, 4, 5])))
    print(f"  癌→癌前             = {oca_pre}/{int((y5 == 5).sum())}")
    print(f"  训练 {train_min:.1f} min")
    print("=" * 56)

    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    out = ROOT / "runs" / "amp" / f"seed{args.seed}_{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps({
        "mode": "amp", "seed": args.seed, "init": args.init, "p_amp": args.p_amp,
        "test_macro_f1": f1_te, "risk_auroc": auc,
        "per_class_recall": {NAMES[c]: float(rec[i]) for i, c in enumerate([1, 2, 3, 4, 5])},
        "oca_as_precancer": oca_pre, "train_minutes": round(train_min, 2),
        "best_epoch": best_ep,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    torch.save({"state_dict": best_state, "arch": ck["arch"], "size": args.size,
                "mean": list(mean), "std": list(std), "letterbox": True,
                "val_macro_f1": best}, out / "best.pt")
    print(f"已保存 {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
