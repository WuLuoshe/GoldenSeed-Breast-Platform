"""替代方案验证：良性病变是否表现为“更高的不确定性”？

若良性图在 v1.5 上普遍置信度低 / 熵高，就可以用“不确定 → 建议人工复核”
来替代（不可靠的）“良性分类”，这比假装能鉴别良性要诚实。

对比三组（同一模型 v1.5）：
    A 自有测试集（5 类，同域）
    B 斯里兰卡 fold0 五类（异域）
    C 斯里兰卡良性（异域，非病变）
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import timm
import torch
from PIL import Image
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import DualHead                      # noqa: E402
from build_srilanka_index import map5             # noqa: E402

SL = ROOT / "datasets" / "srilanka"


def load_model():
    ck = torch.load(ROOT / "models/current/best.pt", map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    m = DualHead(bb, bb.num_features)
    m.load_state_dict(ck["state_dict"])
    tf = T.Compose([T.Resize(int(384 * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                    T.CenterCrop(384), T.ToTensor(), T.Normalize(ck["mean"], ck["std"])])
    return m.eval().cuda(), tf


@torch.no_grad()
def stats(m, tf, paths):
    mx, ent = [], []
    for st in range(0, len(paths), 32):
        xs = []
        for p in paths[st:st + 32]:
            try:
                xs.append(tf(Image.open(p).convert("RGB")))
            except Exception:
                xs.append(torch.zeros(3, 384, 384))
        if not xs:
            continue
        x = torch.stack(xs).cuda()
        with torch.autocast("cuda", dtype=torch.bfloat16):
            l5, _ = m(x)
        pr = torch.softmax(l5.float(), 1).cpu().numpy()
        mx.append(pr.max(1))
        ent.append(-(pr * np.log(pr + 1e-9)).sum(1))
    return np.concatenate(mx), np.concatenate(ent)


def main() -> int:
    m, tf = load_model()

    # A 自有测试集
    o = json.loads((ROOT / "datasets/opmd/index.json").read_text(encoding="utf-8"))
    a_paths = [ROOT / "datasets/opmd/raw/mouth_data" / o["items"][i]["path"] for i in o["splits"]["test"]]

    # B 斯里兰卡 fold0 五类
    sl = json.loads((SL / "index.json").read_text(encoding="utf-8"))
    b_paths = [SL / it["path"] for it in sl["items"] if it["fold"] == 0 and it["image"] != "N-260-01"]

    # C 斯里兰卡良性
    iw = pd.read_csv(SL / "Imagewise_Data.csv")
    iw.columns = [c.strip() for c in iw.columns]
    c_paths = []
    for _, r in iw.iterrows():
        nm = str(r["Image Name"])
        if nm == "N-260-01":
            continue
        cls, _ = map5(r["Clinical Diagnosis"])
        p = SL / "Images" / f"{nm}.jpg"
        if cls is None and p.exists():
            c_paths.append(p)

    print(f"A 自有测试 {len(a_paths)} / B 斯里兰卡五类 {len(b_paths)} / C 斯里兰卡良性 {len(c_paths)}")
    res = {}
    for tag, paths in (("A_自有测试", a_paths), ("B_斯里兰卡五类", b_paths), ("C_斯里兰卡良性", c_paths)):
        mx, ent = stats(m, tf, paths)
        res[tag] = {"n": len(mx), "maxprob": float(mx.mean()), "entropy": float(ent.mean()),
                    "low_conf_rate": float((mx < 0.6).mean())}
        print(f"{tag:<14} n={len(mx):>4}  平均最大概率 {mx.mean():.3f}  "
              f"平均熵 {ent.mean():.3f}  maxprob<0.6 占 {(mx < 0.6).mean()*100:5.1f}%")

    a, b, c = res["A_自有测试"], res["B_斯里兰卡五类"], res["C_斯里兰卡良性"]
    print()
    if c["maxprob"] < b["maxprob"] - 0.03:
        print(f"→ 良性图置信度低于同域病变（{c['maxprob']:.3f} vs {b['maxprob']:.3f}），有可用信号")
    else:
        print(f"→ 良性图与同域病变置信度接近（{c['maxprob']:.3f} vs {b['maxprob']:.3f}），"
              "无有效信号，不能靠不确定性区分良性")

    (ROOT / "results/benign_uncertainty.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n已保存 results/benign_uncertainty.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
