"""在 SMART-OM 上测"手机影像"性能。

⚠️ 只有未在 SMART-OM 上训练过的模型才有效（如 runs/01/dinov3-b-letterbox）。
   planB 用了 SMART 做预训练，不能拿它当测试集。

两个指标：
1. 筛查视角：Normal vs 异常（OPMD + Cancer）—— 这才是"要不要上报"的问题
2. 分类视角：映射到我们四类（Normal/OLK/OSF/OCA，SMART 没有 OLP）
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

SMART = ROOT / "datasets" / "smart_om" / "raw" / "SMART-OM"
EX = {".jpg", ".jpeg", ".png"}
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
HIGH_RISK = {2, 4, 5}


def norm_stem_public(s: str) -> str:
    import re
    return re.sub(r"\.(jpg|jpeg|png)$", "", str(s).strip(), flags=re.I).upper().replace(" ", "")


def load_model(ckpt, device):
    ck = torch.load(ckpt, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    m = DualHead(bb, bb.num_features)
    m.load_state_dict(ck["state_dict"])
    return m.to(device).eval(), ck


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--limit", type=int, default=0, help="每类最多取 N 张（0=全部）")
    ap.add_argument("--manifest", default=None, help="用患者级留出的 test_manifest.json")
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model, ck = load_model(args.ckpt, device)
    size = ck.get("size", 384)
    lb = bool(ck.get("letterbox", "letterbox" in args.ckpt.lower()))
    if lb:
        tf = T.Compose([T.Resize(int(size * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                        T.CenterCrop(size), T.ToTensor(), T.Normalize(ck["mean"], ck["std"])])
    else:
        tf = T.Compose([T.Resize((size, size)), T.ToTensor(), T.Normalize(ck["mean"], ck["std"])])
    print(f"模型 {Path(args.ckpt).parent.name}  letterbox={lb}")

    # 收集：Normal / OPMD(白斑、纤维化) / Cancer
    items = []
    if args.manifest:
        mf = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
        for it in mf["items"]:
            p = Path(mf["smart_root"]) / it["path"]
            items.append((p, it["label"], f"cls{it['label']}"))
        print(f"使用患者级留出清单：{len(items)} 张")
    else:
        for cls, tag5 in [("01. Normal", 1), ("03. OPMD", None), ("04. Oral Cancer", 5)]:
            base = SMART / cls / "01. Unannotated"
            files = [p for p in base.rglob("*") if p.is_file() and p.suffix.lower() in EX]
            if args.limit and cls == "01. Normal":
                files = files[:args.limit]
            for p in files:
                lb = tag5 if tag5 else labels.get(norm_stem_public(p.stem))
                items.append((p, lb if lb is not None else 1, cls))
    print(f"SMART-OM 图片 {len(items)} 张（Normal {sum(1 for _,t,_ in items if t==1)} / "
          f"OLK {sum(1 for _,t,_ in items if t==2)} / OSF {sum(1 for _,t,_ in items if t==4)} / "
          f"Cancer {sum(1 for _,t,_ in items if t==5)}）")

    # OPMD 细分靠描述符的病灶名，这里简化为：OPMD 一律算"异常"，不细分
    P5, PR = [], []
    with torch.no_grad():
        for st in range(0, len(items), args.bs):
            chunk = items[st:st + args.bs]
            xs = torch.stack([tf(Image.open(p).convert("RGB")) for p, _, _ in chunk]).to(device)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, l2 = model(xs)
            P5.append(torch.softmax(l5.float(), 1).cpu().numpy())
            PR.append(torch.softmax(l2.float(), 1).cpu().numpy()[:, 1])
    P5, PR = np.vstack(P5), np.concatenate(PR)

    # ---- 1) 筛查视角：Normal vs 异常 ----
    y_bin = np.array([0 if t == 1 else 1 for _, t, _ in items])
    auc = roc_auc_score(y_bin, PR)
    fpr, tpr, _ = roc_curve(y_bin, PR)
    i90 = int(np.argmin(np.abs(fpr - 0.10)))
    i80 = int(np.argmin(np.abs(fpr - 0.20)))
    print("\n" + "=" * 56)
    print("① 筛查视角：正常 vs 异常（OPMD + 癌症）")
    print(f"   AUROC            = {auc:.4f}")
    print(f"   灵敏度@特异度90% = {tpr[i90]:.4f}")
    print(f"   灵敏度@特异度80% = {tpr[i80]:.4f}")

    # ---- 2) 分类视角：只评估 Normal / OCA ----
    mask = np.array([t in (1, 5) for _, t, _ in items])
    y2 = np.array([t for _, t, _ in items])[mask]
    p2 = P5[mask]
    pred = np.array([1 if p2[i, 0] >= p2[i, 4] else 5 for i in range(len(y2))])
    acc = float((pred == y2).mean())
    print("\n② 分类视角：只取 Normal / Cancer 两类")
    print(f"   二类准确率 = {acc:.4f}   （Normal {int((y2==1).sum())} / Cancer {int((y2==5).sum())}）")
    for c in (1, 5):
        m = y2 == c
        print(f"     {NAMES[c]:<7} 召回 = {(pred[m]==c).mean():.3f}")
    print("=" * 56)

    print("\n③ 模型在这批手机影像上的原始预测分布（前 5 类占比）：")
    top = P5.argmax(1) + 1
    for c in [1, 2, 3, 4, 5]:
        print(f"   {NAMES[c]:<7} 预测为它的比例 {np.mean(top==c)*100:5.1f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
