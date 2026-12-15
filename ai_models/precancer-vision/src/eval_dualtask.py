"""双阶段模型的跨域评估（手机影像 + 外部 BMIOCD）。

双阶段模型的检查点结构与单阶段不同（bin / sub / risk 三个头），
不能直接用 eval_smart_test / eval_external。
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
from sklearn.metrics import roc_auc_score, roc_curve
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from step6_dualtask import TwoStageNet, combine, ABNORMAL_CLASSES      # noqa: E402

EX = {".jpg", ".jpeg", ".png"}


def load(ckpt, device):
    ck = torch.load(ckpt, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    m = TwoStageNet(bb)
    m.load_state_dict(ck["state_dict"])
    m.to(device).eval()
    size = ck.get("size", 384)
    tf = T.Compose([T.Resize(int(size * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                    T.CenterCrop(size), T.ToTensor(), T.Normalize(ck["mean"], ck["std"])])
    return m, tf


@torch.no_grad()
def run(model, items, tf, device, bs=32):
    PB, PS, PR = [], [], []
    for st in range(0, len(items), bs):
        chunk = items[st:st + bs]
        xs = torch.stack([tf(Image.open(p).convert("RGB")) for p, _ in chunk]).to(device)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            lb, ls, lr = model(xs)
        PB.append(torch.softmax(lb.float(), 1)[:, 1].cpu().numpy())
        PS.append(torch.softmax(ls.float(), 1).cpu().numpy())
        PR.append(torch.softmax(lr.float(), 1)[:, 1].cpu().numpy())
    return np.concatenate(PB), np.vstack(PS), np.concatenate(PR)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True)
    args = ap.parse_args()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model, tf = load(args.ckpt, device)

    # 手机影像：患者级留出
    mf = json.loads((ROOT / "datasets/smart_split/test_manifest.json").read_text(encoding="utf-8"))
    items = [(Path(mf["smart_root"]) / it["path"], it["label"]) for it in mf["items"]]
    PB, PS, PR = run(model, items, tf, device)
    y = np.array([l for _, l in items])
    ab = (y != 1).astype(int)
    fpr, tpr, _ = roc_curve(ab, PB)
    i90 = int(np.argmin(np.abs(fpr - 0.10)))
    auc_ab = roc_auc_score(ab, PB)
    pred = combine(np.ones(len(PB)) if False else PB, PS)
    # 五分类视角：手机域没有 OLP，按映射类算集合
    mapped_correct = float((pred + 1 == y).mean())
    print(f"手机影像（患者级留出，{len(items)} 张）")
    print(f"  正常 vs 异常 AUROC = {auc_ab:.4f}   灵敏度@特异度90% = {tpr[i90]:.4f}")
    print(f"  五分类准确率（映射标签）= {mapped_correct:.4f}")

    # 外部 BMIOCD：用头 B 的 OCA 概率 + 风险头
    bmi = ROOT / "external" / "BMIOCD"
    if bmi.exists():
        raw = [p for p in bmi.rglob("*") if p.is_file() and p.suffix.lower() in EX]
        labs = []
        for p in raw:
            pos = "Cancer" in p.parts and "Non_Cancer" not in p.parts
            labs.append(1 if pos else 0)
        PB2, PS2, PR2 = run(model, list(zip(raw, labs)), tf, device)
        p_oca = PS2[:, ABNORMAL_CLASSES.index(5)]
        print(f"\n外部 BMIOCD（{len(raw)} 张，癌 vs 非癌）")
        print(f"  AUROC（头B 的 OCA 概率）= {roc_auc_score(labs, p_oca):.4f}")
        print(f"  AUROC（风险头）          = {roc_auc_score(labs, PR2):.4f}")
        f2, t2, _ = roc_curve(labs, p_oca)
        j = int(np.argmin(np.abs(f2 - 0.10)))
        print(f"  灵敏度@特异度90%         = {t2[j]:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
