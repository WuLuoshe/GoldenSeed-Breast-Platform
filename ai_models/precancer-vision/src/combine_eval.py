"""两阶段推理评估：五分类模型 + 专门的「癌 vs 其余」二分类器组合。

规则：
    p_oca >= t  →  判为口腔癌
    否则        →  在 Normal/OLK/OLP/OSF 四类里取 argmax（用五分类概率重新归一化）

阈值 t 在 **val** 上选（最大化 macro-F1），再原样用到 test / 外部集。

用法：
    python src/combine_eval.py --five runs/01/dinov3-b-final --oca runs/01/oca-binary-dinov3-b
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
from sklearn.metrics import accuracy_score, f1_score, recall_score, roc_auc_score, roc_curve
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from predict import DualHead                     # noqa: E402
from step2_oca_binary import OcaNet              # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG_ROOT = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
BMIOCD = ROOT / "external" / "BMIOCD"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
OCA = 5
HIGH_RISK = {2, 4, 5}


def load_five(p, device):
    ck = torch.load(p, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    m = DualHead(bb, bb.num_features)
    m.load_state_dict(ck["state_dict"])
    return m.to(device).eval(), ck


def load_oca(p, device):
    ck = torch.load(p, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    m = OcaNet(bb, bb.num_features)
    m.load_state_dict(ck["state_dict"])
    return m.to(device).eval(), ck


@torch.no_grad()
def infer_five(model, paths, tf, device, tta=True):
    P5, PR = [], []
    for st in range(0, len(paths), 32):
        xs = torch.stack([tf(Image.open(p).convert("RGB")) for p in paths[st:st + 32]]).to(device)
        vs = [xs] + ([torch.flip(xs, dims=[3])] if tta else [])
        a5, a2 = [], []
        for v in vs:
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, l2 = model(v)
            a5.append(torch.softmax(l5.float(), 1).cpu().numpy())
            a2.append(torch.softmax(l2.float(), 1).cpu().numpy()[:, 1])
        P5.append(np.mean(a5, 0)); PR.append(np.mean(a2, 0))
    return np.vstack(P5), np.concatenate(PR)


@torch.no_grad()
def infer_oca(model, paths, tf, device, tta=True):
    out = []
    for st in range(0, len(paths), 32):
        xs = torch.stack([tf(Image.open(p).convert("RGB")) for p in paths[st:st + 32]]).to(device)
        vs = [xs] + ([torch.flip(xs, dims=[3])] if tta else [])
        acc = []
        for v in vs:
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l = model(v)
            acc.append(torch.softmax(l.float(), 1)[:, 1].cpu().numpy())
        out.append(np.mean(acc, 0))
    return np.concatenate(out)


def decide(p5, p_oca, t):
    """两阶段决策：只在「五分类判成癌前（OLK/OLP/OSF）且二分类器认为像癌」时升级为 OCA。

    不做覆盖式替换 —— 那样会把五分类已经判对的其它类挤掉。
    """
    pred = p5.argmax(1) + 1
    promote = np.isin(pred, [2, 3, 4]) & (p_oca >= t)
    return np.where(promote, OCA, pred)


def report(y, pred, prob_risk=None, tag=""):
    f1 = f1_score(y, pred, average="macro")
    rec = recall_score(y, pred, average=None, labels=[1, 2, 3, 4, 5], zero_division=0)
    oca_as_pre = int(sum(1 for a, b in zip(y, pred) if a == OCA and b in (2, 3, 4)))
    d = {"tag": tag, "n": len(y), "acc5": round(accuracy_score(y, pred), 4),
         "macro_f1_5": round(float(f1), 4),
         "per_class_recall": {NAMES[c]: round(float(v), 3) for c, v in zip([1, 2, 3, 4, 5], rec)},
         "oca_as_precancer": oca_as_pre, "n_oca": int((y == OCA).sum())}
    if prob_risk is not None:
        d["risk_auroc"] = round(float(roc_auc_score(np.isin(y, list(HIGH_RISK)).astype(int), prob_risk)), 4)
    return d


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--five", required=True, action="append")
    ap.add_argument("--oca", required=True, action="append")
    ap.add_argument("--no-tta", action="store_true")
    args = ap.parse_args()
    tta = not args.no_tta

    device = "cuda" if torch.cuda.is_available() else "cpu"
    fives = []
    for d in args.five:
        for c in sorted(Path(d).rglob("best.pt")):
            fives.append(c)
    ocas = []
    for d in args.oca:
        for c in sorted(Path(d).rglob("best_oca.pt")):
            ocas.append(c)
    if not fives or not ocas:
        print(f"[X] 缺少权重：five={len(fives)} oca={len(ocas)}")
        return 1
    print(f"五分类模型 {len(fives)} 个，OCA 二分类 {len(ocas)} 个，TTA={tta}\n")

    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]

    data = {}
    for split in ("val", "test"):
        ids = splits[split]
        data[split] = ([IMG_ROOT / items[i]["path"] for i in ids],
                       np.array([items[i]["label"] for i in ids]))

    ext = []
    for p in sorted(BMIOCD.rglob("*")):
        if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}:
            j = " ".join(x.lower() for x in p.parts[-3:])
            non = any(k in j for k in ("non_cancer", "non cancer", "noncancer"))
            if "cancer" in j and not non:
                ext.append((p, 1))      # 癌
            elif non:
                ext.append((p, 0))      # 非癌
    if ext:
        data["external"] = ([p for p, _ in ext], np.array([lb for _, lb in ext]))

    # ---- 推理（每个 split 只跑一遍） ----
    P5s, PRs, POs = {}, {}, {}
    for split, (paths, y) in data.items():
        a5, a2, ao = [], [], []
        for ck in fives:
            m, c = load_five(ck, device)
            tf = T.Compose([T.Resize((c.get("size", 384),) * 2), T.ToTensor(),
                            T.Normalize(c["mean"], c["std"])])
            p5, pr = infer_five(m, paths, tf, device, tta)
            a5.append(p5); a2.append(pr)
            del m; torch.cuda.empty_cache()
        for ck in ocas:
            m, c = load_oca(ck, device)
            tf = T.Compose([T.Resize((c.get("size", 384),) * 2), T.ToTensor(),
                            T.Normalize(c["mean"], c["std"])])
            ao.append(infer_oca(m, paths, tf, device, tta))
            del m; torch.cuda.empty_cache()
        P5s[split], PRs[split], POs[split] = np.mean(a5, 0), np.mean(a2, 0), np.mean(ao, 0)
        print(f"  推理完成：{split} ({len(paths)} 张)")

    # ---- 阈值在 val 上选 ----
    yv = data["val"][1]
    best = None
    for t in np.arange(0.05, 0.96, 0.01):
        pred = decide(P5s["val"], POs["val"], t)
        f1 = f1_score(yv, pred, average="macro")
        if best is None or f1 > best[1]:
            best = (float(t), float(f1))
    th = best[0]
    print(f"\n阈值在 val 上选为 t={th:.2f}（val macro-F1={best[1]:.4f}）\n")

    out = {"threshold": th, "n_five": len(fives), "n_oca": len(ocas), "tta": tta, "results": {}}

    # 单阶段对照
    for split, (paths, y) in data.items():
        single = P5s[split].argmax(1) + 1
        out["results"][f"{split}_single"] = report(y, single, PRs[split], "single")
        two = decide(P5s[split], POs[split], th)
        out["results"][f"{split}_two_stage"] = report(y, two, PRs[split], "two_stage")

    # 外部集：癌 vs 非癌 AUROC（两种打分）
    if "external" in data:
        ybin = data["external"][1]
        auc_single = float(roc_auc_score(ybin, P5s["external"][:, 4]))
        auc_two = float(roc_auc_score(ybin, POs["external"]))
        fpr, tpr, _ = roc_curve(ybin, POs["external"])
        i = int(np.argmin(np.abs(fpr - 0.10)))
        out["results"]["external_auroc_single"] = round(auc_single, 4)
        out["results"]["external_auroc_two_stage"] = round(auc_two, 4)
        out["results"]["external_sens90_two_stage"] = round(float(tpr[i]), 4)

    for k, v in out["results"].items():
        if isinstance(v, dict):
            print(f"[{k}] F1={v['macro_f1_5']}  acc={v['acc5']}  OCA召回={v['per_class_recall']['OCA']}"
                  f"  癌→癌前={v['oca_as_precancer']}/{v['n_oca']}")
        else:
            print(f"[{k}] {v}")

    p = ROOT / "results" / "two_stage_eval.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存：{p.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
