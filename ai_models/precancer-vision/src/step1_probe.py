"""阶段一：DINOv3 冻结特征 + 线性探针 + kNN。

不训练骨干，只提一次特征，然后训线性头。几分钟出第一个数。

用法（在 GoldenSeed-AI-Lab 目录下）：
    set HF_ENDPOINT=https://hf-mirror.com
    .venv-01\\Scripts\\python.exe src\\step1_probe.py --backbone dinov3-b
    .venv-01\\Scripts\\python.exe src\\step1_probe.py --backbone dinov3-l
    .venv-01\\Scripts\\python.exe src\\step1_probe.py --backbone dinov3-b --size 512 --tag dinov3-b-512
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
from sklearn.neighbors import KNeighborsClassifier
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG_ROOT = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
CACHE = ROOT / "cache"

NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
HIGH_RISK = {2, 4, 5}

BACKBONES = {
    "dinov3-b": "vit_base_patch16_dinov3",
    "dinov3-l": "vit_large_patch16_dinov3",
    "dinov3-b-qkvb": "vit_base_patch16_dinov3_qkvb",
    "dinov3-l-qkvb": "vit_large_patch16_dinov3_qkvb",
}


class OralDS(Dataset):
    def __init__(self, items, indices, tf):
        self.items, self.indices, self.tf = items, indices, tf

    def __len__(self):
        return len(self.indices)

    def __getitem__(self, i):
        it = self.items[self.indices[i]]
        img = Image.open(IMG_ROOT / it["path"]).convert("RGB")
        return self.tf(img), it["label"], it["path"]


def build_tf(size, mean, std):
    return T.Compose([
        T.Resize((size, size)),
        T.ToTensor(),
        T.Normalize(mean, std),
    ])


@torch.no_grad()
def extract(model, loader, device, desc):
    model.eval()
    feats, labels, paths = [], [], []
    t0 = time.time()
    for k, (x, y, p) in enumerate(loader):
        x = x.to(device, non_blocking=True)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            f = model(x)
        feats.append(f.float().cpu())
        labels.append(y)
        paths.extend(p)
        if (k + 1) % 10 == 0:
            print(f"  {desc} {k+1}/{len(loader)}  {time.time()-t0:.0f}s", flush=True)
    return torch.cat(feats).numpy(), torch.cat(labels).numpy(), paths


def train_linear_head(x_tr, y_tr, x_va, y_va, n_cls, device, epochs=100, lr=1e-3, wd=0.01):
    """标准化后的特征上训一个线性分类器。标准化参数只用训练集拟合。"""
    mu, sd = x_tr.mean(0, keepdims=True), x_tr.std(0, keepdims=True) + 1e-6
    xt = torch.from_numpy((x_tr - mu) / sd).float().to(device)
    xv = torch.from_numpy((x_va - mu) / sd).float().to(device)
    yt = torch.from_numpy(y_tr).long().to(device)
    yv = torch.from_numpy(y_va).long().to(device)

    head = nn.Linear(xt.shape[1], n_cls).to(device)
    opt = torch.optim.AdamW(head.parameters(), lr=lr, weight_decay=wd)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    lossf = nn.CrossEntropyLoss(label_smoothing=0.1)

    best_f1, best_state, best_pred = -1.0, None, None
    for ep in range(epochs):
        head.train()
        perm = torch.randperm(len(xt), device=device)
        for i in range(0, len(xt), 128):
            b = perm[i:i + 128]
            opt.zero_grad()
            loss = lossf(head(xt[b]), yt[b])
            loss.backward()
            opt.step()
        sched.step()

        head.eval()
        with torch.no_grad():
            logits = head(xv)
            pred = logits.argmax(1).cpu().numpy()
        f1 = f1_score(y_va, pred, average="macro")
        if f1 > best_f1:
            best_f1 = f1
            best_state = {k: v.detach().clone() for k, v in head.state_dict().items()}
            best_pred = torch.softmax(logits, 1).cpu().numpy()

    head.load_state_dict(best_state)
    return head, (mu, sd), best_pred, best_f1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backbone", default="dinov3-b", choices=list(BACKBONES))
    ap.add_argument("--size", type=int, default=384)
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--epochs", type=int, default=100)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--tag", default=None)
    ap.add_argument("--force", action="store_true", help="忽略特征缓存，重新提特征")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    tag = args.tag or args.backbone
    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    if device != "cuda":
        print("[!] 没有检测到 GPU，将用 CPU（会很慢）")

    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]

    arch = BACKBONES[args.backbone]
    print(f"加载 {arch} ...")
    try:
        model = timm.create_model(arch, pretrained=True, num_classes=0,
                                  dynamic_img_size=True)
    except Exception as e:
        print(f"[X] 模型加载失败：{e}")
        print("    多半是没设镜像。请先执行：")
        print('    $env:HF_ENDPOINT = "https://hf-mirror.com"')
        return 1
    model.to(device)
    n_param = sum(p.numel() for p in model.parameters())
    print(f"参数量 {n_param/1e6:.1f}M")

    cfg = timm.data.resolve_model_data_config(model)
    mean, std = cfg.get("mean", (0.485, 0.456, 0.406)), cfg.get("std", (0.229, 0.224, 0.225))
    print(f"归一化 mean={mean} std={std}  输入={args.size}")

    tf = build_tf(args.size, mean, std)
    dl_tr = DataLoader(OralDS(items, splits["train"], tf), batch_size=args.bs,
                       shuffle=False, num_workers=4, pin_memory=True)
    dl_va = DataLoader(OralDS(items, splits["val"], tf), batch_size=args.bs,
                       shuffle=False, num_workers=4, pin_memory=True)

    t0 = time.time()
    cache_file = CACHE / f"{tag}_{args.size}.npz"
    if cache_file.exists() and not args.force:
        d = np.load(cache_file)
        x_tr, y_tr = d["x_tr"], d["y_tr"]
        x_va, y_va, p_va = d["x_va"], d["y_va"], None
        # 路径没缓存，重新扫一遍（只读文件名，很快）
        ds_va = OralDS(items, splits["val"], tf)
        p_va = [items[i]["path"] for i in splits["val"]]
        feat_sec = 0.0
        print(f"复用缓存 {cache_file.name}（要重算加 --force）")
    else:
        print("提特征（训练集）...")
        x_tr, y_tr, _ = extract(model, dl_tr, device, "train")
        print("提特征（验证集）...")
        x_va, y_va, p_va = extract(model, dl_va, device, "val")
        feat_sec = time.time() - t0
        CACHE.mkdir(exist_ok=True)
        np.savez_compressed(cache_file, x_tr=x_tr, y_tr=y_tr, x_va=x_va, y_va=y_va)
        print(f"特征已缓存：cache/{cache_file.name}")
    print(f"特征维度 {x_tr.shape[1]}，提取耗时 {feat_sec:.0f}s")

    # ---- 五分类 ----
    print("线性探针（五分类）...")
    head5, scaler, prob5, f1_5 = train_linear_head(
        x_tr, y_tr - 1, x_va, y_va - 1, 5, device, epochs=args.epochs, lr=args.lr)
    pred5 = prob5.argmax(1) + 1

    # ---- 高风险二分类 ----
    print("线性探针（高风险二分类）...")
    y_tr_r = np.isin(y_tr, list(HIGH_RISK)).astype(int)
    y_va_r = np.isin(y_va, list(HIGH_RISK)).astype(int)
    head2, _, prob2, _ = train_linear_head(
        x_tr, y_tr_r, x_va, y_va_r, 2, device, epochs=args.epochs, lr=args.lr)
    prob_risk = prob2[:, 1]

    # ---- kNN 对照 ----
    mu, sd = scaler
    knn = KNeighborsClassifier(n_neighbors=20, metric="cosine", weights="distance")
    knn.fit((x_tr - mu) / sd, y_tr)
    knn_pred = knn.predict((x_va - mu) / sd)
    knn_f1 = f1_score(y_va, knn_pred, average="macro")

    # ---- 指标 ----
    acc5 = accuracy_score(y_va, pred5)
    macro_f1 = f1_score(y_va, pred5, average="macro")
    rec = recall_score(y_va, pred5, average=None, labels=[1, 2, 3, 4, 5], zero_division=0)
    per_class = {NAMES[c]: float(rec[i]) for i, c in enumerate([1, 2, 3, 4, 5])}
    try:
        auroc = float(roc_auc_score(y_va_r, prob_risk))
    except ValueError:
        auroc = float("nan")
    pr = prob_risk >= 0.5
    tp = int(((pr == 1) & (y_va_r == 1)).sum())
    fn = int(((pr == 0) & (y_va_r == 1)).sum())
    tn = int(((pr == 0) & (y_va_r == 0)).sum())
    fp = int(((pr == 1) & (y_va_r == 0)).sum())
    sens = tp / max(tp + fn, 1)
    spec = tn / max(tn + fp, 1)

    print("\n" + "=" * 52)
    print(f"{tag} @ {args.size}px   线性探针")
    print(f"  五分类 acc  = {acc5:.4f}")
    print(f"  五分类 F1   = {macro_f1:.4f}   <-- 主指标")
    print(f"  kNN F1      = {knn_f1:.4f}   （无参数对照）")
    print(f"  高风险 AUROC= {auroc:.4f}")
    print(f"  灵敏度      = {sens:.4f}   特异度 = {spec:.4f}")
    print("  各类召回: " + "  ".join(f"{k}={v:.2f}" for k, v in per_class.items()))
    print("=" * 52)

    # ---- 存盘 ----
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    out = ROOT / "runs" / "01" / tag / "linear" / f"seed0_{stamp}"
    out.mkdir(parents=True, exist_ok=True)

    metrics = {
        "model": arch, "mode": "linear", "seed": 0, "size": args.size,
        "acc5": float(acc5), "macro_f1_5": float(macro_f1), "knn_macro_f1": float(knn_f1),
        "per_class_recall": per_class,
        "risk_auroc": auroc, "risk_sens": float(sens), "risk_spec": float(spec),
        "n_train": len(y_tr), "n_val": len(y_va),
        "train_minutes": round(feat_sec / 60, 2),
        "params_m": round(n_param / 1e6, 1),
        "feat_dim": int(x_tr.shape[1]),
    }
    (out / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2),
                                      encoding="utf-8")
    (out / "config.json").write_text(json.dumps(vars(args), indent=2), encoding="utf-8")

    with open(out / "preds_val.csv", "w", encoding="utf-8") as f:
        f.write("id,label,prob_1,prob_2,prob_3,prob_4,prob_5,prob_risk\n")
        for i, p in enumerate(p_va):
            row = [p, int(y_va[i])] + [f"{v:.6f}" for v in prob5[i]] + [f"{prob_risk[i]:.6f}"]
            f.write(",".join(map(str, row)) + "\n")

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        cm = confusion_matrix(y_va, pred5, labels=[1, 2, 3, 4, 5])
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
        fig.savefig(out / "confusion_matrix.png", dpi=130)
        plt.close(fig)
    except Exception as e:
        print(f"[!] 混淆矩阵没画出来：{e}")

    print(f"\n结果已保存：{out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
