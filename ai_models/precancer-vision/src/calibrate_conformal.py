"""温度校准 + 保形预测（conformal prediction）。

解决什么问题：
    模型在陌生输入上"很自信地判错"（实测 38.6% 的印度手机图被判成扁平苔藓）。
    温度校准修置信度数值；保形预测给出有统计保证的"可靠/不可靠"判定。

做法：
    1. 在验证集上拟合温度 T（最小化 NLL）
    2. 用验证集做保形校准，得到阈值 q
    3. 在三个域上检验覆盖率是否兑现（这才是关键——保证能不能迁移）

用法：
    python src/calibrate_conformal.py --ckpt models/current/best.pt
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
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import DualHead      # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}


def ece(prob: np.ndarray, y: np.ndarray, n_bins: int = 15) -> float:
    conf, pred = prob.max(1), prob.argmax(1)
    acc = (pred == y).astype(float)
    bins = np.linspace(0, 1, n_bins + 1)
    e = 0.0
    for lo, hi in zip(bins[:-1], bins[1:]):
        m = (conf > lo) & (conf <= hi)
        if m.sum() > 0:
            e += m.mean() * abs(acc[m].mean() - conf[m].mean())
    return float(e)


@torch.no_grad()
def logits_of(model, paths, tf, device, bs=32):
    out = []
    for st in range(0, len(paths), bs):
        xs = torch.stack([tf(Image.open(p).convert("RGB")) for p in paths[st:st + bs]]).to(device)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            l5, _ = model(xs)
        out.append(l5.float().cpu())
    return torch.cat(out).numpy()


def fit_temperature(logits: np.ndarray, y: np.ndarray) -> float:
    """最小化 NLL 拟合温度。"""
    lg = torch.from_numpy(logits).double()
    yy = torch.from_numpy(y).long()
    t = torch.ones(1, dtype=torch.double, requires_grad=True)
    opt = torch.optim.LBFGS([t], lr=0.05, max_iter=200)
    ce = torch.nn.CrossEntropyLoss()

    def closure():
        opt.zero_grad()
        loss = ce(lg / t.clamp(min=1e-3), yy)
        loss.backward()
        return loss

    opt.step(closure)
    return float(t.detach().clamp(0.05, 20.0))


def softmax_T(logits: np.ndarray, temp: float) -> np.ndarray:
    z = logits / temp
    z = z - z.max(1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(1, keepdims=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="models/current/best.pt")
    ap.add_argument("--alpha", type=float, default=0.10, help="目标错误率（0.10 = 90% 覆盖）")
    ap.add_argument("--out", default="models/current/calibration.json")
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    ck = torch.load(args.ckpt, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    model = DualHead(bb, bb.num_features)
    model.load_state_dict(ck["state_dict"])
    model.to(device).eval()
    size = ck.get("size", 384)
    tf = T.Compose([T.Resize(int(size * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                    T.CenterCrop(size), T.ToTensor(), T.Normalize(ck["mean"], ck["std"])])

    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]
    paths = {k: [IMG / items[i]["path"] for i in splits[k]] for k in ("val", "test")}
    ys = {k: np.array([items[i]["label"] for i in splits[k]]) - 1 for k in ("val", "test")}

    # 手机影像（患者级留出）
    mf = json.loads((ROOT / "datasets/smart_split/test_manifest.json").read_text(encoding="utf-8"))
    paths["phone"] = [Path(mf["smart_root"]) / it["path"] for it in mf["items"]]
    ys["phone"] = np.array([it["label"] for it in mf["items"]]) - 1

    lg = {k: logits_of(model, paths[k], tf, device) for k in paths}

    # ---------- 温度校准 ----------
    temp = fit_temperature(lg["val"], ys["val"])
    print(f"拟合温度 T = {temp:.3f}  （>1 表示原本过度自信）\n")

    print(f"{'数据集':<10}{'n':>6}{'ECE(原始)':>12}{'ECE(校准后)':>14}{'准确率':>10}")
    stats = {}
    for k in ("test", "phone"):
        p0 = softmax_T(lg[k], 1.0)
        p1 = softmax_T(lg[k], temp)
        acc = float((p1.argmax(1) == ys[k]).mean())
        stats[k] = {"n": len(ys[k]), "ece_raw": ece(p0, ys[k]),
                    "ece_cal": ece(p1, ys[k]), "acc": acc}
        print(f"{k:<10}{len(ys[k]):>6}{stats[k]['ece_raw']:>12.3f}{stats[k]['ece_cal']:>14.3f}{acc:>10.3f}")

    # ---------- 保形预测（split conformal，TCP） ----------
    p_val = softmax_T(lg["val"], temp)
    scores = 1.0 - p_val[np.arange(len(ys["val"])), ys["val"]]      # 非一致性分数
    n = len(scores)
    k_q = int(np.ceil((n + 1) * (1 - args.alpha)))
    q = float(np.sort(scores)[min(k_q, n) - 1])
    print(f"\n保形阈值 q = {q:.4f}   （目标覆盖 {1-args.alpha:.0%}）")

    print(f"\n{'数据集':<10}{'经验覆盖率':>12}{'平均集合大小':>14}{'单类结论占比':>14}{'弃权率':>10}")
    conf_res = {}
    for k in ("test", "phone"):
        p = softmax_T(lg[k], temp)
        sets = (p >= 1.0 - q)                     # 预测集
        # 至少包含 argmax，避免空集
        sets[np.arange(len(p)), p.argmax(1)] = True
        cover = float(sets[np.arange(len(ys[k])), ys[k]].mean())
        sz = sets.sum(1)
        conf_res[k] = {"coverage": cover, "mean_size": float(sz.mean()),
                       "single_ratio": float((sz == 1).mean())}
        print(f"{k:<10}{cover*100:>11.1f}%{sz.mean():>14.2f}{(sz==1).mean()*100:>13.1f}%"
              f"{(sz>1).mean()*100:>9.1f}%")

    # ---------- 选择性预测：风险-覆盖曲线 ----------
    print(f"\n{'数据集':<10}{'覆盖100%':>12}{'覆盖90%':>12}{'覆盖80%':>12}{'覆盖70%':>12}")
    rc = {}
    for k in ("test", "phone"):
        p = softmax_T(lg[k], temp)
        conf = p.max(1)
        correct = (p.argmax(1) == ys[k]).astype(float)
        order = np.argsort(-conf)
        row = {}
        for cov in (1.0, 0.9, 0.8, 0.7):
            m = int(round(len(conf) * cov))
            row[cov] = 1.0 - float(correct[order[:m]].mean())      # 错误率
        rc[k] = row
        print(f"{k:<10}" + "".join(f"{row[c]*100:>11.1f}%" for c in (1.0, 0.9, 0.8, 0.7)))
    print("（表中为『错误率』，越低越好）")

    out = ROOT / args.out
    out.write_text(json.dumps({
        "temperature": temp, "alpha": args.alpha, "conformal_q": q,
        "calibrated_on": "datasets/opmd val (205 张)",
        "ece": stats, "conformal": conf_res, "risk_at_coverage": rc,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存 {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
