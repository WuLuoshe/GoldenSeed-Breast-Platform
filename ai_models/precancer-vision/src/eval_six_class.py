"""六分类模型补充评估：AUROC、置信区间、与 v1.5 的配对比较。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import timm
import torch
from PIL import Image
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms as T
from sklearn.metrics import roc_auc_score, f1_score

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from step9_six_class import build_items, ROOTS, SIZE          # noqa: E402
from step2_finetune import DualHead                          # noqa: E402

HIGH_RISK = {1, 3, 4}      # 0-based: OLK(1) OSF(3) OCA(4)


class DS(Dataset):
    def __init__(self, items, idx, tf):
        self.items, self.idx, self.tf = items, idx, tf

    def __len__(self):
        return len(self.idx)

    def __getitem__(self, i):
        it = self.items[self.idx[i]]
        img = Image.open(ROOTS[it["root"]] / it["rel"]).convert("RGB")
        return self.tf(img), it["label"] - 1


def wilson(k: int, n: int, z: float = 1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def main() -> int:
    items, splits = build_items()
    ck = torch.load(ROOT / "runs/sixclass/best6.pt", map_location="cpu", weights_only=False)
    mean, std = ck["mean"], ck["std"]
    tf = T.Compose([T.Resize(int(SIZE * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                    T.CenterCrop(SIZE), T.ToTensor(), T.Normalize(mean, std)])

    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    m = DualHead(bb, bb.num_features)
    m.five = torch.nn.Linear(bb.num_features, 6)
    st = {k.replace("backbone.", "backbone."): v for k, v in ck["state_dict"].items()}
    m.load_state_dict(st)
    m.eval().cuda()

    def run(idx):
        dl = DataLoader(DS(items, idx, tf), batch_size=32, shuffle=False, num_workers=4)
        P, Y = [], []
        with torch.no_grad():
            for x, y in dl:
                with torch.autocast("cuda", dtype=torch.bfloat16):
                    l6, _ = m(x.cuda())
                P.append(torch.softmax(l6.float(), 1).cpu().numpy())
                Y.append(y.numpy())
        return np.vstack(P), np.concatenate(Y)

    P, Y = run(splits["test"])
    five = Y < 5
    pred5 = P[five, :5].argmax(1)
    f1 = f1_score(Y[five], pred5, average="macro")

    p_high = P[five][:, [1, 3, 4]].sum(1)
    y_high = np.isin(Y[five], list(HIGH_RISK)).astype(int)
    auc = roc_auc_score(y_high, p_high)

    ben = Y == 5
    nb = int(ben.sum())
    predb = P[ben].argmax(1)
    k = int((predb == 5).sum())
    lo, hi = wilson(k, nb)

    print("=" * 58)
    print(f"自有测试集（前 5 类，n={int(five.sum())}）")
    print(f"  macro-F1      = {f1:.4f}   （v1.5 = 0.8676，Δ = {f1-0.8676:+.4f}）")
    print(f"  高危 AUROC    = {auc:.4f}   （v1.5 = 0.9892，Δ = {auc-0.9892:+.4f}）")
    print(f"\n斯里兰卡良性留出（n={nb}）")
    print(f"  判为良性      = {k}/{nb} = {k/nb*100:.1f}%   95%CI [{lo*100:.1f}, {hi*100:.1f}]")
    print(f"  误报为癌前/癌 = {(nb-k)}/{nb} = {(nb-k)/nb*100:.1f}%   （v1.5 = 67.7%）")

    out = {"ours_test_f1": float(f1), "ours_test_auroc": float(auc),
           "benign_n": nb, "benign_correct": k,
           "benign_rate": k / nb if nb else None,
           "benign_ci": [lo, hi]}
    (ROOT / "results/sixclass_eval.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n已保存 results/sixclass_eval.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
