"""对比两个模型对"边缘区域"（嘴唇/皮肤/背景）的依赖程度。

用遮挡重要性图计算：落在图像外圈 ring 宽度的权重占比。
均匀分布时该占比 = 1-(1-2*ring)^2。若某模型明显低于此值，说明它更依赖中心（腔内）。

用法：
    python src/compare_border.py --a runs/01/dinov3-b-final/.../best.pt --b runs/01/dinov3-b-bgaug/.../best.pt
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

from predict import DualHead                                   # noqa: E402
from occlusion_audit import occlusion_map, classify            # noqa: E402

IDX = ROOT / "datasets" / "opmd" / "index.json"
IMG_ROOT = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}


def load(ckpt_path, device):
    ck = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    m = DualHead(bb, bb.num_features)
    m.load_state_dict(ck["state_dict"])
    return m.to(device).eval(), ck


def border_frac(grid_map, ring=0.25):
    """重要性图外圈 ring 区域的权重占比。"""
    g = grid_map.shape[0]
    r = max(1, int(round(g * ring)))
    mask = np.ones_like(grid_map)
    mask[r:g - r, r:g - r] = 0.0
    return float((grid_map * mask).sum() / max(grid_map.sum(), 1e-9))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True, help="基线模型 best.pt")
    ap.add_argument("--b", required=True, help="bg-aug 模型 best.pt")
    ap.add_argument("--n", type=int, default=16)
    ap.add_argument("--grid", type=int, default=8)
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    ma, cka = load(args.a, device)
    mb, ckb = load(args.b, device)

    idx = json.loads(IDX.read_text(encoding="utf-8"))
    items, val = idx["items"], idx["splits"]["val"]
    tf = T.Compose([T.Resize((cka.get("size", 384),) * 2), T.ToTensor(),
                    T.Normalize(cka["mean"], cka["std"])])

    rng = np.random.default_rng(0)
    picks = sorted(int(x) for x in rng.choice(val, min(args.n, len(val)), replace=False))

    uniform = 1 - (1 - 2 * 0.25) ** 2
    rows = []
    print(f"外圈 25% 的均匀基准占比 = {uniform:.2f}\n")
    print(f"{'真实':<7}{'基线':>10}{'bg-aug':>10}{'变化':>10}")
    for i in picks:
        it = items[i]
        x = tf(Image.open(IMG_ROOT / it["path"]).convert("RGB")).unsqueeze(0).to(device)
        pa = int(classify(ma, x, device).argmax(1))
        pb = int(classify(mb, x, device).argmax(1))
        oa, _ = occlusion_map(ma, x, pa, args.grid, device)
        ob, _ = occlusion_map(mb, x, pb, args.grid, device)
        fa, fb = border_frac(oa), border_frac(ob)
        rows.append({"file": it["path"], "true": NAMES[it["label"]],
                     "border_a": round(fa, 3), "border_b": round(fb, 3)})
        print(f"{NAMES[it['label']]:<7}{fa:>10.3f}{fb:>10.3f}{fb-fa:>+10.3f}")

    a = np.array([r["border_a"] for r in rows])
    b = np.array([r["border_b"] for r in rows])
    print("\n" + "=" * 48)
    print(f"外圈依赖占比：基线 {a.mean():.3f}  vs  bg-aug {b.mean():.3f}  "
          f"（变化 {b.mean()-a.mean():+.3f}）")
    print(f"降低的样本数：{(b < a).sum()} / {len(rows)}")
    print("=" * 48)

    out = ROOT / "results" / "border_compare.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "n": len(rows), "uniform_baseline": round(uniform, 4),
        "border_a_mean": round(float(a.mean()), 4),
        "border_b_mean": round(float(b.mean()), 4),
        "n_decreased": int((b < a).sum()), "rows": rows,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存：{out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
