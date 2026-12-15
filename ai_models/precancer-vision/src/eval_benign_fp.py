"""良性病变假阳性测试：模型会不会把良性病变误报成癌前/癌？

斯里兰卡数据里有 776 张**被我们排除的良性病变**（念珠菌病、创伤性溃疡、口腔扁平苔藓样反应等）。
它们临床上不是癌前病变，但外观常与白斑/苔藓相似——是真实的假阳性来源。

同时对比 728 张真正常，作为基准。

用法：python src/eval_benign_fp.py
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import timm
from PIL import Image
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import DualHead                          # noqa: E402
from build_srilanka_index import map5, patient_of      # noqa: E402

SRC = ROOT / "datasets" / "srilanka"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
RISK_CLASSES = {2, 3, 4, 5}       # 判成任一类即视为"报了病变"
THRESH = 0.195


@torch.no_grad()
def infer(model, paths, mean, std, device, bs=12):
    tf = T.Compose([T.Resize(int(384 * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                    T.CenterCrop(384), T.ToTensor(), T.Normalize(mean, std)])
    P = []
    for st in range(0, len(paths), bs):
        xs = torch.stack([tf(Image.open(p).convert("RGB")) for p in paths[st:st + bs]]).to(device)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            l5, _ = model(xs)
        P.append(torch.softmax(l5.float(), 1).cpu().numpy())
    return np.vstack(P)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="models/current/best.pt")
    ap.add_argument("--out", default="results/benign_fp.json")
    args = ap.parse_args()
    device = "cuda" if torch.cuda.is_available() else "cpu"

    iw = pd.read_csv(SRC / "Imagewise_Data.csv")
    iw.columns = [c.strip() for c in iw.columns]
    rows = []
    for _, r in iw.iterrows():
        name = str(r["Image Name"])
        if name == "N-260-01":
            continue
        cls, _ = map5(r["Clinical Diagnosis"])
        rows.append({"image": name, "cls": cls, "dx": str(r["Clinical Diagnosis"]).strip()})
    df = pd.DataFrame(rows)

    benign = df[df["cls"].isna()]
    normal = df[df["cls"] == 1]
    print(f"良性（排除类）{len(benign)} 张 / 真正常 {len(normal)} 张")

    ck = torch.load(args.ckpt, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    m = DualHead(bb, bb.num_features)
    m.load_state_dict(ck["state_dict"])
    m.to(device).eval()

    res = {}
    for tag, sub in (("benign", benign), ("normal", normal)):
        paths = [SRC / "Images" / f"{n}.jpg" for n in sub["image"]]
        p = infer(m, paths, ck["mean"], ck["std"], device)
        pred = p.argmax(1) + 1
        flagged = np.isin(pred, list(RISK_CLASSES))
        # 转诊口径：判为病变 且 高危分 >= 阈值
        high = np.where(pred == 5, p[:, 4],
                        np.where(pred == 2, p[:, 1],
                                 np.where(pred == 3, p[:, 2], p[:, 3])))
        res[tag] = {"p": p, "pred": pred, "flagged": flagged, "sub": sub}

    print("\n" + "=" * 62)
    print("① 判成「病变」的比例（判成 OLK/OLP/OSF/OCA 之一）")
    for tag, label in (("normal", "真正常"), ("benign", "良性病变")):
        r = res[tag]
        print(f"   {label:<8} {r['flagged'].mean()*100:5.1f}%   "
              f"预测分布: " + "  ".join(
                  f"{NAMES[c]}={np.mean(r['pred']==c)*100:.0f}%" for c in [1, 2, 3, 4, 5]))

    print("\n② 良性病变逐诊断的误报率（判成病变的比例，前 12 位）")
    ben = res["benign"]
    by = defaultdict(list)
    for i, dx in enumerate(ben["sub"]["dx"]):
        by[dx].append(bool(ben["flagged"][i]))
    stats = sorted(((k, len(v), sum(v) / len(v)) for k, v in by.items()),
                   key=lambda x: (-x[1]))
    for k, n, rate in stats[:12]:
        print(f"   {k:<32} n={n:>3}  误报 {rate*100:5.1f}%")

    # 汇总
    n_flag = int(ben["flagged"].sum())
    norm_flag = int(res["normal"]["flagged"].sum())
    print("\n" + "=" * 62)
    n_ben = len(ben["sub"])\r\n    print(f"良性病变被误报为病变: {n_flag}/{n_ben} = {n_flag/n_ben*100:.1f}%")
    print(f"真正常被误报为病变:   {norm_flag}/{len(res['normal']['sub'])} = "
          f"{norm_flag/len(res['normal']['sub'])*100:.1f}%")

    out = ROOT / args.out
    out.write_text(json.dumps({
        "ckpt": args.ckpt,
        "benign": {"n": len(ben), "flagged": n_flag, "rate": n_flag / len(ben),
                   "by_dx": {k: {"n": n, "rate": r} for k, n, r in stats}},
        "normal": {"n": len(res["normal"]["sub"]), "flagged": norm_flag,
                   "rate": norm_flag / len(res["normal"]["sub"])},
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存 {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
