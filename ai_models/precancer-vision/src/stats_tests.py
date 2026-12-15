"""评估可信度工具：配对检验、置信区间、统计功效。

解决三个具体问题：
1. "A 比 B 好 2 个点" —— 这个差异是真的还是噪声？→ 配对检验
2. "手机域 AUROC 0.98" —— 精度有多高？→ 该域的置信区间
3. "204 张够不够" —— 能分辨多大的差异？→ 最小可检测差异（MDD）

用法：
    python src/stats_tests.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import torch
import timm
from PIL import Image, ImageOps
from scipy.stats import binomtest
from sklearn.metrics import f1_score, roc_auc_score
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import DualHead      # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
HIGH_RISK = {2, 4, 5}
N_BOOT = 5000
RNG = np.random.default_rng(0)


# ---------------- 基础工具 ----------------
def ci(v, lo=2.5, hi=97.5):
    return float(np.percentile(v, lo)), float(np.percentile(v, hi))


def boot_f1(y, pred, n=N_BOOT, rng=RNG):
    idx = rng.integers(0, len(y), (n, len(y)))
    return np.array([f1_score(y[b], pred[b], average="macro") for b in idx])


def boot_metric(y, score, n=N_BOOT, rng=RNG):
    idx = rng.integers(0, len(y), (n, len(y)))
    out = []
    for b in idx:
        if len(np.unique(y[b])) > 1:
            out.append(roc_auc_score(y[b], score[b]))
    return np.array(out)


def mcnemar(y, pred_a, pred_b):
    """配对 McNemar 检验：两个模型在同一批样本上的对错是否一致。"""
    ca = (pred_a == y)
    cb = (pred_b == y)
    n01 = int(np.sum(~ca & cb))     # A 错 B 对
    n10 = int(np.sum(ca & ~cb))     # A 对 B 错
    if n01 + n10 == 0:
        return 1.0, n01, n10
    p = binomtest(min(n01, n10), n01 + n10, 0.5, alternative="two-sided").pvalue
    return float(p), n01, n10


def paired_boot_delta(y, pa, pb, n=N_BOOT, rng=RNG):
    """配对 bootstrap：F1(A) - F1(B) 的置信区间。"""
    idx = rng.integers(0, len(y), (n, len(y)))
    d = np.array([f1_score(y[b], pa[b], average="macro") - f1_score(y[b], pb[b], average="macro")
                  for b in idx])
    return d


# ---------------- 推理 ----------------
def load_model(ckpt, device):
    ck = torch.load(ckpt, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    m = DualHead(bb, bb.num_features)
    m.load_state_dict(ck["state_dict"])
    return m.to(device).eval(), ck


@torch.no_grad()
def probs_5way(model, ck, paths, device, tta=False):
    size = ck.get("size", 384)
    mean, std = ck["mean"], ck["std"]

    def tf(s):
        return T.Compose([T.Resize(int(s * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                          T.CenterCrop(s), T.ToTensor(), T.Normalize(mean, std)])

    combos = [(384, False), (448, False), (512, False), (384, True)] if tta else [(size, False)]
    out = []
    for st in range(0, len(paths), 24):
        chunk = paths[st:st + 24]
        acc = 0.0
        for s, fl in combos:
            ims = [Image.open(p).convert("RGB") for p in chunk]
            if fl:
                ims = [ImageOps.mirror(im) for im in ims]
            xs = torch.stack([tf(s)(im) for im in ims]).to(device)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, _ = model(xs)
            acc = acc + torch.softmax(l5.float(), 1).cpu().numpy()
        out.append(acc / len(combos))
    return np.vstack(out)


def main() -> int:
    device = "cuda" if torch.cuda.is_available() else "cpu"
    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]
    te_paths = [IMG / items[i]["path"] for i in splits["test"]]
    y_te = np.array([items[i]["label"] for i in splits["test"]])

    cache = ROOT / "cache" / "stats_probs.npz"
    if cache.exists():
        z = np.load(cache, allow_pickle=True)
        P = {k: z[k] for k in z.files}
        print(f"已加载缓存：{list(P.keys())}")
    else:
        P = {}
        m, ck = load_model("models/current/best.pt", device)
        print("推理 v1.3 + TTA ...")
        P["tta"] = probs_5way(m, ck, te_paths, device, tta=True)
        print("推理 v1.3 单次 ...")
        P["plain"] = probs_5way(m, ck, te_paths, device, tta=False)
        dual = ROOT / "runs" / "dualtask"
        cand = sorted(dual.glob("seed1_*/best.pt"))
        if cand:
            print(f"推理双阶段 {cand[0].parent.name} ...")
            ck2 = torch.load(cand[0], map_location="cpu", weights_only=False)
            bb = timm.create_model(ck2["arch"], pretrained=False, num_classes=0,
                                   dynamic_img_size=True)
            from step6_dualtask import TwoStageNet
            m2 = TwoStageNet(bb)
            m2.load_state_dict(ck2["state_dict"])
            m2.to(device).eval()
            out = []
            tf2 = T.Compose([T.Resize(int(384 * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                             T.CenterCrop(384), T.ToTensor(),
                             T.Normalize(ck2["mean"], ck2["std"])])
            with torch.no_grad():
                for st in range(0, len(te_paths), 24):
                    xs = torch.stack([tf2(Image.open(p).convert("RGB"))
                                      for p in te_paths[st:st + 24]]).to(device)
                    with torch.autocast("cuda", dtype=torch.bfloat16):
                        lb, ls, _ = m2(xs)
                    pb = torch.softmax(lb.float(), 1)[:, 1].cpu().numpy()
                    ps = torch.softmax(ls.float(), 1).cpu().numpy()
                    p5 = np.zeros((len(pb), 5))
                    p5[:, 0] = 1 - pb
                    p5[:, [1, 2, 3, 4]] = ps * pb[:, None]
                    out.append(p5)
            P["dualtask"] = np.vstack(out)
        cache.parent.mkdir(parents=True, exist_ok=True)
        np.savez(cache, **P)

    # ---------------- 1) 配对比较 ----------------
    print("\n" + "=" * 70)
    print("① 配对统计检验（同一 204 张测试集）")
    base = P["tta"]
    pred_base = base.argmax(1) + 1
    f1_base = f1_score(y_te, pred_base, average="macro")
    print(f"   基准（v1.3 + TTA）macro-F1 = {f1_base:.4f}\n")
    print(f"   {'对比模型':<22}{'F1':>9}{'ΔF1':>9}{'ΔF1 95% CI':>24}{'McNemar p':>12}{'结论':>8}")

    for name in ("plain", "dualtask"):
        if name not in P:
            continue
        p = P[name]
        pred = p.argmax(1) + 1
        f1 = f1_score(y_te, pred, average="macro")
        d = paired_boot_delta(y_te, pred, pred_base)
        lo, hi = ci(d)
        pv, n01, n10 = mcnemar(y_te, pred, pred_base)
        verdict = "显著" if (lo > 0 or hi < 0) else "不显著"
        label = {"plain": "v1.3 单次推理", "dualtask": "双阶段 seed1"}[name]
        print(f"   {label:<22}{f1:>9.4f}{f1-f1_base:>+9.4f}"
              f"{f'[{lo:+.4f}, {hi:+.4f}]':>24}{pv:>12.3f}{verdict:>8}")

    # ---------------- 2) 各域置信区间 ----------------
    print("\n" + "=" * 70)
    print("② 各域指标的 95% 置信区间")

    b = boot_f1(y_te, pred_base)
    print(f"   自有测试集（204 张）  F1 = {f1_base:.4f}  [{ci(b)[0]:.4f}, {ci(b)[1]:.4f}]")

    mf = json.loads((ROOT / "datasets/smart_split/test_manifest.json").read_text(encoding="utf-8"))
    ph_paths = [Path(mf["smart_root"]) / it["path"] for it in mf["items"]]
    y_ph = np.array([it["label"] for it in mf["items"]])
    if "phone" not in P:
        m, ck = load_model("models/current/best.pt", device)
        print("   推理手机域 ...")
        P["phone"] = probs_5way(m, ck, ph_paths, device, tta=True)
        np.savez(cache, **P)
    ab = (y_ph != 1).astype(int)
    score = 1.0 - P["phone"][:, 0]
    a = boot_metric(ab, score)
    print(f"   手机域（503 张/71 位） 异常 AUROC = {roc_auc_score(ab, score):.4f}"
          f"  [{ci(a)[0]:.4f}, {ci(a)[1]:.4f}]   （异常仅 {ab.sum()} 张）")

    # ---------------- 3) 统计功效 ----------------
    print("\n" + "=" * 70)
    print("③ 统计功效：204 张能分辨多大的 F1 差异？")
    print("   做法：把基准模型的一部分错误样本人为改成正确，看 ΔF1 多大时")
    print("        配对 bootstrap 的 95% CI 才会排除 0。")
    wrong = np.where(pred_base != y_te)[0]
    wrong = wrong[np.argsort(-base[wrong, y_te[wrong] - 1])]     # 优先改最接近对的
    rows = []
    for k in (2, 4, 6, 8, 10, 15, 20):
        if k > len(wrong):
            break
        pred2 = pred_base.copy()
        pred2[wrong[:k]] = y_te[wrong[:k]]
        f1_2 = f1_score(y_te, pred2, average="macro")
        d = paired_boot_delta(y_te, pred2, pred_base, n=2000)
        lo, hi = ci(d)
        rows.append((k, f1_2 - f1_base, lo, hi))
        flag = "✅ 显著" if lo > 0 else "❌ 仍不显著"
        print(f"   改对 {k:>2} 张 → ΔF1 = {f1_2-f1_base:+.4f}   CI [{lo:+.4f}, {hi:+.4f}]   {flag}")

    if rows:
        sig = [r for r in rows if r[2] > 0]
        need = sig[0][0] if sig else None
        print(f"\n   → 在 204 张测试集上，要让差异显著，至少需要 **{need} 张样本改对**"
              f"（约 {need/len(y_te)*100:.1f}% 的样本）")
        print(f"     对应 ΔF1 ≈ {sig[0][1]:+.3f}" if sig else "")

    out = ROOT / "results" / "stats_tests.json"
    out.write_text(json.dumps({
        "baseline_f1": float(f1_base),
        "comparisons": {k: {"f1": float(f1_score(y_te, P[k].argmax(1) + 1, average="macro"))}
                        for k in P if len(P[k]) == len(y_te)},
        "power": [{"flips": r[0], "delta_f1": r[1], "ci": [r[2], r[3]]} for r in rows],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存 {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
