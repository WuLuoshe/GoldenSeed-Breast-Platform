"""留出测试集（test，204 张）最终评估 —— 整条流程只跑一次。

⚠️ 这张测试集从头到尾没有参与过任何调参。它给出的数字才是对外可报的。

用法：
    .venv-01\\Scripts\\python.exe src\\eval_test.py --ckpt runs/01/dinov3-b-final/partial/seed0_xxx/best.pt
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

import numpy as np
import torch
import timm
from PIL import Image
from sklearn.metrics import (
    accuracy_score, confusion_matrix, f1_score, precision_score,
    recall_score, roc_auc_score, roc_curve,
)
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms as T
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from predict import DualHead                      # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG_ROOT = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
HIGH_RISK = {2, 4, 5}


class OralDS(Dataset):
    def __init__(self, items, indices, tf):
        self.items, self.indices, self.tf = items, indices, tf

    def __len__(self):
        return len(self.indices)

    def __getitem__(self, i):
        it = self.items[self.indices[i]]
        return self.tf(Image.open(IMG_ROOT / it["path"]).convert("RGB")), it["label"], it["path"]


@torch.no_grad()
def infer(model, loader, device):
    model.eval()
    P5, PR, Y, P = [], [], [], []
    for x, y, p in loader:
        x = x.to(device, non_blocking=True)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            l5, l2 = model(x)
        P5.append(torch.softmax(l5.float(), 1).cpu().numpy())
        PR.append(torch.softmax(l2.float(), 1).cpu().numpy()[:, 1])
        Y.append(y.numpy())
        P.extend(p)
    return np.vstack(P5), np.concatenate(PR), np.concatenate(Y), P


def sens_at_spec(y_true, y_score, target_spec=0.90):
    fpr, tpr, _ = roc_curve(y_true, y_score)
    i = int(np.argmin(np.abs(fpr - (1 - target_spec))))
    return float(tpr[i]), float(fpr[i])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--bs", type=int, default=32)
    args = ap.parse_args()

    ckpt = torch.load(args.ckpt, map_location="cpu", weights_only=False)
    arch, size = ckpt["arch"], ckpt.get("size", 384)
    mean, std = ckpt.get("mean"), ckpt.get("std")
    device = "cuda" if torch.cuda.is_available() else "cpu"

    bb = timm.create_model(arch, pretrained=False, num_classes=0, dynamic_img_size=True)
    model = DualHead(bb, bb.num_features)
    model.load_state_dict(ckpt["state_dict"])
    model.to(device)

    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]
    tf = T.Compose([T.Resize((size, size)), T.ToTensor(), T.Normalize(mean, std)])
    dl = DataLoader(OralDS(items, splits["test"], tf), batch_size=args.bs,
                    shuffle=False, num_workers=4, pin_memory=True)

    print(f"模型：{arch} @ {size}  验证集 macro-F1 = {ckpt.get('val_macro_f1'):.4f}")
    print(f"留出测试集：{len(splits['test'])} 张（从未参与训练或调参）\n")

    p5, pr, y, paths = infer(model, dl, device)
    pred5 = p5.argmax(1) + 1
    y_r = np.isin(y, list(HIGH_RISK)).astype(int)

    acc = accuracy_score(y, pred5)
    f1m = f1_score(y, pred5, average="macro")
    rec = recall_score(y, pred5, average=None, labels=[1, 2, 3, 4, 5], zero_division=0)
    pre = precision_score(y, pred5, average=None, labels=[1, 2, 3, 4, 5], zero_division=0)
    f1c = f1_score(y, pred5, average=None, labels=[1, 2, 3, 4, 5], zero_division=0)
    cm = confusion_matrix(y, pred5, labels=[1, 2, 3, 4, 5])
    auroc = float(roc_auc_score(y_r, pr))

    prd = pr >= 0.5
    tp = int(((prd == 1) & (y_r == 1)).sum()); fn = int(((prd == 0) & (y_r == 1)).sum())
    tn = int(((prd == 0) & (y_r == 0)).sum()); fp = int(((prd == 1) & (y_r == 0)).sum())
    sens = tp / max(tp + fn, 1); spec = tn / max(tn + fp, 1)
    s90, f90 = sens_at_spec(y_r, pr, 0.90)

    oca_as_pre = int(cm[4, 1] + cm[4, 2] + cm[4, 3])

    print("=" * 56)
    print("留出测试集结果（对外可报）")
    print(f"  五分类 macro-F1 = {f1m:.4f}")
    print(f"  五分类准确率    = {acc:.4f}")
    print(f"  高风险 AUROC    = {auroc:.4f}")
    print(f"  灵敏度@0.5      = {sens:.4f}   特异度@0.5 = {spec:.4f}")
    print(f"  灵敏度@特异度90% = {s90:.4f}（此时特异度 {1-f90:.3f}）")
    print(f"  癌被判成癌前     = {oca_as_pre}/{int(cm[4].sum())}"
          f"  ({oca_as_pre/max(cm[4].sum(),1)*100:.1f}%)")
    print("-" * 56)
    print("  逐类：      精确率   召回率   F1")
    for i, c in enumerate([1, 2, 3, 4, 5]):
        print(f"    {NAMES[c]:<8} {pre[i]:>7.2f} {rec[i]:>8.2f} {f1c[i]:>6.2f}")
    print("=" * 56)

    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    out = ROOT / "runs" / "01" / "dinov3-b-final" / "test_eval" / f"heldout_{stamp}"
    out.mkdir(parents=True, exist_ok=True)

    metrics = {
        "split": "test", "n_test": len(y), "ckpt": str(Path(args.ckpt).name),
        "acc5": float(acc), "macro_f1_5": float(f1m),
        "per_class_recall": {NAMES[c]: float(rec[i]) for i, c in enumerate([1, 2, 3, 4, 5])},
        "per_class_precision": {NAMES[c]: float(pre[i]) for i, c in enumerate([1, 2, 3, 4, 5])},
        "per_class_f1": {NAMES[c]: float(f1c[i]) for i, c in enumerate([1, 2, 3, 4, 5])},
        "risk_auroc": auroc, "risk_sens": float(sens), "risk_spec": float(spec),
        "sens_at_spec90": s90,
        "oca_as_precancer": oca_as_pre,
        "confusion_matrix": cm.tolist(),
        "note": "留出测试集，只跑一次；未参与任何调参",
    }
    (out / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    with open(out / "preds_test.csv", "w", encoding="utf-8") as f:
        f.write("id,label,prob_1,prob_2,prob_3,prob_4,prob_5,prob_risk\n")
        for i, p in enumerate(paths):
            row = [p, int(y[i])] + [f"{v:.6f}" for v in p5[i]] + [f"{pr[i]:.6f}"]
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
        fig.savefig(out / "confusion_matrix_test.png", dpi=130); plt.close(fig)
    except Exception as e:
        print(f"[!] 混淆矩阵没画出来：{e}")

    print(f"\n结果已保存：{out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
