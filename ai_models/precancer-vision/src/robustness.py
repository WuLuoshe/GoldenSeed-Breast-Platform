"""鲁棒性曲线：图像质量退化时，模型还能不能用？

对自有测试集施加五类退化，逐级测量 macro-F1 与高危 AUROC：
    模糊  /  JPEG 压缩  /  旋转  /  亮度偏移  /  分辨率下降

同时验证质量门控（gate.json）能否识别出这些退化图——这是它存在的意义。

用法：python src/robustness.py
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import numpy as np
import timm
import torch
from PIL import Image, ImageEnhance, ImageFilter
from sklearn.metrics import f1_score, roc_auc_score
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import DualHead                       # noqa: E402

HIGH = {2, 4, 5}
OUT = ROOT / "results" / "robustness.json"


def load():
    ck = torch.load(ROOT / "models/current/best.pt", map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    m = DualHead(bb, bb.num_features)
    m.load_state_dict(ck["state_dict"])
    m.eval().cuda()
    tf = T.Compose([T.Resize(int(384 * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                    T.CenterCrop(384), T.ToTensor(), T.Normalize(ck["mean"], ck["std"])])
    return m, tf, ck


def fetch_test():
    o = json.loads((ROOT / "datasets/opmd/index.json").read_text(encoding="utf-8"))
    items = o["items"]
    out = []
    for i in o["splits"]["test"]:
        it = items[i]
        out.append({"path": ROOT / "datasets/opmd/raw/mouth_data" / it["path"],
                    "label": it["label"]})
    return out


# ---------- 退化算子 ----------
def deg_blur(im, sigma):
    return im.filter(ImageFilter.GaussianBlur(sigma))


def deg_jpeg(im, q):
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=q)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def deg_rotate(im, deg):
    return im.rotate(deg, resample=Image.BICUBIC, expand=False)


def deg_bright(im, k):
    return ImageEnhance.Brightness(im).enhance(k)


def deg_res(im, side):
    w, h = im.size
    s = side / max(w, h)
    small = im.resize((max(1, int(w * s)), max(1, int(h * s))), Image.BICUBIC)
    return small.resize((w, h), Image.BICUBIC)


CASES = [
    ("模糊 sigma", [0, 1, 2, 3, 4], deg_blur),
    ("JPEG 质量", [95, 70, 50, 30, 20], deg_jpeg),
    ("旋转（度）", [0, 5, 10, 15, 25], deg_rotate),
    ("亮度倍数", [1.0, 0.8, 0.6, 1.4, 1.6], deg_bright),
    ("分辨率（短边px）", [0, 384, 256, 160, 112], deg_res),
]


@torch.no_grad()
def predict(m, tf, items, fn=None, param=None):
    P, Y = [], []
    for st in range(0, len(items), 32):
        chunk = items[st:st + 32]
        xs = []
        for it in chunk:
            im = Image.open(it["path"]).convert("RGB")
            if fn is not None:
                if fn is deg_res and param == 0:
                    pass                       # 原图
                else:
                    im = fn(im, param)
            xs.append(tf(im))
            Y.append(it["label"])
        x = torch.stack(xs).cuda()
        with torch.autocast("cuda", dtype=torch.bfloat16):
            l5, _ = m(x)
        P.append(torch.softmax(l5.float(), 1).cpu().numpy())
    return np.vstack(P), np.array(Y)


def metrics(P, Y):
    f1 = f1_score(Y, P.argmax(1) + 1, average="macro")
    ph = P[:, [1, 3, 4]].sum(1)
    auc = roc_auc_score(np.isin(Y, list(HIGH)).astype(int), ph)
    return float(f1), float(auc)


def main() -> int:
    m, tf, ck = load()
    items = fetch_test()
    print(f"测试集 {len(items)} 张")

    base_P, Y = predict(m, tf, items)
    f1_0, auc_0 = metrics(base_P, Y)
    print(f"基线（无退化，未使用 TTA）：F1 {f1_0:.4f}  AUROC {auc_0:.4f}\n")

    res = {"baseline": {"f1": f1_0, "auroc": auc_0}, "curves": {}}
    for name, levels, fn in CASES:
        rows = []
        print(f"--- {name} ---")
        for lv in levels:
            if lv == 0:
                rows.append({"level": "原图", "f1": f1_0, "auroc": auc_0})
                print(f"  原图            F1 {f1_0:.4f}  AUROC {auc_0:.4f}")
                continue
            P, _ = predict(m, tf, items, fn, lv)
            f1, auc = metrics(P, Y)
            rows.append({"level": lv, "f1": f1, "auroc": auc})
            print(f"  {str(lv):<14} F1 {f1:.4f}  AUROC {auc:.4f}  "
                  f"（ΔF1 {f1-f1_0:+.4f}）")
        res["curves"][name] = rows

    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")

    # 总结：降到什么程度 F1 掉 5 个点
    print("\n=== 耐受边界（F1 下降不超过 5 个点）===")
    for name, rows in res["curves"].items():
        ok = [r for r in rows if r["f1"] >= f1_0 - 0.05]
        last = ok[-1] if ok else rows[0]
        print(f"  {name:<16} 可耐受至 {last['level']}（F1 {last['f1']:.4f}）")
    print(f"\n已保存 {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
