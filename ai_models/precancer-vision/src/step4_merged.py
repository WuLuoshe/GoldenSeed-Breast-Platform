"""在合并数据集（自有 + SMART-OM）上训练，带类别平衡采样。

用法：
    python src/step4_merged.py --seed 0 --balance sqrt
    python src/step4_merged.py --seed 0 --balance none    # 对照组（不平衡）
"""
from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
import sys

import numpy as np
import torch
import torch.nn as nn
import timm
from PIL import Image
from sklearn.metrics import f1_score, recall_score, roc_auc_score
from torch.utils.data import DataLoader, Dataset, WeightedRandomSampler
from torchvision import transforms as T
from torchvision.transforms import RandAugment

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from step2_finetune import DualHead, set_unfreeze, BACKBONES      # noqa: E402

MERGED = ROOT / "datasets" / "merged" / "index.json"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
HIGH_RISK = {2, 4, 5}


class MergedDS(Dataset):
    def __init__(self, items, roots, indices, tf):
        self.items, self.roots, self.idx, self.tf = items, roots, indices, tf

    def __len__(self):
        return len(self.idx)

    def __getitem__(self, i):
        it = self.items[self.idx[i]]
        p = Path(self.roots[it["root"]]) / it["path"]
        return self.tf(Image.open(p).convert("RGB")), it["label"] - 1, it["path"]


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
    ap.add_argument("--backbone", default="dinov3-b", choices=list(BACKBONES))
    ap.add_argument("--size", type=int, default=384)
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--patience", type=int, default=8)
    ap.add_argument("--lr-head", type=float, default=1e-3)
    ap.add_argument("--lr-bb", type=float, default=1e-4)
    ap.add_argument("--unfreeze", type=int, default=2)
    ap.add_argument("--balance", default="sqrt", choices=["none", "sqrt", "full"])
    ap.add_argument("--index", default="datasets/merged/index.json")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    torch.manual_seed(args.seed); np.random.seed(args.seed)
    torch.cuda.manual_seed_all(args.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"

    d = json.loads((ROOT / args.index).read_text(encoding="utf-8"))
    items, roots, splits = d["items"], d["roots"], d["splits"]
    tr_idx, va_idx, te_idx = splits["train"], splits["val"], splits["test"]

    cnt = Counter(items[i]["label"] for i in tr_idx)
    print(f"训练集 {len(tr_idx)} 张：" + "  ".join(f"{NAMES[c]}={cnt[c]}" for c in [1, 2, 3, 4, 5]))
    print(f"验证 {len(va_idx)} / 测试 {len(te_idx)}（后两者全部来自自有数据）")

    arch = BACKBONES[args.backbone]
    bb = timm.create_model(arch, pretrained=True, num_classes=0, dynamic_img_size=True)
    model = DualHead(bb, bb.num_features).to(device)
    set_unfreeze(bb, args.unfreeze)
    n_tr = sum(p.numel() for p in model.parameters() if p.requires_grad)
    cfg = timm.data.resolve_model_data_config(bb)
    mean, std = cfg.get("mean"), cfg.get("std")
    train_tf, val_tf = build_tfs(args.size, mean, std)

    ds_tr = MergedDS(items, roots, tr_idx, train_tf)
    if args.balance == "none":
        sampler = None
    else:
        w = []
        for i in tr_idx:
            c = items[i]["label"]
            f = 1.0 / cnt[c]
            w.append(f if args.balance == "full" else f ** 0.5)
        sampler = WeightedRandomSampler(torch.tensor(w, dtype=torch.double),
                                        num_samples=len(tr_idx), replacement=True)
    dl_tr = DataLoader(ds_tr, batch_size=args.bs, sampler=sampler,
                       shuffle=(sampler is None), num_workers=args.workers,
                       pin_memory=True, drop_last=True)
    dl_va = DataLoader(MergedDS(items, roots, va_idx, val_tf), batch_size=args.bs,
                       shuffle=False, num_workers=args.workers, pin_memory=True)
    dl_te = DataLoader(MergedDS(items, roots, te_idx, val_tf), batch_size=args.bs,
                       shuffle=False, num_workers=args.workers, pin_memory=True)

    head_ids = {id(p) for n, p in model.named_parameters() if n.startswith(("five", "risk"))}
    head = [p for p in model.parameters() if id(p) in head_ids]
    bbp = [p for p in model.parameters() if p.requires_grad and id(p) not in head_ids]
    opt = torch.optim.AdamW([{"params": head, "lr": args.lr_head},
                             {"params": bbp, "lr": args.lr_bb}], weight_decay=0.05)
    steps = len(dl_tr)
    total = args.epochs * steps
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, s / max(1, 3 * steps)) * 0.5 *
                                              (1 + np.cos(np.pi * max(0, s - 3 * steps) / max(1, total - 3 * steps))))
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

    if len(te_idx) == 0:
        f1_te = auc = float("nan")
        rec = np.zeros(5)
        oca_pre = 0
        y5 = np.array([])
    else:
        p5, pr, yv = evaluate(model, dl_te, device)      # 自有测试集，从未参与训练
        pred = p5.argmax(1) + 1
        y5 = yv + 1
        f1_te = float(f1_score(y5, pred, average="macro"))
        rec = recall_score(y5, pred, average=None, labels=[1, 2, 3, 4, 5], zero_division=0)
        auc = float(roc_auc_score(np.isin(y5, list(HIGH_RISK)).astype(int), pr))
        oca_pre = int(sum(1 for a, b in zip(y5, pred) if a == 5 and b in (2, 3, 4)))

    print("\n" + "=" * 56)
    print(f"合并训练（{args.balance} 平衡）  最优 epoch {best_ep}")
    if len(te_idx) == 0:
        print("  （无测试集，仅预训练）  验证集最优 macro-F1 = " + f"{best:.4f}")
    else:
        print(f"  自有测试集 macro-F1 = {f1_te:.4f}")
        print(f"  高风险 AUROC        = {auc:.4f}")
        print(f"  逐类召回: " + "  ".join(f"{NAMES[c]}={rec[i]:.2f}" for i, c in enumerate([1, 2, 3, 4, 5])))
        print(f"  癌→癌前             = {oca_pre}/{int((y5 == 5).sum())}")
    print(f"  训练 {train_min:.1f} min")
    print("=" * 56)

    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    tag = f"merged-{args.balance}"
    out = ROOT / "runs" / "merged" / f"{tag}_seed{args.seed}_{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps({
        "mode": f"merged_{args.balance}", "seed": args.seed, "arch": arch, "size": args.size,
        "test_macro_f1": f1_te, "risk_auroc": auc,
        "per_class_recall": {NAMES[c]: float(rec[i]) for i, c in enumerate([1, 2, 3, 4, 5])},
        "oca_as_precancer": oca_pre, "n_train": len(tr_idx),
        "train_minutes": round(train_min, 2), "best_epoch": best_ep,
        "balance": args.balance,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    torch.save({"state_dict": best_state, "arch": arch, "size": args.size,
                "mean": list(mean), "std": list(std), "letterbox": True,
                "val_macro_f1": best}, out / "best.pt")
    print(f"已保存 {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
