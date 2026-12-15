"""二阶段模型的「第一阶段」：专门训一个「口腔癌 vs 其余」的二分类器。

动机：五分类 softmax 里，OCA 和癌前病变在抢同一份概率，导致"癌被判成癌前"
（外部/内部都有 17% 左右）。单独训一个二分类头，可以让"是不是癌"这件事
由专门的模型回答，而不是五分类 argmax 的副产物。

产物：best_oca.pt，推理时与五分类模型组合使用。

用法：
    python src/step2_oca_binary.py --backbone dinov3-b --seed 0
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
from PIL import Image
from sklearn.metrics import roc_auc_score, roc_curve, recall_score
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from step2_finetune import OralDS, build_tfs, set_unfreeze, BACKBONES   # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
OCA = 5


class OcaNet(nn.Module):
    def __init__(self, backbone, dim, drop=0.2):
        super().__init__()
        self.backbone = backbone
        self.drop = nn.Dropout(drop)
        self.head = nn.Linear(dim, 2)

    def forward(self, x):
        return self.head(self.drop(self.backbone(x)))


@torch.no_grad()
def evaluate(model, loader, device):
    model.eval()
    P, Y = [], []
    for x, y, _ in loader:
        x = x.to(device, non_blocking=True)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            logits = model(x)
        P.append(torch.softmax(logits.float(), 1)[:, 1].cpu().numpy())
        Y.append((y.numpy() + 1 == OCA).astype(int))
    return np.concatenate(P), np.concatenate(Y)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backbone", default="dinov3-b", choices=list(BACKBONES))
    ap.add_argument("--size", type=int, default=384)
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--epochs", type=int, default=50)
    ap.add_argument("--patience", type=int, default=10)
    ap.add_argument("--warmup", type=int, default=5)
    ap.add_argument("--lr-head", type=float, default=1e-3)
    ap.add_argument("--lr-bb", type=float, default=1e-4)
    ap.add_argument("--wd", type=float, default=0.05)
    ap.add_argument("--unfreeze", type=int, default=2)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--letterbox", action="store_true")
    args = ap.parse_args()

    torch.manual_seed(args.seed); np.random.seed(args.seed)
    torch.cuda.manual_seed_all(args.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"

    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]

    arch = BACKBONES[args.backbone]
    print(f"[1/4] 加载 {arch}")
    bb = timm.create_model(arch, pretrained=True, num_classes=0, dynamic_img_size=True)
    model = OcaNet(bb, bb.num_features).to(device)
    set_unfreeze(bb, args.unfreeze)
    n_tr = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"      可训练 {n_tr/1e6:.2f}M")

    cfg = timm.data.resolve_model_data_config(bb)
    mean, std = cfg.get("mean"), cfg.get("std")
    train_tf, val_tf = build_tfs(args.size, mean, std, letterbox=args.letterbox)
    dl_tr = DataLoader(OralDS(items, splits["train"], train_tf), batch_size=args.bs,
                       shuffle=True, num_workers=args.workers, pin_memory=True, drop_last=True)
    dl_va = DataLoader(OralDS(items, splits["val"], val_tf), batch_size=args.bs,
                       shuffle=False, num_workers=args.workers, pin_memory=True)

    head_p = [p for n, p in model.named_parameters() if n.startswith("head")]
    bb_p = [p for n, p in model.named_parameters() if p.requires_grad and not n.startswith("head")]
    opt = torch.optim.AdamW([{"params": head_p, "lr": args.lr_head},
                             {"params": bb_p, "lr": args.lr_bb}], weight_decay=args.wd)
    steps = len(dl_tr)
    total, warm = args.epochs * steps, args.warmup * steps

    def lr_fn(s):
        if s < warm:
            return s / max(warm, 1)
        prog = (s - warm) / max(total - warm, 1)
        return 0.5 * (1 + np.cos(np.pi * prog))

    sched = torch.optim.lr_scheduler.LambdaLR(opt, lr_fn)
    ce = nn.CrossEntropyLoss(label_smoothing=0.1)

    # 类平衡：OCA 只占 ~20%，给正类加权
    n_oca = sum(1 for i in splits["train"] if items[i]["label"] == OCA)
    n_all = len(splits["train"])
    w_pos = (n_all - n_oca) / max(n_oca, 1)
    ce = nn.CrossEntropyLoss(weight=torch.tensor([1.0, w_pos]).to(device), label_smoothing=0.1)
    print(f"      训练集 OCA {n_oca}/{n_all}，正类权重 {w_pos:.2f}")

    print(f"[2/4] 训练 {args.epochs} epoch（早停 {args.patience}）")
    best_auc, best_ep, best_state, hist = -1, -1, None, []
    t0 = time.time()
    for ep in range(1, args.epochs + 1):
        model.train(); run = 0.0
        for x, y, _ in dl_tr:
            x = x.to(device, non_blocking=True)
            yb = (y.to(device) + 1 == OCA).long()
            opt.zero_grad(set_to_none=True)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                loss = ce(model(x), yb)
            loss.backward(); opt.step(); sched.step()
            run += loss.item()
        p, yv = evaluate(model, dl_va, device)
        auc = float(roc_auc_score(yv, p))
        hist.append({"epoch": ep, "loss": round(run / steps, 4), "val_auroc": round(auc, 4)})
        mark = ""
        if auc > best_auc:
            best_auc, best_ep = auc, ep
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            mark = "  *"
        print(f"      ep{ep:>3} loss={run/steps:.3f} val_auroc={auc:.4f}{mark}", flush=True)
        if ep - best_ep >= args.patience:
            print("      早停"); break

    train_min = (time.time() - t0) / 60
    model.load_state_dict(best_state)
    p, yv = evaluate(model, dl_va, device)
    fpr, tpr, _ = roc_curve(yv, p)
    i = int(np.argmin(np.abs(fpr - 0.10)))
    rec = recall_score(yv, p >= 0.5, zero_division=0)

    print("\n" + "=" * 52)
    print(f"OCA 二分类 @ {args.size}  最优 epoch {best_ep}")
    print(f"  验证集 AUROC      = {roc_auc_score(yv, p):.4f}")
    print(f"  特异度90%时召回   = {tpr[i]:.4f}")
    print(f"  阈值0.5时召回     = {rec:.4f}")
    print(f"  训练 {train_min:.1f} min")
    print("=" * 52)

    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    out = ROOT / "runs" / "01" / f"oca-binary-{args.backbone}" / "binary" / f"seed{args.seed}_{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps({
        "model": arch, "mode": "oca_binary", "seed": args.seed, "size": args.size,
        "val_auroc": float(roc_auc_score(yv, p)), "val_recall_at_spec90": float(tpr[i]),
        "train_minutes": round(train_min, 2), "best_epoch": best_ep,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(out / "history.csv", "w", encoding="utf-8") as f:
        f.write("epoch,loss,val_auroc\n")
        for h in hist:
            f.write(f"{h['epoch']},{h['loss']},{h['val_auroc']}\n")
    torch.save({"state_dict": best_state, "arch": arch, "size": args.size,
                "mean": list(mean), "std": list(std), "best_epoch": best_ep,
                "letterbox": bool(args.letterbox),
                "val_auroc": float(roc_auc_score(yv, p))}, out / "best_oca.pt")
    print(f"权重：{(out / 'best_oca.pt').relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
