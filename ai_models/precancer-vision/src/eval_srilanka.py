"""在斯里兰卡数据集上评估现有模型（跨人群 / 跨采集条件）。

这个数据集模型从未见过（方案 B 只用过 SMART-OM），所以是真正的外部验证。
额外做槟榔咀嚼者分层——这是当前模型最没有把握的人群。

用法：
    python src/eval_srilanka.py --tta 0
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
import timm
from PIL import Image, ImageOps
from sklearn.metrics import confusion_matrix, f1_score, recall_score, roc_auc_score
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import DualHead      # noqa: E402

IDX = ROOT / "datasets" / "srilanka" / "index.json"
SRC = ROOT / "datasets" / "srilanka"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
HIGH_RISK = {2, 4, 5}


@torch.no_grad()
def infer(model, paths, mean, std, device, tta: bool, bs=16):
    sizes = [(384, False), (448, False), (512, False), (384, True)] if tta else [(384, False)]

    def tf(s):
        return T.Compose([T.Resize(int(s * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                          T.CenterCrop(s), T.ToTensor(), T.Normalize(mean, std)])

    P5, PR = [], []
    for st in range(0, len(paths), bs):
        chunk = paths[st:st + bs]
        acc5, accr = 0.0, 0.0
        for s, fl in sizes:
            ims = [Image.open(p).convert("RGB") for p in chunk]
            if fl:
                ims = [ImageOps.mirror(im) for im in ims]
            xs = torch.stack([tf(s)(im) for im in ims]).to(device)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, l2 = model(xs)
            acc5 = acc5 + torch.softmax(l5.float(), 1).cpu().numpy()
            accr = accr + torch.softmax(l2.float(), 1)[:, 1].cpu().numpy()
        P5.append(acc5 / len(sizes))
        PR.append(accr / len(sizes))
        if st % 320 == 0:
            print(f"   {st}/{len(paths)}", flush=True)
    return np.vstack(P5), np.concatenate(PR)


def report(name, y, p5, pr):
    pred = p5.argmax(1) + 1
    f1 = f1_score(y, pred, average="macro")
    rec = recall_score(y, pred, average=None, labels=[1, 2, 3, 4, 5], zero_division=0)
    risk_score = p5[:, [1, 3, 4]].sum(1)
    ybin = np.isin(y, list(HIGH_RISK)).astype(int)
    auc = roc_auc_score(ybin, risk_score) if len(np.unique(ybin)) > 1 else float("nan")
    print(f"\n【{name}】 n={len(y)}")
    print(f"  macro-F1 = {f1:.4f}    高风险 AUROC = {auc:.4f}")
    print("  逐类召回: " + "  ".join(f"{NAMES[c]}={rec[i]:.2f}" for i, c in enumerate([1, 2, 3, 4, 5])))
    return {"n": int(len(y)), "f1": float(f1), "auroc": float(auc),
            "recall": {NAMES[c]: float(rec[i]) for i, c in enumerate([1, 2, 3, 4, 5])}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="models/current/best.pt")
    ap.add_argument("--tta", type=int, default=0)
    ap.add_argument("--fold", type=int, default=None, help="只评估指定折（留出患者）")
    ap.add_argument("--out", default="results/srilanka_eval.json")
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    d = json.loads(IDX.read_text(encoding="utf-8"))
    BAD = {"N-260-01"}          # 唯一一张截断图，剔除
    items = [it for it in d["items"] if it["image"] not in BAD]
    if args.fold is not None:
        items = [it for it in items if it["fold"] == args.fold]
        n_pat = len({it["patient"] for it in items})
        print(f"仅评估 fold {args.fold}：{len(items)} 张 / {n_pat} 位患者（留出）")
    paths = [SRC / it["path"] for it in items]
    y = np.array([it["class"] for it in items])
    betel = d["patient_betel"]

    ck = torch.load(args.ckpt, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    model = DualHead(bb, bb.num_features)
    model.load_state_dict(ck["state_dict"])
    model.to(device).eval()
    print(f"模型：{Path(args.ckpt).parent.name}  TTA={'on' if args.tta else 'off'}  样本 {len(paths)}")

    p5, pr = infer(model, paths, ck["mean"], ck["std"], device, bool(args.tta))

    out = {"overall": report("全部（斯里兰卡）", y, p5, pr)}

    # 按槟榔分层
    is_betel = np.array([betel.get(it["patient"], "?") == "Yes" for it in items])
    for flag, nm in [(True, "槟榔咀嚼者"), (False, "非咀嚼者")]:
        m = is_betel if flag else ~is_betel
        if m.sum() > 20 and len(np.unique(y[m])) > 1:
            out[nm] = report(nm, y[m], p5[m], pr[m])

    # 混淆矩阵
    pred = p5.argmax(1) + 1
    cm = confusion_matrix(y, pred, labels=[1, 2, 3, 4, 5])
    print("\n混淆矩阵（行=真实，列=预测）")
    print("        " + "".join(f"{NAMES[c]:>8}" for c in [1, 2, 3, 4, 5]))
    for i, c in enumerate([1, 2, 3, 4, 5]):
        print(f"{NAMES[c]:<8}" + "".join(f"{cm[i][j]:>8}" for j in range(5)))
    out["confusion_matrix"] = cm.tolist()

    # 癌→癌前
    oca = y == 5
    out["oca_as_precancer"] = int(sum(1 for a, b in zip(y[oca], pred[oca]) if b in (2, 3, 4)))
    out["n_oca"] = int(oca.sum())
    print(f"\n癌→癌前: {out['oca_as_precancer']}/{out['n_oca']}")

    (ROOT / args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存 {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
