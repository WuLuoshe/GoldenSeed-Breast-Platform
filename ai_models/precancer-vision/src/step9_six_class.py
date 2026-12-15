"""六分类：在五分类基础上增加“良性病变”类（class 6）。

动机：v1.5 会把 67.7% 的良性病变误报为癌前/癌。
本脚本用斯里兰卡 776 张良性图训练第 6 类，看能否把误报压下来。

数据：
    自有 1,348（5 类，沿用原 train/val/test 划分）
    斯里兰卡良性 776（class 6，按患者 fold 划分：fold0 留作测试）
初始化：从 v1.5 暖启动（复制 five 头前 5 行，第 6 行置零）

评估：
    ① 自有测试集五分类 F1（看有没有掉）
    ② 斯里兰卡 fold0 良性图 → 判为 benign 的比例（v1.5 是 0%）
    ③ 斯里兰卡 fold0 良性图 → 被判为“癌前/癌”的比例（v1.5 是 67.7%）
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import timm
import torch
import torch.nn as nn
from PIL import Image
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from step2_finetune import set_unfreeze                          # noqa: E402
from build_srilanka_index import map5                            # noqa: E402

NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA", 6: "Benign"}
HIGH_RISK = {2, 4, 5}
ROOTS = {"ours": ROOT / "datasets" / "opmd" / "raw" / "mouth_data",
         "sl": ROOT / "datasets" / "srilanka" / "Images"}
SIZE = 384


class DS(Dataset):
    def __init__(self, items, idx, tf):
        self.items, self.idx, self.tf = items, idx, tf

    def __len__(self):
        return len(self.idx)

    def __getitem__(self, i):
        it = self.items[self.idx[i]]
        p = ROOTS[it["root"]] / it["rel"]
        img = Image.open(p).convert("RGB")
        return self.tf(img), it["label"] - 1


def build_items():
    """返回 items 与三段索引。"""
    o = json.loads((ROOT / "datasets" / "opmd" / "index.json").read_text(encoding="utf-8"))
    items = [{"root": "ours", "rel": it["path"], "label": it["label"]} for it in o["items"]]
    splits = {"train": list(o["splits"]["train"]),
              "val": list(o["splits"]["val"]),
              "test": list(o["splits"]["test"])}

    # 斯里兰卡良性
    sl = json.loads((ROOT / "datasets" / "srilanka" / "index.json").read_text(encoding="utf-8"))
    fold_of = {it["image"]: it["fold"] for it in sl["items"]}
    iw = pd.read_csv(ROOT / "datasets" / "srilanka" / "Imagewise_Data.csv")
    iw.columns = [c.strip() for c in iw.columns]
    benign_tr, benign_te = [], []
    for _, r in iw.iterrows():
        name = str(r["Image Name"])
        if name == "N-260-01":
            continue
        cls, _ = map5(r["Clinical Diagnosis"])
        if cls is not None:
            continue                      # 只取良性
        if not (ROOT / "datasets" / "srilanka" / "Images" / f"{name}.jpg").exists():
            continue
        items.append({"root": "sl", "rel": f"{name}.jpg", "label": 6})
        i = len(items) - 1
        fold = fold_of.get(name)
        if fold is None:                  # 不在可用索引里 → 用文件名哈希分折
            fold = abs(hash(name.split("-")[0])) % 5
        (benign_te if fold == 0 else benign_tr).append(i)
    splits["train"].extend(benign_tr)
    splits["val"].extend(benign_te[: len(benign_te) // 2])
    splits["test"].extend(benign_te[len(benign_te) // 2:])
    print(f"自有 {len(o['items'])} + 斯里兰卡良性 {len(benign_tr)+len(benign_te)}")
    return items, splits


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--init", default="models/current/best.pt")
    ap.add_argument("--epochs", type=int, default=15)
    ap.add_argument("--bs", type=int, default=24)
    ap.add_argument("--lr-head", type=float, default=8e-4)
    ap.add_argument("--lr-bb", type=float, default=4e-5)
    ap.add_argument("--unfreeze", type=int, default=2)
    ap.add_argument("--seed", type=int, default=8)
    ap.add_argument("--out", default="runs/sixclass")
    args = ap.parse_args()

    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"

    items, splits = build_items()
    ck = torch.load(ROOT / args.init, map_location="cpu", weights_only=False)
    mean, std = ck["mean"], ck["std"]

    tf_tr = T.Compose([T.Resize(int(SIZE * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                       T.CenterCrop(SIZE), T.RandomHorizontalFlip(),
                       T.ToTensor(), T.Normalize(mean, std)])
    tf_va = T.Compose([T.Resize(int(SIZE * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                       T.CenterCrop(SIZE), T.ToTensor(), T.Normalize(mean, std)])

    dl_tr = DataLoader(DS(items, splits["train"], tf_tr), batch_size=args.bs, shuffle=True,
                       num_workers=4, pin_memory=True, drop_last=True)
    dl_va = DataLoader(DS(items, splits["val"], tf_va), batch_size=args.bs, shuffle=False,
                       num_workers=4, pin_memory=True)
    dl_te = DataLoader(DS(items, splits["test"], tf_va), batch_size=args.bs, shuffle=False,
                       num_workers=4, pin_memory=True)

    # 六分类模型：从五分类暖启动
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    model = timm.models.vision_transformer.VisionTransformer  # just to silence linters
    from step2_finetune import DualHead
    m = DualHead(bb, bb.num_features)                     # 5 类
    m.load_state_dict(ck["state_dict"])
    dim = bb.num_features
    six = nn.Linear(dim, 6)
    with torch.no_grad():
        six.weight[:5].copy_(m.five.weight)
        six.bias[:5].copy_(m.five.bias)
        six.weight[5].zero_()
        six.bias[5].zero_()
    m.five = six
    m.to(device)
    set_unfreeze(bb, args.unfreeze)

    head = [p for n, p in m.named_parameters() if n.startswith(("five", "risk"))]
    bbp = [p for n, p in m.named_parameters() if p.requires_grad and not n.startswith(("five", "risk"))]
    opt = torch.optim.AdamW([{"params": head, "lr": args.lr_head},
                             {"params": bbp, "lr": args.lr_bb}], weight_decay=0.05)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=args.epochs)
    ce = nn.CrossEntropyLoss(label_smoothing=0.1, ignore_index=-1)

    best, best_state, t0 = -1.0, None, time.time()
    for ep in range(1, args.epochs + 1):
        m.train(); run = 0.0
        for x, y in dl_tr:
            x, y = x.to(device), y.to(device)
            opt.zero_grad(set_to_none=True)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l6, _ = m(x)
                loss = ce(l6, y)
            loss.backward(); opt.step()
            run += float(loss.item())
        sched.step()
        m.eval(); ok = 0; tot = 0
        with torch.no_grad():
            for x, y in dl_va:
                x, y = x.to(device), y.to(device)
                with torch.autocast("cuda", dtype=torch.bfloat16):
                    l6, _ = m(x)
                ok += int((l6.float().argmax(1) == y).sum()); tot += len(y)
        acc = ok / max(tot, 1)
        mark = ""
        if acc > best:
            best, mark = acc, "  *"
            best_state = {k: v.detach().cpu().clone() for k, v in m.state_dict().items()}
        print(f"  ep{ep:>2} loss={run/len(dl_tr):.3f}  val_acc={acc:.4f}{mark}", flush=True)

    m.load_state_dict(best_state); m.eval()
    print(f"\n训练完成 {(time.time()-t0)/60:.1f} min  最优 val_acc={best:.4f}")

    # ---------- 评估 ----------
    def infer(dl):
        P, Y = [], []
        with torch.no_grad():
            for x, y in dl:
                x = x.to(device)
                with torch.autocast("cuda", dtype=torch.bfloat16):
                    l6, _ = m(x)
                P.append(torch.softmax(l6.float(), 1).cpu().numpy())
                Y.append(y.numpy())
        return np.vstack(P), np.concatenate(Y)

    # ① 自有测试集（只看前 5 类）
    P, Y = infer(dl_te)
    five = (Y < 5)
    pred5 = P[five, :5].argmax(1)
    from sklearn.metrics import f1_score, confusion_matrix
    f1 = f1_score(Y[five], pred5, average="macro")
    print(f"\n① 自有测试集（前5类 n={five.sum()}）macro-F1 = {f1:.4f}   "
          f"（v1.5 基线 0.8676）")
    cm = confusion_matrix(Y[five], pred5)
    rec = cm.diagonal() / cm.sum(1)
    print("   逐类召回: " + "  ".join(f"{NAMES[i+1]}={rec[i]:.2f}" for i in range(5)))

    # ② ③ 良性 / 跨人群
    ben = (Y == 5)
    if ben.sum() > 0:
        predb = P[ben].argmax(1)
        as_benign = float((predb == 5).mean())
        as_lesion = float(np.isin(predb, [1, 2, 3, 4]).mean())   # 0-based: OLK/OLP/OSF/OCA
        print(f"\n② 斯里兰卡良性 n={int(ben.sum())}")
        print(f"   判为 benign : {as_benign*100:5.1f}%   （v1.5：0%）")
        print(f"   判为癌前/癌: {as_lesion*100:5.1f}%   （v1.5：67.7%）")
        dist = Counter(predb.tolist())
        print("   预测分布: " + "  ".join(f"{NAMES[k+1]}={v}" for k, v in sorted(dist.items())))

    out = ROOT / args.out
    out.mkdir(parents=True, exist_ok=True)
    torch.save({"arch": ck["arch"], "state_dict": best_state,
                "mean": mean, "std": std, "num_classes": 6,
                "names": NAMES}, out / "best6.pt")
    (out / "summary.json").write_text(json.dumps({
        "ours_test_f1_5class": float(f1),
        "benign_judged_benign": as_benign if ben.sum() else None,
        "benign_judged_lesion": as_lesion if ben.sum() else None,
        "val_acc": float(best), "epochs": args.epochs,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存 {out.relative_to(ROOT)}/best6.pt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
