"""多种子集成 + 保形风险控制的转诊阈值。

A. 集成：把多个种子的 softmax 概率平均（我们已有 3 个 planB 种子，从未集成过）
B. 保形阈值：在"校准患者"上找阈值，使异常检出灵敏度 >= 目标，
   再在"评测患者"上检验是否兑现。

手机测试集按患者对半分（校准 / 评测），避免用评测数据调阈值。

用法：
    python src/ensemble_seeds.py
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch
import timm
from PIL import Image
from sklearn.metrics import f1_score, recall_score, roc_auc_score, roc_curve
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import DualHead      # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
HIGH_RISK = {2, 4, 5}
EX = {".jpg", ".jpeg", ".png"}


def load(path, device):
    ck = torch.load(path, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    m = DualHead(bb, bb.num_features)
    m.load_state_dict(ck["state_dict"])
    m.to(device).eval()
    size = ck.get("size", 384)
    tf = T.Compose([T.Resize(int(size * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                    T.CenterCrop(size), T.ToTensor(), T.Normalize(ck["mean"], ck["std"])])
    return m, tf


@torch.no_grad()
def probs(model, tf, items, device, bs=32):
    P5, PR = [], []
    for st in range(0, len(items), bs):
        chunk = items[st:st + bs]
        xs = torch.stack([tf(Image.open(p).convert("RGB")) for p, _ in chunk]).to(device)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            l5, l2 = model(xs)
        P5.append(torch.softmax(l5.float(), 1).cpu().numpy())
        PR.append(torch.softmax(l2.float(), 1)[:, 1].cpu().numpy())
    return np.vstack(P5), np.concatenate(PR)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpts", nargs="+", default=None)
    ap.add_argument("--target-sens", type=float, default=0.95)
    ap.add_argument("--out", default="results/ensemble_seeds.json")
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    ckpts = args.ckpts or [
        str(ROOT / "runs/planB/seed0_20261104-1316/best.pt"),
        str(ROOT / "runs/planB/seed1_20261104-1333/best.pt"),
        str(ROOT / "runs/planB/seed2_20261104-1344/best.pt"),
    ]
    ckpts = [c for c in ckpts if Path(c).exists()]
    print(f"集成 {len(ckpts)} 个模型")
    for c in ckpts:
        print("  " + Path(c).parent.name)

    models = [load(c, device) for c in ckpts]

    # ---------- 数据集 ----------
    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]
    sets = {}
    sets["自有测试集"] = ([(IMG / items[i]["path"], items[i]["label"]) for i in splits["test"]],
                       [items[i]["label"] for i in splits["test"]])
    sets["自有验证集"] = ([(IMG / items[i]["path"], items[i]["label"]) for i in splits["val"]],
                       [items[i]["label"] for i in splits["val"]])

    mf = json.loads((ROOT / "datasets/smart_split/test_manifest.json").read_text(encoding="utf-8"))
    phone = [(Path(mf["smart_root"]) / it["path"], it["label"], it["patient"]) for it in mf["items"]]
    bmi = [(p, 1 if ("Cancer" in p.parts and "Non_Cancer" not in p.parts) else 0)
           for p in (ROOT / "external/BMIOCD").rglob("*") if p.is_file() and p.suffix.lower() in EX]

    # ---------- 集成推理 ----------
    def ens_predict(pairs):
        P5 = None; PR = None
        for m, tf in models:
            p5, pr = probs(m, tf, [(p, 0) for p, _ in pairs], device)
            P5 = p5 if P5 is None else P5 + p5
            PR = pr if PR is None else PR + pr
        return P5 / len(models), PR / len(models)

    print("\n" + "=" * 60)
    print("① 内部测试集：先看每个单模型，再看集成")
    y = np.array(sets["自有测试集"][1])
    for i, (m, tf) in enumerate(models):
        p5i, _ = probs(m, tf, [(p, 0) for p, _ in sets["自有测试集"][0]], device)
        f1i = f1_score(y, p5i.argmax(1) + 1, average="macro")
        print(f"   {Path(ckpts[i]).parent.name}: F1 = {f1i:.4f}")
    p5, pr = ens_predict(sets["自有测试集"][0])
    pred = p5.argmax(1) + 1
    f1 = f1_score(y, pred, average="macro")
    rec = recall_score(y, pred, average=None, labels=[1, 2, 3, 4, 5], zero_division=0)
    auc = roc_auc_score(np.isin(y, list(HIGH_RISK)).astype(int), pr)
    oca_pre = int(sum(1 for a, b in zip(y, pred) if a == 5 and b in (2, 3, 4)))
    print(f"   集成: macro-F1 = {f1:.4f}   （单模型均值 0.8538）")
    print(f"   高风险 AUROC = {auc:.4f}")
    print("   逐类召回: " + "  ".join(f"{NAMES[c]}={rec[i]:.2f}" for i, c in enumerate([1, 2, 3, 4, 5])))
    print(f"   癌→癌前 = {oca_pre}/{int((y == 5).sum())}")

    print("\n② 集成后的手机影像（患者级留出）")
    p5p, prp = ens_predict([(p, l) for p, l, _ in phone])
    yp = np.array([l for _, l, _ in phone])
    pat = np.array([pt for _, _, pt in phone])
    ab = (yp != 1).astype(int)
    ab_score = 1.0 - p5p[:, 0]                       # 异常分 = 1 - p(Normal)
    fpr, tpr, _ = roc_curve(ab, ab_score)
    print(f"  正常 vs 异常 AUROC = {roc_auc_score(ab, ab_score):.4f}")
    print(f"  五分类准确率 = {(p5p.argmax(1) + 1 == yp).mean():.4f}")

    # ---------- 保形风险控制：按患者对半分 ----------
    print("\n③ 保形阈值（手机测试集按患者对半分：校准 / 评测）")
    uniq = np.unique(pat)
    rng = np.random.default_rng(42)
    rng.shuffle(uniq)
    cal_p = set(uniq[:len(uniq) // 2])
    cal = np.array([p in cal_p for p in pat])
    ev = ~cal

    # 在校准半区找满足目标灵敏度的**最高**阈值（即特异度最好的那个）
    thr_grid = np.linspace(0.98, 0.02, 193)          # 从高到低
    best_thr = None
    for t in thr_grid:
        s = (ab_score[cal] >= t).astype(int)
        sens = s[ab[cal] == 1].mean() if (ab[cal] == 1).any() else 0
        if sens >= args.target_sens:
            best_thr = float(t)
            break
    print(f"  校准区患者 {len(cal_p)} 位 / 评测区 {len(uniq)-len(cal_p)} 位")
    print(f"  目标灵敏度 >= {args.target_sens:.0%}  →  阈值 {best_thr:.3f}")

    if best_thr is not None:
        for name, mask in [("校准区", cal), ("评测区", ev)]:
            s = (ab_score[mask] >= best_thr).astype(int)
            sens = s[ab[mask] == 1].mean()
            spec = 1 - s[ab[mask] == 0].mean()
            prev = ab[mask].mean()
            ppv = sens * prev / max(sens * prev + (1 - spec) * (1 - prev), 1e-9)
            print(f"  {name}: 灵敏度 {sens:.3f}  特异度 {spec:.3f}  患病率 {prev:.1%}  PPV {ppv:.3f}")

    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "ensemble": [Path(c).parent.name for c in ckpts],
        "internal_f1": float(f1), "internal_auroc": float(auc),
        "phone_abnormal_auroc": float(roc_auc_score(ab, ab_score)),
        "threshold": best_thr, "target_sens": args.target_sens,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存 {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
