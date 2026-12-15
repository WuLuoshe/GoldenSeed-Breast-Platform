"""双阶段（coarse-to-fine）分类：一个骨干 + 两个头。

文献依据：BMC Oral Health 2025 在同一份 1,348 张数据集上发现双阶段优于单阶段
（F1 0.9032 vs 0.8698）。

结构：
    头 A（二分类）：正常 vs 异常（全部样本参与）
    头 B（四分类）：OLK / OLP / OSF / OCA（只在异常样本上算损失）

推理：
    p(异常) < 0.5 → 判正常
    否则 → 用头 B 的四分类结果

初始化：骨干来自 models/current/best.pt（v1.3），两个头重新随机初始化。

用法：
    python src/step6_dualtask.py --seed 0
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
from step2_finetune import OralDS, set_unfreeze      # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
HIGH_RISK = {2, 4, 5}
ABNORMAL_CLASSES = [2, 3, 4, 5]          # 头 B 的 4 类


class TwoStageNet(nn.Module):
    def __init__(self, backbone):
        super().__init__()
        self.backbone = backbone
        nf = backbone.num_features
        self.bin = nn.Sequential(nn.LayerNorm(nf), nn.Linear(nf, 2))
        self.sub = nn.Sequential(nn.LayerNorm(nf), nn.Linear(nf, 4))
        self.risk = nn.Sequential(nn.LayerNorm(nf), nn.Linear(nf, 2))

    def forward(self, x):
        f = self.backbone(x)
        return self.bin(f), self.sub(f), self.risk(f)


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
    PB, PS, PR, Y = [], [], [], []
    for x, y, _ in loader:
        x = x.to(device, non_blocking=True)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            lb, ls, lr = model(x)
        PB.append(torch.softmax(lb.float(), 1)[:, 1].cpu().numpy())
        PS.append(torch.softmax(ls.float(), 1).cpu().numpy())
        PR.append(torch.softmax(lr.float(), 1)[:, 1].cpu().numpy())
        Y.append(y.numpy())
    return np.concatenate(PB), np.vstack(PS), np.concatenate(PR), np.concatenate(Y)


def combine(pb: np.ndarray, ps: np.ndarray) -> np.ndarray:
    """两阶段合并成 0-based 五分类预测。"""
    pred = np.full(len(pb), 0)                       # 默认 Normal
    ab = pb >= 0.5
    if ab.any():
        pred[ab] = np.array(ABNORMAL_CLASSES)[ps[ab].argmax(1)] - 1
    return pred


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--init", default="models/current/best.pt")
    ap.add_argument("--size", type=int, default=384)
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--patience", type=int, default=6)
    ap.add_argument("--lr-head", type=float, default=5e-4)
    ap.add_argument("--lr-bb", type=float, default=3e-5)
    ap.add_argument("--unfreeze", type=int, default=2)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    torch.manual_seed(args.seed); np.random.seed(args.seed)
    torch.cuda.manual_seed_all(args.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"

    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]
    print(f"自有数据：train {len(splits['train'])} / val {len(splits['val'])} / test {len(splits['test'])}")

    ck = torch.load(args.init, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    bb.load_state_dict({k[len("backbone."):]: v for k, v in ck["state_dict"].items()
                        if k.startswith("backbone.")}, strict=True)
    model = TwoStageNet(bb).to(device)
    set_unfreeze(bb, args.unfreeze)
    print(f"骨干初始化自 {Path(args.init).parent.name}，两个新头随机初始化")

    mean, std = ck["mean"], ck["std"]
    train_tf, val_tf = build_tfs(args.size, mean, std)
    dl_tr = DataLoader(OralDS(items, splits["train"], train_tf), batch_size=args.bs,
                       shuffle=True, num_workers=args.workers, pin_memory=True, drop_last=True)
    dl_va = DataLoader(OralDS(items, splits["val"], val_tf), batch_size=args.bs,
                       shuffle=False, num_workers=args.workers, pin_memory=True)
    dl_te = DataLoader(OralDS(items, splits["test"], val_tf), batch_size=args.bs,
                       shuffle=False, num_workers=args.workers, pin_memory=True)

    head_params = [p for n, p in model.named_parameters() if not n.startswith("backbone.")]
    bb_params = [p for n, p in model.named_parameters() if n.startswith("backbone.") and p.requires_grad]
    opt = torch.optim.AdamW([{"params": head_params, "lr": args.lr_head},
                             {"params": bb_params, "lr": args.lr_bb}], weight_decay=0.05)
    steps = len(dl_tr)
    total, warm = args.epochs * steps, 2 * steps
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, s / max(1, warm)) * 0.5 *
        (1 + np.cos(np.pi * max(0, s - warm) / max(1, total - warm))))
    ce = nn.CrossEntropyLoss(label_smoothing=0.1)

    best, best_ep, best_state = -1, -1, None
    t0 = time.time()
    for ep in range(1, args.epochs + 1):
        model.train(); run = 0.0
        for x, y, _ in dl_tr:
            x, y = x.to(device, non_blocking=True), y.to(device, non_blocking=True)
            is_ab = (y != 0)
            y4 = torch.full_like(y, -100)
            for i, c in enumerate(ABNORMAL_CLASSES):
                y4[y == c - 1] = i
            yr = torch.where(torch.isin(y, torch.tensor([c - 1 for c in HIGH_RISK], device=device)),
                             torch.ones_like(y), torch.zeros_like(y))
            opt.zero_grad(set_to_none=True)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                lb, ls, lr = model(x)
                loss = (ce(lb, is_ab.long())
                        + ce(ls, y4) * (1.0 if is_ab.any() else 0.0)
                        + 0.3 * ce(lr, yr))
            loss.backward(); opt.step(); sched.step()
            run += float(loss.item())
        pb, ps, pr, yv = evaluate(model, dl_va, device)
        pred = combine(pb, ps)
        f1 = f1_score(yv, pred, average="macro")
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

    pb, ps, pr, yv = evaluate(model, dl_te, device)
    pred = combine(pb, ps)
    y5 = yv + 1
    f1_te = float(f1_score(y5, pred + 1, average="macro"))
    rec = recall_score(y5, pred + 1, average=None, labels=[1, 2, 3, 4, 5], zero_division=0)
    auc = float(roc_auc_score(np.isin(y5, list(HIGH_RISK)).astype(int), pr))
    oca_pre = int(sum(1 for a, b in zip(y5, pred + 1) if a == 5 and b in (2, 3, 4)))

    print("\n" + "=" * 56)
    print(f"双阶段分类   最优 epoch {best_ep}")
    print(f"  自有测试集 macro-F1 = {f1_te:.4f}   （对照 v1.3 = 0.8538）")
    print(f"  高风险 AUROC        = {auc:.4f}")
    print(f"  逐类召回: " + "  ".join(f"{NAMES[c]}={rec[i]:.2f}" for i, c in enumerate([1, 2, 3, 4, 5])))
    print(f"  癌→癌前             = {oca_pre}/{int((y5 == 5).sum())}")
    print(f"  训练 {train_min:.1f} min")
    print("=" * 56)

    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    out = ROOT / "runs" / "dualtask" / f"seed{args.seed}_{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps({
        "mode": "dualtask", "seed": args.seed, "init": args.init,
        "test_macro_f1": f1_te, "risk_auroc": auc,
        "per_class_recall": {NAMES[c]: float(rec[i]) for i, c in enumerate([1, 2, 3, 4, 5])},
        "oca_as_precancer": oca_pre, "train_minutes": round(train_min, 2),
        "best_epoch": best_ep,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    torch.save({"state_dict": best_state, "arch": ck["arch"], "size": args.size,
                "mean": list(mean), "std": list(std), "letterbox": True,
                "val_macro_f1": best, "two_stage": True}, out / "best.pt")
    print(f"已保存 {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
