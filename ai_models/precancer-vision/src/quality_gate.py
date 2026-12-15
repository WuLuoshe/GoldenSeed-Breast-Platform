"""图像质量门控 + 分布外拒识（都不需要训练）。

两个独立组件：
1. assess_quality：判断这张图能不能用（模糊/过暗/过曝/遮挡）
2. OODDetector：判断这张图是不是模型"认识"的分布，不认识就拒识

设计原则：用我们自己的训练集做标定（它们是"可用"的定义），
阈值取分位数，不用拍脑袋定。

用法：
    # 标定 + 评估
    python src/quality_gate.py --ckpt models/current/best.pt
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch
import timm
from PIL import Image, ImageFilter
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import DualHead          # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"


def sharpness(img: Image.Image) -> float:
    """拉普拉斯方差：越小越糊。用 numpy 手写，避免依赖 cv2。"""
    g = np.asarray(img.convert("L").resize((256, 256)), dtype=np.float32)
    k = np.array([[0, 1, 0], [1, -4, 1], [0, 1, 0]], dtype=np.float32)
    # 3x3 卷积
    out = np.zeros((254, 254), dtype=np.float32)
    for dy in range(3):
        for dx in range(3):
            if k[dy, dx] != 0:
                out += k[dy, dx] * g[dy:dy + 254, dx:dx + 254]
    return float(out.var())


def brightness(img: Image.Image) -> float:
    return float(np.asarray(img.convert("L"), dtype=np.float32).mean() / 255.0)


def contrast(img: Image.Image) -> float:
    return float(np.asarray(img.convert("L"), dtype=np.float32).std() / 255.0)


class QualityGate:
    """用训练集分布标定阈值。"""

    def __init__(self, sharp_p1: float, bright_lo: float, bright_hi: float, contrast_lo: float):
        self.sharp_p1, self.bright_lo, self.bright_hi, self.contrast_lo = (
            sharp_p1, bright_lo, bright_hi, contrast_lo)

    @classmethod
    def calibrate(cls, paths, n=400, seed=0):
        rng = np.random.default_rng(seed)
        sel = rng.choice(len(paths), min(n, len(paths)), replace=False)
        sh, br, ct = [], [], []
        for i in sel:
            im = Image.open(paths[i]).convert("RGB")
            sh.append(sharpness(im)); br.append(brightness(im)); ct.append(contrast(im))
        return cls(
            sharp_p1=float(np.percentile(sh, 5)),
            bright_lo=float(np.percentile(br, 2)),
            bright_hi=float(np.percentile(br, 98)),
            contrast_lo=float(np.percentile(ct, 2)),
        )

    def __call__(self, img: Image.Image) -> dict:
        s, b, c = sharpness(img), brightness(img), contrast(img)
        reasons = []
        if s < self.sharp_p1:
            reasons.append(f"图像偏模糊（清晰度 {s:.0f} < {self.sharp_p1:.0f}）")
        if b < self.bright_lo:
            reasons.append(f"图像过暗（亮度 {b:.2f} < {self.bright_lo:.2f}）")
        if b > self.bright_hi:
            reasons.append(f"图像过曝（亮度 {b:.2f} > {self.bright_hi:.2f}）")
        if c < self.contrast_lo:
            reasons.append(f"对比度过低（{c:.2f} < {self.contrast_lo:.2f}）")
        return {"ok": len(reasons) == 0, "reasons": reasons,
                "sharpness": round(s, 1), "brightness": round(b, 3), "contrast": round(c, 3)}


class OODDetector:
    """基于类中心余弦距离的拒识器。

    score = 与最近类中心的余弦相似度。训练集上取 1% 分位作为阈值。
    """

    def __init__(self, centroids: np.ndarray, thr: float):
        self.centroids = centroids / np.linalg.norm(centroids, axis=1, keepdims=True)
        self.thr = thr

    def score(self, feats: np.ndarray) -> np.ndarray:
        f = feats / np.maximum(np.linalg.norm(feats, axis=1, keepdims=True), 1e-8)
        return (f @ self.centroids.T).max(axis=1)

    def __call__(self, feats: np.ndarray) -> np.ndarray:
        return self.score(feats) < self.thr   # True = 拒识


@torch.no_grad()
def extract_features(model, paths, tf, device, bs=32):
    feats = []
    for st in range(0, len(paths), bs):
        xs = torch.stack([tf(Image.open(p).convert("RGB")) for p in paths[st:st + bs]]).to(device)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            f = model.backbone(xs)
        feats.append(f.float().cpu().numpy())
    return np.vstack(feats)


def degrade(img: Image.Image, kind: str) -> Image.Image:
    if kind == "blur4":
        return img.filter(ImageFilter.GaussianBlur(4))
    if kind == "blur8":
        return img.filter(ImageFilter.GaussianBlur(8))
    if kind == "dark":
        return Image.fromarray((np.asarray(img) * 0.25).clip(0, 255).astype(np.uint8))
    if kind == "bright":
        return Image.fromarray((np.asarray(img) * 2.2).clip(0, 255).astype(np.uint8))
    return img


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="models/current/best.pt")
    ap.add_argument("--out", default="results/quality_gate.json")
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]
    paths_all = [IMG / it["path"] for it in items]
    tr = [paths_all[i] for i in splits["train"]]
    te = [paths_all[i] for i in splits["test"]]

    print("[1/4] 标定质量阈值（用训练集，它们定义为可用）")
    qg = QualityGate.calibrate(tr, n=400)
    print(f"      清晰度下限 {qg.sharp_p1:.0f}  亮度区间 [{qg.bright_lo:.2f}, {qg.bright_hi:.2f}]  对比度下限 {qg.contrast_lo:.3f}")

    print("[2/4] 质量门控：正常图 vs 退化图")
    rng = np.random.default_rng(0)
    sample = [te[i] for i in rng.choice(len(te), 40, replace=False)]
    rows = []
    for kind in ["none", "blur4", "blur8", "dark", "bright"]:
        ok = 0
        for p in sample:
            im = Image.open(p).convert("RGB")
            r = qg(degrade(im, kind))
            ok += r["ok"]
        rows.append({"kind": kind, "pass_rate": ok / len(sample)})
        print(f"      {kind:<8} 通过率 {ok/len(sample)*100:5.1f}%")

    print("[3/4] 训练 OOD 检测器（类中心 + 1% 分位阈值）")
    ck = torch.load(args.ckpt, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    model = DualHead(bb, bb.num_features)
    model.load_state_dict(ck["state_dict"])
    model.to(device).eval()
    size = ck.get("size", 384)
    tf = T.Compose([T.Resize(int(size * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                    T.CenterCrop(size), T.ToTensor(), T.Normalize(ck["mean"], ck["std"])])

    f_tr = extract_features(model, tr, tf, device)
    y_tr = np.array([items[i]["label"] for i in splits["train"]])
    cents = np.vstack([f_tr[y_tr == c].mean(0) for c in [1, 2, 3, 4, 5]])
    det = OODDetector(cents, thr=0.0)
    s_tr = det.score(f_tr)
    det.thr = float(np.percentile(s_tr, 1))
    print(f"      阈值（训练集相似度 1% 分位）= {det.thr:.3f}")

    print("[4/4] 各数据集的拒识率")
    sets = {"自有测试集": te}
    smart_test = ROOT / "datasets" / "smart_split" / "test_manifest.json"
    if smart_test.exists():
        mf = json.loads(smart_test.read_text(encoding="utf-8"))
        sets["手机影像(留出患者)"] = [Path(mf["smart_root"]) / it["path"] for it in mf["items"]]
    bmi = ROOT / "external" / "BMIOCD"
    if bmi.exists():
        ps = [p for p in bmi.rglob("*") if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}]
        sets["外部 BMIOCD"] = ps[:400]
    res = {}
    for name, ps in sets.items():
        f = extract_features(model, ps, tf, device)
        rej = det(f)
        res[name] = {"n": len(ps), "reject_rate": float(rej.mean())}
        print(f"      {name:<20} n={len(ps):>4}  拒识率 {rej.mean()*100:5.1f}%")

    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "quality_thresholds": {"sharpness_p5": qg.sharp_p1, "bright_lo": qg.bright_lo,
                               "bright_hi": qg.bright_hi, "contrast_lo": qg.contrast_lo},
        "quality_pass": rows,
        "ood_threshold": det.thr,
        "ood": res,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    # 持久化给推理服务使用
    cfg_path = ROOT / "models" / "current" / "gate.json"
    cfg_path.write_text(json.dumps({
        "quality": {"sharpness_p5": qg.sharp_p1, "bright_lo": qg.bright_lo,
                    "bright_hi": qg.bright_hi, "contrast_lo": qg.contrast_lo},
        "ood": {"centroids": det.centroids.tolist(), "thr": det.thr,
                "classes": ["Normal", "OLK", "OLP", "OSF", "OCA"]},
    }, ensure_ascii=False), encoding="utf-8")
    print(f"已保存：{out.relative_to(ROOT)}")
    print(f"服务配置：{cfg_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
