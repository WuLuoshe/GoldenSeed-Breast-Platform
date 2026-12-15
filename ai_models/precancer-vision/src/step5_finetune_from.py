"""方案 B：合并数据预训练 → 自有数据微调。

思路：SMART-OM 的 2,282 张让骨干学到更多真实社区拍摄的口腔图像特征，
但不让它的标签分布（Normal 占 87%、没有 OLP）打乱我们五类的平衡。
所以只在它上面预训练，然后回到自有 939 张上做最终微调。

用法：
    python src/step5_finetune_from.py --init runs/merged/merged-sqrt_seed0_xxx/best.pt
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
from torch.utils.data import DataLoader
from torchvision import transforms as T
from torchvision.transforms import RandAugment

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from step2_finetune import DualHead, set_unfreeze, OralDS, BACKBONES   # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
HIGH_RISK = {2, 4, 5}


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
    ap.add_argument("--init", required=True, help="合并预训练得到的 best.pt")
    ap.add_argument("--size", type=int, default=384)
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--epochs", type=int, default=25)
    ap.add_argument("--patience", type=int, default=6)
    ap.add_argument("--lr-head", type=float, default=5e-4)
    ap.add_argument("--lr-bb", type=float, default=3e-5)
    ap.add_argument("--unfreeze", type=int, default=2)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--warm-epochs", type=float, default=2.0)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    torch.manual_seed(args.seed); np.random.seed(args.seed)
    torch.cuda.manual_seed_all(args.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"

    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]
    print(f"自有数据：train {len(splits['train'])} / val {len(splits['val'])} / test {len(splits['test'])}")

    ck = torch.load(args.init, map_location="cpu", weights_only=False)
    arch = ck["arch"]
    bb = timm.create_model(arch, pretrained=False, num_classes=0, dynamic_img_size=True)
    model = DualHead(bb, bb.num_features)
    model.load_state_dict(ck["state_dict"])
    model.to(device)
    set_unfreeze(bb, args.unfreeze)
    print(f"从 {Path(args.init).parent.name} 初始化（该权重在合并数据上训练过）")

    mean, std = ck.get("mean"), ck.get("std")
    train_tf, val_tf = build_tfs(args.size, mean, std)
    dl_tr = DataLoader(OralDS(items, splits["train"], train_tf), batch_size=args.bs,
                       shuffle=True, num_workers=args.workers, pin_memory=True, drop_last=True)
    dl_va = DataLoader(OralDS(items, splits["val"], val_tf), batch_size=args.bs,
                       shuffle=False, num_workers=args.workers, pin_memory=True)
    dl_te = DataLoader(OralDS(items, splits["test"], val_tf), batch_size=args.bs,
                       shuffle=False, num_workers=args.workers, pin_memory=True)

    head_ids = {id(p) for n, p in model.named_parameters() if n.startswith(("five", "risk"))}
    head = [p for p in model.parameters() if id(p) in head_ids]
    bbp = [p for p in model.parameters() if p.requires_grad and id(p) not in head_ids]
    opt = torch.optim.AdamW([{"params": head, "lr": args.lr_head},
                             {"params": bbp, "lr": args.lr_bb}], weight_decay=0.05)
    steps = len(dl_tr)
    total = args.epochs * steps
    warm = max(1, int(args.warm_epochs * steps))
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
    print(f"方案B：合并预训练 + 自有微调   最优 epoch {best_ep}")
    print(f"  自有测试集 macro-F1 = {f1_te:.4f}   （对照：仅自有 letterbox = 0.8469）")
    print(f"  高风险 AUROC        = {auc:.4f}")
    print(f"  逐类召回: " + "  ".join(f"{NAMES[c]}={rec[i]:.2f}" for i, c in enumerate([1, 2, 3, 4, 5])))
    print(f"  癌→癌前             = {oca_pre}/{int((y5 == 5).sum())}")
    print(f"  训练 {train_min:.1f} min")
    print("=" * 56)

    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    out = ROOT / "runs" / "planB" / f"seed{args.seed}_{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps({
        "mode": "planB", "init": str(args.init), "seed": args.seed,
        "test_macro_f1": f1_te, "risk_auroc": auc,
        "per_class_recall": {NAMES[c]: float(rec[i]) for i, c in enumerate([1, 2, 3, 4, 5])},
        "oca_as_precancer": oca_pre, "train_minutes": round(train_min, 2),
        "best_epoch": best_ep,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    torch.save({"state_dict": best_state, "arch": arch, "size": args.size,
                "mean": list(mean), "std": list(std), "letterbox": True,
                "val_macro_f1": best}, out / "best.pt")
    print(f"已保存 {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
