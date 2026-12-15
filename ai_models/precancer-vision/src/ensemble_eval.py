"""集成 + TTA 评估：把多个种子/多个视角的概率平均，看能提多少。

不需要训练，直接用已有的 best.pt。

用法：
    # 单模型基线（对照）
    python src/ensemble_eval.py --run runs/01/dinov3-b-final --tag single

    # 5 种子集成
    python src/ensemble_eval.py --run runs/01/dinov3-b-final --tag ens5

    # 集成 + 水平翻转 TTA
    python src/ensemble_eval.py --run runs/01/dinov3-b-final --tag ens5_tta --tta
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import torch
import timm
from PIL import Image
from sklearn.metrics import accuracy_score, f1_score, recall_score, roc_auc_score, roc_curve
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from predict import DualHead                # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG_ROOT = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
BMIOCD = ROOT / "external" / "BMIOCD"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
HIGH_RISK = {2, 4, 5}
OCA_IDX = 4
IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def load_model(path, device):
    ck = torch.load(path, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    m = DualHead(bb, bb.num_features)
    m.load_state_dict(ck["state_dict"])
    return m.to(device).eval(), ck


@torch.no_grad()
def probs_for(model, paths, tf, device, tta=False):
    out5, out2 = [], []
    for st in range(0, len(paths), 32):
        batch = paths[st:st + 32]
        xs = torch.stack([tf(Image.open(p).convert("RGB")) for p in batch]).to(device)
        acc5, acc2 = [], []
        views = [xs] + ([torch.flip(xs, dims=[3])] if tta else [])
        for v in views:
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, l2 = model(v)
            acc5.append(torch.softmax(l5.float(), 1).cpu().numpy())
            acc2.append(torch.softmax(l2.float(), 1).cpu().numpy()[:, 1])
        out5.append(np.mean(acc5, 0))
        out2.append(np.mean(acc2, 0))
    return np.vstack(out5), np.concatenate(out2)


def metrics5(y, p5, prob_risk):
    pred = p5.argmax(1) + 1
    y_r = np.isin(y, list(HIGH_RISK)).astype(int)
    fpr, tpr, _ = roc_curve(y_r, prob_risk)
    i = int(np.argmin(np.abs(fpr - 0.10)))
    return {
        "n": int(len(y)),
        "acc5": float(accuracy_score(y, pred)),
        "macro_f1_5": float(f1_score(y, pred, average="macro")),
        "per_class_recall": {NAMES[c]: float(v) for c, v in
                             zip([1, 2, 3, 4, 5],
                                 recall_score(y, pred, average=None, labels=[1, 2, 3, 4, 5],
                                              zero_division=0))},
        "risk_auroc": float(roc_auc_score(y_r, prob_risk)),
        "sens_at_spec90": float(tpr[i]),
        "oca_as_precancer": int(sum(1 for a, b in zip(y, pred) if a == 5 and b in (2, 3, 4))),
        "n_oca": int((y == 5).sum()),
    }


def metrics_binary(y, score):
    fpr, tpr, _ = roc_curve(y, score)
    i = int(np.argmin(np.abs(fpr - 0.10)))
    return {"n": int(len(y)), "n_cancer": int((y == 1).sum()),
            "auroc": float(roc_auc_score(y, score)), "sens_at_spec90": float(tpr[i])}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, action="append", help="包含若干 best.pt 的目录（可多次指定）")
    ap.add_argument("--tag", default="ens")
    ap.add_argument("--tta", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="只用前 N 个模型（0=全部）")
    args = ap.parse_args()

    seen: dict[str, Path] = {}
    for rd in args.run:
        for c in sorted(Path(rd).rglob("best.pt")):
            key = c.parent.name.split("_")[0]      # seed0 / seed1 ...
            if key not in seen or c.stat().st_mtime > seen[key].stat().st_mtime:
                seen[key] = c
    ckpts = [seen[k] for k in sorted(seen)]
    if args.limit:
        ckpts = ckpts[:args.limit]
    if not ckpts:
        print(f"[X] {args.run} 下没有 best.pt")
        return 1
    print(f"集成 {len(ckpts)} 个模型{'（含翻转 TTA）' if args.tta else ''}")
    for c in ckpts:
        print(f"  - {c.parent.name}")

    device = "cuda" if torch.cuda.is_available() else "cpu"
    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]

    results = {}

    # ---- 内部：val / test ----
    for split in ("val", "test"):
        ids = splits[split]
        paths = [IMG_ROOT / items[i]["path"] for i in ids]
        y = np.array([items[i]["label"] for i in ids])
        P5, PR = [], []
        for ck in ckpts:
            m, ckpt = load_model(ck, device)
            tf = T.Compose([T.Resize((ckpt.get("size", 384),) * 2), T.ToTensor(),
                            T.Normalize(ckpt["mean"], ckpt["std"])])
            p5, pr = probs_for(m, paths, tf, device, tta=args.tta)
            P5.append(p5)
            PR.append(pr)
            del m
            torch.cuda.empty_cache()
        p5, pr = np.mean(P5, 0), np.mean(PR, 0)
        results[split] = metrics5(y, p5, pr)
        print(f"\n[{split}] " + json.dumps(
            {k: (round(v, 4) if isinstance(v, float) else v) for k, v in results[split].items()
             if k in ("n", "acc5", "macro_f1_5", "risk_auroc", "sens_at_spec90", "oca_as_precancer")},
            ensure_ascii=False))

    # ---- 外部：BMIOCD ----
    ext = []
    for p in sorted(BMIOCD.rglob("*")):
        if p.is_file() and p.suffix.lower() in IMG_EXT:
            parts = [x.lower() for x in p.parts]
            joined = " ".join(parts[-3:])
            non = any(k in joined for k in ("non_cancer", "non cancer", "noncancer"))
            can = ("cancer" in joined) and not non
            if can:
                ext.append((p, 1))
            elif non:
                ext.append((p, 0))
    if ext:
        paths = [p for p, _ in ext]
        y = np.array([lb for _, lb in ext])
        SC = []
        for ck in ckpts:
            m, ckpt = load_model(ck, device)
            tf = T.Compose([T.Resize((ckpt.get("size", 384),) * 2), T.ToTensor(),
                            T.Normalize(ckpt["mean"], ckpt["std"])])
            p5, _ = probs_for(m, paths, tf, device, tta=args.tta)
            SC.append(p5[:, OCA_IDX])
            del m
            torch.cuda.empty_cache()
        score = np.mean(SC, 0)
        results["external"] = metrics_binary(y, score)
        print(f"\n[external] " + json.dumps(
            {k: (round(v, 4) if isinstance(v, float) else v) for k, v in results["external"].items()},
            ensure_ascii=False))

    out = ROOT / "results" / f"ensemble_{args.tag}_{datetime.now():%Y%m%d-%H%M}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"tag": args.tag, "n_models": len(ckpts), "tta": args.tta,
                               "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存：{out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
