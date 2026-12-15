"""阶段二：DINOv3 局部解冻微调（双头：五分类 + 高风险）。

用法（在 GoldenSeed-AI-Lab 目录下）：
    $env:HF_ENDPOINT = "https://hf-mirror.com"
    .venv-01\\Scripts\\python.exe src\\step2_finetune.py --backbone dinov3-b --seed 0
    .venv-01\\Scripts\\python.exe src\\step2_finetune.py --backbone dinov3-b --seed 1
    .venv-01\\Scripts\\python.exe src\\step2_finetune.py --backbone dinov3-b --seed 2

    # 针对"癌被判成癌前"的问题，给 OCA 类加权：
    .venv-01\\Scripts\\python.exe src\\step2_finetune.py --backbone dinov3-b --oc-boost 1.5

    # 只解冻最后 1 个 block（更保守）：
    .venv-01\\Scripts\\python.exe src\\step2_finetune.py --unfreeze 1
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import timm
from PIL import Image
from sklearn.metrics import (
    accuracy_score, confusion_matrix, f1_score, recall_score, roc_auc_score,
)
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms as T
from torchvision.transforms import RandAugment

ROOT = Path(__file__).resolve().parent.parent
IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG_ROOT = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"

NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
HIGH_RISK = {2, 4, 5}
OCA_ID = 5

BACKBONES = {
    "dinov3-b": "vit_base_patch16_dinov3",
    "dinov3-l": "vit_large_patch16_dinov3",
}


class OralDS(Dataset):
    def __init__(self, items, indices, tf):
        self.items, self.indices, self.tf = items, indices, tf

    def __len__(self):
        return len(self.indices)

    def __getitem__(self, i):
        it = self.items[self.indices[i]]
        img = Image.open(IMG_ROOT / it["path"]).convert("RGB")
        return self.tf(img), it["label"] - 1, it["path"]   # 标签转 0-based


class BgPerturb:
    """背景扰动增强：随机遮住图像边缘带 / 大块区域。

    动机来自遮挡敏感性审计：模型被发现会利用嘴唇、皮肤、器械反光等
    口腔外信息。训练时把这些区域随机抹掉，逼它依赖腔内结构。

    作用在**归一化之后**的张量上，填充 0.0（等于数据集均值灰）。
    """

    def __init__(self, p_edge: float = 0.6, p_erase: float = 0.5,
                 edge_max: float = 0.22, erase_area=(0.04, 0.22)):
        self.p_edge, self.p_erase = p_edge, p_erase
        self.edge_max = edge_max
        self.erase_area = erase_area

    def __call__(self, x: torch.Tensor) -> torch.Tensor:
        _, H, W = x.shape

        # 1) 随机抹掉一条边缘带（模拟肤色/唇部/背景被遮挡）
        if torch.rand(1).item() < self.p_edge:
            side = int(torch.randint(0, 4, (1,)).item())
            frac = torch.empty(1).uniform_(0.08, self.edge_max).item()
            if side in (0, 1):          # 上 or 下
                h = int(H * frac)
                y0 = 0 if side == 0 else H - h
                x[:, y0:y0 + h, :] = 0.0
            else:                        # 左 or 右
                w = int(W * frac)
                x0 = 0 if side == 2 else W - w
                x[:, :, x0:x0 + w] = 0.0

        # 2) 随机抹掉一个大矩形（不限于边缘，防止模型只盯某一块）
        if torch.rand(1).item() < self.p_erase:
            area = torch.empty(1).uniform_(*self.erase_area).item()
            ratio = torch.empty(1).uniform_(0.5, 2.0).item()
            h = int(H * (area / ratio) ** 0.5)
            w = int(W * (area * ratio) ** 0.5)
            h, w = min(h, H - 1), min(w, W - 1)
            y0 = int(torch.randint(0, H - h, (1,)).item())
            x0 = int(torch.randint(0, W - w, (1,)).item())
            x[:, y0:y0 + h, x0:x0 + w] = 0.0

        return x


def build_tfs(size, mean, std, bg_aug: bool = False, letterbox: bool = False):
    ops = [
        T.RandomResizedCrop(size, scale=(0.7, 1.0), ratio=(0.85, 1.18)),
        T.RandomHorizontalFlip(0.5),
        RandAugment(num_ops=2, magnitude=9),
        T.ColorJitter(0.3, 0.3, 0.3, 0.02),
        T.ToTensor(),
        T.Normalize(mean, std),
    ]
    if bg_aug:
        ops.append(BgPerturb())
    else:
        ops.append(T.RandomErasing(p=0.25))
    train_tf = T.Compose(ops)

    if letterbox:
        # 等比缩放 + 中心裁剪：消除原始长宽比带来的"形变信号"
        val_tf = T.Compose([T.Resize(int(size * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                            T.CenterCrop(size), T.ToTensor(), T.Normalize(mean, std)])
        train_tf = T.Compose([
            T.RandomResizedCrop(size, scale=(0.7, 1.0), ratio=(0.85, 1.18)),
            T.RandomHorizontalFlip(0.5),
            RandAugment(num_ops=2, magnitude=9),
            T.ColorJitter(0.3, 0.3, 0.3, 0.02),
            T.ToTensor(), T.Normalize(mean, std), T.RandomErasing(p=0.25),
        ])
    else:
        val_tf = T.Compose([T.Resize((size, size)), T.ToTensor(), T.Normalize(mean, std)])

    return train_tf, val_tf


class DualHead(nn.Module):
    def __init__(self, backbone, dim, drop=0.2):
        super().__init__()
        self.backbone = backbone
        self.drop = nn.Dropout(drop)
        self.five = nn.Linear(dim, 5)
        self.risk = nn.Linear(dim, 2)

    def forward(self, x):
        f = self.backbone(x)
        f = self.drop(f)
        return self.five(f), self.risk(f)


def set_unfreeze(backbone, n_blocks: int):
    for p in backbone.parameters():
        p.requires_grad = False
    blocks = getattr(backbone, "blocks", None)
    if blocks is None:
        raise RuntimeError("这个骨干没有 .blocks 属性，需要改这里")
    for blk in list(blocks)[-n_blocks:]:
        for p in blk.parameters():
            p.requires_grad = True
    if hasattr(backbone, "norm"):
        for p in backbone.norm.parameters():
            p.requires_grad = True    # 别忘了 LayerNorm


def param_groups(model, lr_head, lr_bb):
    head, bb = [], []
    for name, p in model.named_parameters():
        if not p.requires_grad:
            continue
        (head if ("five" in name or "risk" in name or "drop" in name) else bb).append(p)
    return [{"params": head, "lr": lr_head}, {"params": bb, "lr": lr_bb}]


@torch.no_grad()
def evaluate(model, loader, device):
    model.eval()
    P5, PR, Y = [], [], []
    for x, y, _ in loader:
        x = x.to(device, non_blocking=True)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            l5, lr_ = model(x)
        P5.append(torch.softmax(l5.float(), 1).cpu())
        PR.append(torch.softmax(lr_.float(), 1).cpu())
        Y.append(y)
    return torch.cat(P5).numpy(), torch.cat(PR).numpy(), torch.cat(Y).numpy()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backbone", default="dinov3-b", choices=list(BACKBONES))
    ap.add_argument("--size", type=int, default=384)
    ap.add_argument("--bs", type=int, default=16)
    ap.add_argument("--epochs", type=int, default=50)
    ap.add_argument("--patience", type=int, default=10)
    ap.add_argument("--warmup", type=int, default=5)
    ap.add_argument("--lr-head", type=float, default=1e-3)
    ap.add_argument("--lr-bb", type=float, default=1e-4)
    ap.add_argument("--wd", type=float, default=0.05)
    ap.add_argument("--unfreeze", type=int, default=2, help="解冻最后 N 个 block")
    ap.add_argument("--oc-boost", type=float, default=1.0, help="给 OCA 类的损失权重")
    ap.add_argument("--bg-aug", action="store_true", help="开启背景扰动增强（遮挡审计结论）")
    ap.add_argument("--letterbox", action="store_true", help="等比缩放+中心裁剪，消除长宽比信号")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--tag", default=None)
    args = ap.parse_args()

    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    torch.cuda.manual_seed_all(args.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    tag = args.tag or (f"{args.backbone}" + (f"-oc{args.oc_boost}" if args.oc_boost != 1 else ""))

    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]

    arch = BACKBONES[args.backbone]
    print(f"[1/4] 加载 {arch} ...")
    bb = timm.create_model(arch, pretrained=True, num_classes=0, dynamic_img_size=True)
    dim = bb.num_features
    model = DualHead(bb, dim).to(device)
    set_unfreeze(bb, args.unfreeze)
    n_tr = sum(p.numel() for p in model.parameters() if p.requires_grad)
    n_all = sum(p.numel() for p in model.parameters())
    print(f"      总参数 {n_all/1e6:.1f}M，可训练 {n_tr/1e6:.2f}M ({100*n_tr/n_all:.1f}%)")

    cfg = timm.data.resolve_model_data_config(bb)
    mean, std = cfg.get("mean", (0.485, 0.456, 0.406)), cfg.get("std", (0.229, 0.224, 0.225))
    train_tf, val_tf = build_tfs(args.size, mean, std, bg_aug=args.bg_aug, letterbox=args.letterbox)
    dl_tr = DataLoader(OralDS(items, splits["train"], train_tf), batch_size=args.bs,
                       shuffle=True, num_workers=args.workers, pin_memory=True, drop_last=True)
    dl_va = DataLoader(OralDS(items, splits["val"], val_tf), batch_size=args.bs,
                       shuffle=False, num_workers=args.workers, pin_memory=True)

    print(f"[2/4] 开始训练：{len(splits['train'])} 训练 / {len(splits['val'])} 验证")
    opt = torch.optim.AdamW(param_groups(model, args.lr_head, args.lr_bb), weight_decay=args.wd)
    steps_per_ep = len(dl_tr)
    total_steps = args.epochs * steps_per_ep
    warm_steps = args.warmup * steps_per_ep

    def lr_lambda(s):
        if s < warm_steps:
            return s / max(warm_steps, 1)
        prog = (s - warm_steps) / max(total_steps - warm_steps, 1)
        return 0.5 * (1 + np.cos(np.pi * prog))

    sched = torch.optim.lr_scheduler.LambdaLR(opt, lr_lambda)

    w5 = torch.ones(5)
    if args.oc_boost != 1.0:
        w5[OCA_ID - 1] = args.oc_boost
    w5 = w5.to(device)
    ce5 = nn.CrossEntropyLoss(weight=w5, label_smoothing=0.1)
    ce2 = nn.CrossEntropyLoss(label_smoothing=0.1)

    best_f1, best_ep, best_state = -1.0, -1, None
    hist = []
    t0 = time.time()
    for ep in range(1, args.epochs + 1):
        model.train()
        run_loss = 0.0
        for x, y, _ in dl_tr:
            x, y = x.to(device, non_blocking=True), y.to(device, non_blocking=True)
            yr = torch.where(torch.isin(y, torch.tensor(list(HIGH_RISK), device=device) - 1),
                             torch.ones_like(y), torch.zeros_like(y))
            opt.zero_grad(set_to_none=True)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, lr_ = model(x)
                loss = ce5(l5, y) + 0.5 * ce2(lr_, yr)
            loss.backward()
            opt.step()
            sched.step()
            run_loss += loss.item()

        p5, pr, yv = evaluate(model, dl_va, device)
        f1 = f1_score(yv, p5.argmax(1), average="macro")
        hist.append({"epoch": ep, "loss": round(run_loss / steps_per_ep, 4),
                     "val_f1": round(float(f1), 4)})
        mark = ""
        if f1 > best_f1:
            best_f1, best_ep = f1, ep
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            mark = "  *"
        print(f"      ep{ep:>3}  loss={run_loss/steps_per_ep:.3f}  val_f1={f1:.4f}{mark}", flush=True)
        if ep - best_ep >= args.patience:
            print(f"      早停：{args.patience} 轮没提升")
            break

    train_min = (time.time() - t0) / 60
    peak_vram = torch.cuda.max_memory_allocated() / 1e9 if torch.cuda.is_available() else 0

    print("[3/4] 用最优权重评估")
    model.load_state_dict(best_state)
    p5, pr, yv = evaluate(model, dl_va, device)
    pred5 = p5.argmax(1) + 1
    yv5 = yv + 1
    yv_r = np.isin(yv5, list(HIGH_RISK)).astype(int)
    prob_risk = pr[:, 1]

    acc5 = accuracy_score(yv5, pred5)
    macro_f1 = f1_score(yv5, pred5, average="macro")
    rec = recall_score(yv5, pred5, average=None, labels=[1, 2, 3, 4, 5], zero_division=0)
    per_class = {NAMES[c]: float(rec[i]) for i, c in enumerate([1, 2, 3, 4, 5])}
    try:
        auroc = float(roc_auc_score(yv_r, prob_risk))
    except ValueError:
        auroc = float("nan")
    prd = prob_risk >= 0.5
    tp = int(((prd == 1) & (yv_r == 1)).sum()); fn = int(((prd == 0) & (yv_r == 1)).sum())
    tn = int(((prd == 0) & (yv_r == 0)).sum()); fp = int(((prd == 1) & (yv_r == 0)).sum())
    sens = tp / max(tp + fn, 1); spec = tn / max(tn + fp, 1)

    cm = confusion_matrix(yv5, pred5, labels=[1, 2, 3, 4, 5])
    oca_as_pre = int(cm[4, 1] + cm[4, 2] + cm[4, 3])

    print("\n" + "=" * 54)
    print(f"{tag} @ {args.size}px  局部解冻 {args.unfreeze} block  最优 epoch {best_ep}")
    print(f"  五分类 acc  = {acc5:.4f}")
    print(f"  五分类 F1   = {macro_f1:.4f}    <-- 主指标")
    print(f"  高风险 AUROC= {auroc:.4f}")
    print(f"  灵敏度      = {sens:.4f}   特异度 = {spec:.4f}")
    print("  各类召回: " + "  ".join(f"{k}={v:.2f}" for k, v in per_class.items()))
    print(f"  癌被判成癌前 = {oca_as_pre}/{int(cm[4].sum())}  ({oca_as_pre/max(cm[4].sum(),1)*100:.1f}%)")
    print(f"  训练 {train_min:.1f} min，峰值显存 {peak_vram:.1f} GB")
    print("=" * 54)

    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    out = ROOT / "runs" / "01" / tag / "partial" / f"seed{args.seed}_{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    metrics = {
        "model": arch, "mode": f"partial{args.unfreeze}", "seed": args.seed, "size": args.size,
        "acc5": float(acc5), "macro_f1_5": float(macro_f1),
        "per_class_recall": per_class,
        "risk_auroc": auroc, "risk_sens": float(sens), "risk_spec": float(spec),
        "n_train": len(splits["train"]), "n_val": len(splits["val"]),
        "train_minutes": round(train_min, 2), "peak_vram_gb": round(peak_vram, 2),
        "params_trainable_m": round(n_tr / 1e6, 2), "best_epoch": best_ep,
        "oc_boost": args.oc_boost, "unfreeze": args.unfreeze, "bg_aug": bool(args.bg_aug),
        "oca_as_precancer": oca_as_pre,
        "confusion_matrix": cm.tolist(),
    }
    (out / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "config.json").write_text(json.dumps(vars(args), indent=2), encoding="utf-8")

    # 保存权重，供推理服务加载
    torch.save({
        "state_dict": best_state,
        "arch": arch,
        "size": args.size,
        "unfreeze": args.unfreeze,
        "mean": list(mean),
        "std": list(std),
        "best_epoch": best_ep,
        "val_macro_f1": float(macro_f1),
        "val_risk_auroc": float(auroc),
        "classes": [NAMES[i] for i in range(1, 6)],
        "letterbox": bool(args.letterbox),
    }, out / "best.pt")
    print(f"权重已保存：{(out / 'best.pt').relative_to(ROOT)}")

    with open(out / "history.csv", "w", encoding="utf-8") as f:
        f.write("epoch,loss,val_f1\n")
        for h in hist:
            f.write(f"{h['epoch']},{h['loss']},{h['val_f1']}\n")
    with open(out / "preds_val.csv", "w", encoding="utf-8") as f:
        f.write("id,label,prob_1,prob_2,prob_3,prob_4,prob_5,prob_risk\n")
        paths_val = [items[j]["path"] for j in splits["val"]]
        for i, p in enumerate(paths_val):
            row = [p, int(yv5[i])] + [f"{v:.6f}" for v in p5[i]] + [f"{prob_risk[i]:.6f}"]
            f.write(",".join(map(str, row)) + "\n")

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(5.5, 5))
        im = ax.imshow(cm, cmap="Blues")
        ax.set_xticks(range(5), [NAMES[c] for c in [1, 2, 3, 4, 5]])
        ax.set_yticks(range(5), [NAMES[c] for c in [1, 2, 3, 4, 5]])
        ax.set_xlabel("pred"); ax.set_ylabel("true")
        for i in range(5):
            for j in range(5):
                ax.text(j, i, cm[i, j], ha="center", va="center",
                        color="white" if cm[i, j] > cm.max() / 2 else "black")
        fig.colorbar(im); fig.tight_layout()
        fig.savefig(out / "confusion_matrix.png", dpi=130); plt.close(fig)
    except Exception as e:
        print(f"[!] 混淆矩阵没画出来：{e}")

    print(f"\n结果已保存：{out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
