"""学习型图像质量判别：复用 DINOv3 特征 + 逻辑回归。

为什么不用启发式：清晰度高度依赖内容（特写 vs 全景），
原图与模糊图的分布大幅重叠，没有干净阈值。

做法：
    正样本 = 原图
    负样本 = 合成退化（模糊 / 过暗 / 过曝）
    特征  = DINOv3 骨干输出（与分类模型共用一次前向）
    分类器 = 逻辑回归（可解释、训练 1 秒）

训练在训练集图片上，测试在**未参与训练的测试集图片**上。

用法：
    python src/train_quality_model.py --ckpt models/current/best.pt
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, roc_auc_score

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import Predictor      # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"


def degrade(img: Image.Image, kind: str) -> Image.Image:
    if kind == "blur6":
        return img.filter(ImageFilter.GaussianBlur(6))
    if kind == "blur10":
        return img.filter(ImageFilter.GaussianBlur(10))
    if kind == "dark":
        return Image.fromarray((np.asarray(img) * 0.25).clip(0, 255).astype(np.uint8))
    if kind == "bright":
        return Image.fromarray((np.asarray(img) * 1.9).clip(0, 255).astype(np.uint8))
    return img


KINDS = ["blur6", "blur10", "dark", "bright"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="models/current/best.pt")
    ap.add_argument("--n-train", type=int, default=300)
    ap.add_argument("--n-test", type=int, default=80)
    ap.add_argument("--out", default="models/current/quality_model.json")
    args = ap.parse_args()

    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, splits = idx["items"], idx["splits"]
    tr = [IMG / items[i]["path"] for i in splits["train"]]
    te = [IMG / items[i]["path"] for i in splits["test"]]

    rng = np.random.default_rng(0)
    tr = [tr[i] for i in rng.choice(len(tr), min(args.n_train, len(tr)), replace=False)]
    te = [te[i] for i in rng.choice(len(te), min(args.n_test, len(te)), replace=False)]

    p = Predictor(args.ckpt)
    print(f"特征维度 {p.model.backbone.num_features}")

    def feats(paths, kinds):
        out = []
        for k in kinds:
            for f in paths:
                im = Image.open(f).convert("RGB")
                out.append(p.embed(degrade(im, k)))
        return np.vstack(out)

    print(f"[1/3] 训练集特征：{len(tr)} 张 × (原图 + {len(KINDS)} 种退化)")
    Xtr = feats(tr, ["none"] + KINDS)
    ytr = np.concatenate([np.ones(len(tr)), np.zeros(len(tr) * len(KINDS))])

    print(f"[2/3] 测试集特征：{len(te)} 张 × (原图 + {len(KINDS)} 种退化)")
    Xte = feats(te, ["none"] + KINDS)
    yte = np.concatenate([np.ones(len(te)), np.zeros(len(te) * len(KINDS))])

    print("[3/3] 训练逻辑回归")
    clf = LogisticRegression(max_iter=2000, C=1.0).fit(Xtr, ytr)
    prob = clf.predict_proba(Xte)[:, 1]
    print(f"\n整体：准确率 {accuracy_score(yte, prob>0.5):.3f}  AUC {roc_auc_score(yte, prob):.3f}")

    n = len(te)
    print(f"\n{'退化类型':<10}{'检出率(判为不可用)':>20}")
    for i, k in enumerate(["none"] + KINDS):
        seg = prob[i*n:(i+1)*n]
        if k == "none":
            print(f"{k:<10}{'误杀率 ' + format((seg<0.5).mean()*100,'.1f') + '%':>20}")
        else:
            print(f"{k:<10}{(seg<0.5).mean()*100:>19.1f}%")

    # 选阈值：控制误杀率 <= 5%
    scores_good = prob[:n]
    thr = float(np.percentile(scores_good, 5))
    print(f"\n阈值取原图得分 5% 分位 = {thr:.3f}（误杀约 5%）")
    for i, k in enumerate(["none"] + KINDS):
        seg = prob[i*n:(i+1)*n]
        print(f"   {k:<8} 通过率 {(seg>=thr).mean()*100:5.1f}%")

    out = ROOT / args.out
    out.write_text(json.dumps({
        "type": "logistic_on_dinov3",
        "coef": clf.coef_[0].tolist(),
        "intercept": float(clf.intercept_[0]),
        "threshold": thr,
        "note": "score = sigmoid(coef·f + b)；f 为 backbone 输出（768 维）",
    }, ensure_ascii=False), encoding="utf-8")
    print(f"\n已保存 {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
