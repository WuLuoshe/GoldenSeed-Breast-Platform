"""联合训练 + 留一机构交叉验证（LOSO）。

思路：把 BMIOCD 的 800 张（癌/非癌）并入训练，用"留一家机构当测试集"来
保证评估仍然诚实。我们的数据有 5 类标签，BMIOCD 只有癌/非癌，
所以用"部分标注多任务"：BMIOCD 只参与 OCA 二分类损失。

用法：
    # 留出 Shuvro Dental 做外部测试
    python src/step3_joint.py --holdout "Shuvro Dental" --epochs 40

    # 不并入外部数据，作对照
    python src/step3_joint.py --holdout "Shuvro Dental" --no-joint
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
from sklearn.metrics import f1_score, recall_score, roc_auc_score, roc_curve
from torch.utils.data import DataLoader, Dataset, WeightedRandomSampler
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from step2_finetune import OralDS, build_tfs, set_unfreeze, BACKBONES   # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG_ROOT = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
BMIOCD = ROOT / "external" / "BMIOCD"
OCA = 5
HIGH_RISK = {2, 4, 5}
IGNORE = -100
IMG_EXT = {".jpg", ".jpeg", ".png"}


class ThreeHead(nn.Module):
    def __init__(self, backbone, dim, drop=0.2):
        super().__init__()
        self.backbone = backbone
        self.drop = nn.Dropout(drop)
        self.five = nn.Linear(dim, 5)
        self.risk = nn.Linear(dim, 2)
        self.oca = nn.Linear(dim, 2)

    def forward(self, x):
        f = self.drop(self.backbone(x))
        return self.five(f), self.risk(f), self.oca(f)


class JointDS(Dataset):
    """返回 (图像, 五分类标签, 风险标签, OCA 标签)，缺失的用 IGNORE 占位。"""

    def __init__(self, entries, tf):
        # entries: [(Path, five|-100, risk|-100, oca|-100)]
        self.entries, self.tf = entries, tf

    def __len__(self):
        return len(self.entries)

    def __getitem__(self, i):
        p, f, r, o, _src = self.entries[i]
        return self.tf(Image.open(p).convert("RGB")), f, r, o, str(p)


def build_entries(items, split_idx, institutions_keep, joint):
    entries = []
    for i in split_idx:
        it = items[i]
        lb = it["label"]
        entries.append((IMG_ROOT / it["path"], lb - 1,
                        int(lb in HIGH_RISK), int(lb == OCA), "ours"))
    if joint and BMIOCD.exists():
        for p in sorted(BMIOCD.rglob("*")):
            if not (p.is_file() and p.suffix.lower() in IMG_EXT):
                continue
            rel = p.relative_to(BMIOCD)
            if len(rel.parts) < 3:
                continue
            inst = rel.parts[-3]
            if inst not in institutions_keep:
                continue
            j = " ".join(x.lower() for x in rel.parts[-2:])
            non = any(k in j for k in ("non_cancer", "non cancer", "noncancer"))
            can = ("cancer" in j) and not non
            if not (can or non):
                continue
            entries.append((p, IGNORE, IGNORE, int(can), inst))
    return entries


def masked_ce(logits, target, lossf):
    m = target != IGNORE
    if m.sum() == 0:
        return None
    return lossf(logits[m], target[m])


@torch.no_grad()
def evaluate(model, loader, device):
    model.eval()
    F5, P5, R, O, Y5, YO = [], [], [], [], [], []
    for x, f, r, o, _ in loader:
        x = x.to(device, non_blocking=True)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            l5, l2, lo = model(x)
        F5.append(torch.softmax(l5.float(), 1).cpu().numpy())
        O.append(torch.softmax(lo.float(), 1)[:, 1].cpu().numpy())
        Y5.append(f.numpy())
        YO.append(o.numpy())
    return (np.vstack(F5), np.concatenate(O),
            np.concatenate(Y5), np.concatenate(YO))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--holdout", required=True, help="留出的机构名（必须与目录名一致）")
    ap.add_argument("--backbone", default="dinov3-b", choices=list(BACKBONES))
    ap.add_argument("--size", type=int, default=384)
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--patience", type=int, default=8)
    ap.add_argument("--lr-head", type=float, default=1e-3)
    ap.add_argument("--lr-bb", type=float, default=1e-4)
    ap.add_argument("--unfreeze", type=int, default=2)
    ap.add_argument("--no-joint", action="store_true", help="对照：不并入外部数据")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    torch.manual_seed(args.seed); np.random.seed(args.seed)
    torch.cuda.manual_seed_all(args.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"

    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]

    all_insts = sorted({p.relative_to(BMIOCD).parts[-3]
                        for p in BMIOCD.rglob("*") if p.is_file()
                        and p.suffix.lower() in IMG_EXT
                        and len(p.relative_to(BMIOCD).parts) >= 3})
    if args.holdout not in all_insts:
        print(f"[X] 机构名不对。可选：{all_insts}")
        return 1
    keep = [i for i in all_insts if i != args.holdout]

    joint = not args.no_joint
    tr_entries = build_entries(items, splits["train"], keep, joint)
    va_entries = build_entries(items, splits["val"], keep, False)
    # 外部测试集 = 留出机构的全部图片
    ext_entries = [e for e in build_entries(items, [], all_insts, True)
                   if e[4] == args.holdout]
    te_entries = build_entries(items, splits["test"], [], False)

    n_ours = sum(1 for e in tr_entries if e[4] == "ours")
    n_ext = sum(1 for e in tr_entries if e[4] != "ours")
    print(f"留出机构：{args.holdout}")
    print(f"训练集：自有 {n_ours} 张 + 外部 {n_ext} 张 = {len(tr_entries)}")
    print(f"外部测试：{len(ext_entries)} 张；内部测试：{len(te_entries)} 张\n")

    arch = BACKBONES[args.backbone]
    bb = timm.create_model(arch, pretrained=True, num_classes=0, dynamic_img_size=True)
    model = ThreeHead(bb, bb.num_features).to(device)
    set_unfreeze(bb, args.unfreeze)
    cfg = timm.data.resolve_model_data_config(bb)
    mean, std = cfg.get("mean"), cfg.get("std")
    train_tf, val_tf = build_tfs(args.size, mean, std)

    ds_tr = JointDS(tr_entries, train_tf)
    # 采样权重：让自有数据和外部数据大致均衡
    w = torch.tensor([1.0 if e[4] == "ours" else (n_ours / max(n_ext, 1)) for e in tr_entries])
    sampler = WeightedRandomSampler(w, num_samples=len(tr_entries), replacement=True)
    dl_tr = DataLoader(ds_tr, batch_size=args.bs, sampler=sampler,
                       num_workers=args.workers, pin_memory=True, drop_last=True)
    dl_va = DataLoader(JointDS(va_entries, val_tf), batch_size=args.bs,
                       shuffle=False, num_workers=args.workers, pin_memory=True)
    dl_ext = DataLoader(JointDS(ext_entries, val_tf), batch_size=args.bs,
                        shuffle=False, num_workers=args.workers, pin_memory=True)
    dl_te = DataLoader(JointDS(te_entries, val_tf), batch_size=args.bs,
                       shuffle=False, num_workers=args.workers, pin_memory=True)

    head_ids = {id(p) for n, p in model.named_parameters()
                if n.startswith(("five", "risk", "oca"))}
    head = [p for p in model.parameters() if id(p) in head_ids]
    bbp = [p for p in model.parameters() if p.requires_grad and id(p) not in head_ids]
    opt = torch.optim.AdamW([{"params": head, "lr": args.lr_head},
                             {"params": bbp, "lr": args.lr_bb}], weight_decay=0.05)
    steps = len(dl_tr)
    total = args.epochs * steps
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, s / max(1, 3 * steps)) * 0.5 *
        (1 + np.cos(np.pi * max(0, s - 3 * steps) / max(1, total - 3 * steps))))

    ce5 = nn.CrossEntropyLoss(label_smoothing=0.1)
    ce2 = nn.CrossEntropyLoss(label_smoothing=0.1)

    def va_metrics():
        p5, po, y5, yo = evaluate(model, dl_va, device)
        m5 = y5 != IGNORE
        f1 = f1_score(y5[m5] + 1, p5[m5].argmax(1) + 1, average="macro") if m5.any() else 0.0
        return float(f1)

    best, best_ep, best_state, hist = -1, -1, None, []
    t0 = time.time()
    for ep in range(1, args.epochs + 1):
        model.train(); run = 0.0
        for x, f, r, o, _ in dl_tr:
            x = x.to(device, non_blocking=True)
            f = f.to(device); r = r.to(device); o = o.to(device)
            opt.zero_grad(set_to_none=True)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, l2, lo = model(x)
                loss = torch.tensor(0.0, device=device)
                for lg, tg, lf, wgt in ((l5, f, ce5, 1.0), (l2, r, ce2, 0.5), (lo, o, ce2, 0.5)):
                    t = masked_ce(lg, tg, lf)
                    if t is not None:
                        loss = loss + wgt * t
            loss.backward(); opt.step(); sched.step()
            run += float(loss.item())
        f1 = va_metrics()
        hist.append({"epoch": ep, "loss": round(run / steps, 4), "val_f1": round(f1, 4)})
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

    # 外部（留出机构）
    p5, po, y5, yo = evaluate(model, dl_ext, device)
    m = yo != IGNORE
    auc = float(roc_auc_score(yo[m], po[m])) if len(set(yo[m])) > 1 else float("nan")
    fpr, tpr, _ = roc_curve(yo[m], po[m])
    s90 = float(tpr[int(np.argmin(np.abs(fpr - 0.10)))])

    # 内部测试
    p5t, pot, y5t, yot = evaluate(model, dl_te, device)
    pred5 = p5t.argmax(1) + 1
    truth5 = y5t + 1
    f1_te = float(f1_score(truth5, pred5, average="macro"))
    rec = recall_score(truth5, pred5, average=None, labels=[1, 2, 3, 4, 5], zero_division=0)

    print("\n" + "=" * 56)
    print(f"留出 {args.holdout}（{int(m.sum())} 张）")
    print(f"  外部癌检测 AUROC   = {auc:.4f}")
    print(f"  外部 灵敏度@特异90% = {s90:.4f}")
    print(f"  内部测试 macro-F1   = {f1_te:.4f}   癌召回 = {rec[4]:.3f}")
    print(f"  训练 {train_min:.1f} min，最优 epoch {best_ep}")
    print("=" * 56)

    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    tag = "joint" if joint else "nojoint"
    out = ROOT / "runs" / "loso" / f"{tag}_{args.holdout.replace(' ', '_')}_seed{args.seed}_{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps({
        "holdout": args.holdout, "joint": joint, "seed": args.seed,
        "n_train_ours": n_ours, "n_train_ext": n_ext, "n_ext_test": int(m.sum()),
        "ext_auroc": auc, "ext_sens90": s90,
        "test_macro_f1": f1_te, "test_oca_recall": float(rec[4]),
        "train_minutes": round(train_min, 2), "best_epoch": best_ep,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    torch.save({"state_dict": best_state, "arch": arch, "size": args.size,
                "mean": list(mean), "std": list(std)}, out / "best_joint.pt")
    print(f"已保存：{out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
