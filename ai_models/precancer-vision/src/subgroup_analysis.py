"""亚组分析：模型在不同人群亚组上表现是否一致？

只有斯里兰卡有患者人口学数据（714 位），因此在 fold0（113 位患者 / 426 张）上做。
分组：年龄、性别、咀嚼槟榔、吸烟、饮酒。

输出：每组的 五分类 F1 / 高危 AUROC / 一级（正常vs异常）准确率。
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
from sklearn.metrics import f1_score, roc_auc_score
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import DualHead                       # noqa: E402

SL = ROOT / "datasets" / "srilanka"
HIGH = {2, 4, 5}
NAMES = {1: "正常", 2: "白斑", 3: "苔藓", 4: "纤维化", 5: "癌"}
OUT = ROOT / "results" / "subgroup.json"


def main() -> int:
    ck = torch.load(ROOT / "models/current/best.pt", map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    m = DualHead(bb, bb.num_features)
    m.load_state_dict(ck["state_dict"])
    m.eval().cuda()
    tf = T.Compose([T.Resize(int(384 * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                    T.CenterCrop(384), T.ToTensor(), T.Normalize(ck["mean"], ck["std"])])

    idx = json.loads((SL / "index.json").read_text(encoding="utf-8"))
    items = [it for it in idx["items"] if it["fold"] == 0 and it["image"] != "N-260-01"]

    dem = pd.read_csv(SL / "Patientwise_Data.csv")
    dem.columns = [c.strip() for c in dem.columns]
    D = {}
    for _, r in dem.iterrows():
        D[str(r["Patient ID"])] = {
            "age": int(r["Age"]), "sex": str(r["Gender"]).strip().upper()[:1],
            "betel": str(r["Chewing_Betel_Quid"]).strip().lower() == "yes",
            "smoke": str(r["Smoking"]).strip().lower() == "yes",
            "alcohol": str(r["Alcohol"]).strip().lower() == "yes",
        }

    # 推理
    P, rows = [], []
    with torch.no_grad():
        for st in range(0, len(items), 32):
            chunk = items[st:st + 32]
            xs = [tf(Image.open(SL / it["path"]).convert("RGB")) for it in chunk]
            x = torch.stack(xs).cuda()
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, _ = m(x)
            P.append(torch.softmax(l5.float(), 1).cpu().numpy())
            rows.extend(chunk)
    P = np.vstack(P)
    y = np.array([r["class"] for r in rows])
    pat = [r["patient"] for r in rows]

    np.savez(ROOT / "results/sl_fold0_preds.npz", P=P,
             y=np.array([r["class"] for r in rows]),
             pat=np.array([r["patient"] for r in rows]))
    print(f"fold0：{len(rows)} 张 / {len(set(pat))} 位患者")
    missing = sum(1 for p in set(pat) if p not in D)
    print(f"缺人口学数据的患者：{missing}")

    def ev(mask, name):
        n_img = int(mask.sum())
        if n_img < 20:
            print(f"  {name:<18} n={n_img:>3}  （样本太少，跳过）")
            return None
        yy, PP = y[mask], P[mask]
        f1 = f1_score(yy, PP.argmax(1) + 1, average="macro")
        ph = PP[:, [1, 3, 4]].sum(1)
        auc = roc_auc_score(np.isin(yy, list(HIGH)).astype(int), ph)
        l1 = ((PP[:, [1, 2, 3, 4]].sum(1) > 0.5).astype(int) == (yy != 1).astype(int)).mean()
        n_pat = len({p for p, k in zip(pat, mask) if k})
        from collections import Counter as _C
        comp = _C(yy.tolist())
        cs = " ".join(f"{NAMES[k]}={v}" for k, v in sorted(comp.items()))
        print(f"  {name:<18} 图={n_img:>3} 患者={n_pat:>3}  F1 {f1:.3f}  AUROC {auc:.3f}  一级Acc {l1:.3f}")
        print(f"                    构成: {cs}")
        return {"n_img": n_img, "n_pat": n_pat, "f1": float(f1),
                "auroc": float(auc), "level1_acc": float(l1)}

    age = np.array([D.get(p, {}).get("age", -1) for p in pat])
    sex = np.array([D.get(p, {}).get("sex", "?") for p in pat])
    betel = np.array([D.get(p, {}).get("betel", False) for p in pat])
    smoke = np.array([D.get(p, {}).get("smoke", False) for p in pat])
    alc = np.array([D.get(p, {}).get("alcohol", False) for p in pat])

    res = {"overall": ev(np.ones(len(y), bool), "总体"), "groups": {}}

    print("\n【年龄】")
    for lo, hi, nm in [(0, 39, "<40 岁"), (40, 59, "40–59 岁"), (60, 200, "≥60 岁")]:
        k = (age >= lo) & (age <= hi)
        r = ev(k, nm)
        if r: res["groups"][f"age_{nm}"] = r

    print("\n【性别】")
    for v, nm in [("M", "男性"), ("F", "女性")]:
        k = sex == v
        r = ev(k, nm)
        if r: res["groups"][f"sex_{nm}"] = r

    print("\n【咀嚼槟榔】")
    for v, nm in [(True, "嚼槟榔"), (False, "不嚼")]:
        k = betel == v
        r = ev(k, nm)
        if r: res["groups"][f"betel_{nm}"] = r

    print("\n【吸烟】")
    for v, nm in [(True, "吸烟"), (False, "不吸烟")]:
        k = smoke == v
        r = ev(k, nm)
        if r: res["groups"][f"smoke_{nm}"] = r

    print("\n【饮酒】")
    for v, nm in [(True, "饮酒"), (False, "不饮酒")]:
        k = alc == v
        r = ev(k, nm)
        if r: res["groups"][f"alcohol_{nm}"] = r

    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存 {OUT.relative_to(ROOT)}")

    # 差异总结
    g = res["groups"]
    print("\n=== 最大差距 ===")
    pairs = [("betel_嚼槟榔", "betel_不嚼"), ("sex_男性", "sex_女性"),
             ("smoke_吸烟", "smoke_不吸烟")]
    for a, b in pairs:
        if a in g and b in g:
            print(f"  {a[6:]:<6} {g[a]['f1']:.3f}  vs  {b[6:]:<6} {g[b]['f1']:.3f}   "
                  f"差 {g[a]['f1']-g[b]['f1']:+.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
