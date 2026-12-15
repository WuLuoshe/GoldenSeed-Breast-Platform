"""5 折交叉验证：每折从 SMART 预训练权重微调，在留出折上评估。

为什么这样设计：
- 预训练只用 SMART（外部数据），不含自有图像 → 无 CV 泄漏
- 每折的训练/验证/测试按 pHash 簇隔离
- 报告 5 折的均值 ± 标准差，以及每类召回

用法：
    python src/step8_cv.py --init runs/merged/<smart_pretrain>/best.pt
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path
import sys

import numpy as np
import torch
import torch.nn as nn
import timm
from sklearn.metrics import f1_score, recall_score, roc_auc_score
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms as T
from torchvision.transforms import RandAugment
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from step2_finetune import DualHead, set_unfreeze      # noqa: E402

FOLDS = ROOT / "datasets" / "cv5" / "folds.json"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
HIGH_RISK = {2, 4, 5}
IMG = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"


class DS(Dataset):
    def __init__(self, items, idx, tf):
        self.items, self.idx, self.tf = items, idx, tf

    def __len__(self):
        return len(self.idx)

    def __getitem__(self, i):
        it = self.items[self.idx[i]]
        return self.tf(Image.open(IMG / it["path"]).convert("RGB")), it["label"] - 1, it["path"]


def build_tfs(size, mean, std):
    tr = T.Compose([
        T.RandomResizedCrop(size, scale=(0.7, 1.0), ratio=(0.85, 1.18)),
        T.RandomHorizontalFlip(0.5),
        RandAugment(num_ops=2, magnitude=9),
        T.ColorJitter(0.3, 0.3, 0.3, 0.02),
        T.ToTensor(), T.Normalize(mean, std), T.RandomErasing(p=0.25),
    ])
    va = T.Compose([T.Resize(int(size * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                    T.CenterCrop(size), T.ToTensor(), T.Normalize(mean, std)])
    return tr, va


@torch.no_grad()
def evaluate(model, loader, device):
    model.eval()
    P5, PR, Y = [], [], []
    for x, y, _ in loader:
        x = x.to(device, non_blocking=True)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            l5, l2 = model(x)
        P5.append(torch.softmax(l5.float(), 1).cpu().numpy())
        PR.append(torch.softmax(l2.float(), 1)[:, 1].cpu().numpy())
        Y.append(y.numpy())
    return np.vstack(P5), np.concatenate(PR), np.concatenate(Y)


def run_fold(d, fold, ck, args, device):
    items = d["items"]
    tr_idx = fold["train"]
    va_idx = fold["val"]
    te_idx = fold["test"]

    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    model = DualHead(bb, bb.num_features)
    model.load_state_dict(ck["state_dict"])
    model.to(device)
    set_unfreeze(bb, args.unfreeze)
    mean, std = ck["mean"], ck["std"]
    tr_tf, va_tf = build_tfs(args.size, mean, std)

    dl_tr = DataLoader(DS(items, tr_idx, tr_tf), batch_size=args.bs, shuffle=True,
                       num_workers=args.workers, pin_memory=True, drop_last=True)
    dl_va = DataLoader(DS(items, va_idx, va_tf), batch_size=args.bs, shuffle=False,
                       num_workers=args.workers, pin_memory=True)
    dl_te = DataLoader(DS(items, te_idx, va_tf), batch_size=args.bs, shuffle=False,
                       num_workers=args.workers, pin_memory=True)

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
        if f1 > best:
            best, best_ep = f1, ep
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
        print(f"   fold{fold['fold']} ep{ep:>3} loss={run/steps:.3f} val_f1={f1:.4f}", flush=True)
        if ep - best_ep >= args.patience:
            break

    model.load_state_dict(best_state)
    p5, pr, yv = evaluate(model, dl_te, device)
    y5, pred = yv + 1, p5.argmax(1) + 1
    rec = recall_score(y5, pred, average=None, labels=[1, 2, 3, 4, 5], zero_division=0)
    return {
        "fold": fold["fold"],
        "test_macro_f1": float(f1_score(y5, pred, average="macro")),
        "test_auc": float(roc_auc_score(np.isin(y5, list(HIGH_RISK)).astype(int), pr)),
        "per_class_recall": {NAMES[c]: float(rec[i]) for i, c in enumerate([1, 2, 3, 4, 5])},
        "oca_as_precancer": int(sum(1 for a, b in zip(y5, pred) if a == 5 and b in (2, 3, 4))),
        "n_oca": int((y5 == 5).sum()),
        "best_epoch": best_ep,
        "val_f1": float(best),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--init", required=True)
    ap.add_argument("--size", type=int, default=384)
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--epochs", type=int, default=25)
    ap.add_argument("--patience", type=int, default=6)
    ap.add_argument("--lr-head", type=float, default=5e-4)
    ap.add_argument("--lr-bb", type=float, default=3e-5)
    ap.add_argument("--unfreeze", type=int, default=2)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--from-fold", type=int, default=0)
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    d = json.loads(FOLDS.read_text(encoding="utf-8"))
    ck = torch.load(args.init, map_location="cpu", weights_only=False)

    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    out_dir = ROOT / "runs" / "cv5" / stamp
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"CV 初始化：{Path(args.init).parent.name}   输出：{out_dir.relative_to(ROOT)}")

    results = []
    for fold in d["folds"]:
        if fold["fold"] < args.from_fold:
            continue
        t0 = time.time()
        r = run_fold(d, fold, ck, args, device)
        r["minutes"] = round((time.time() - t0) / 60, 1)
        results.append(r)
        print(f"\n>>> fold{fold['fold']}: F1={r['test_macro_f1']:.4f}  "
              f"AUROC={r['test_auc']:.4f}  用时 {r['minutes']} min\n", flush=True)
        (out_dir / f"fold{fold['fold']}.json").write_text(
            json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")

    f1s = [r["test_macro_f1"] for r in results]
    aucs = [r["test_auc"] for r in results]
    print("=" * 60)
    print(f"5 折 CV：macro-F1 = {np.mean(f1s):.4f} ± {np.std(f1s):.4f}")
    print(f"         AUROC    = {np.mean(aucs):.4f} ± {np.std(aucs):.4f}")
    for c in [1, 2, 3, 4, 5]:
        v = [r["per_class_recall"][NAMES[c]] for r in results]
        print(f"         {NAMES[c]:<7} 召回 {np.mean(v):.3f} ± {np.std(v):.3f}")
    print("=" * 60)
    (out_dir / "summary.json").write_text(json.dumps({
        "f1_mean": float(np.mean(f1s)), "f1_std": float(np.std(f1s)),
        "auc_mean": float(np.mean(aucs)), "auc_std": float(np.std(aucs)),
        "folds": results, "init": args.init,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"已保存 {out_dir.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
