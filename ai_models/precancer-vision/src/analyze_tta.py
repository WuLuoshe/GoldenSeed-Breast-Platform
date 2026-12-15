"""拆解 TTA：逐尺度、逐组合，看究竟是哪一步在跨人群上帮倒忙。

背景：
    默认推理开着 4 路 TTA（384 / 448 / 512 / 384-flip）。
    实测内部测试 F1 +1.0，但斯里兰卡跨人群 −2.5。本脚本定位原因。

注意：三个尺度的裁剪比例相同（都是 size/(size*1.33)=75%），
      所以差异来自**有效分辨率**，而非取景范围。

用法：python src/analyze_tta.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import timm
import torch
from PIL import Image, ImageOps
from sklearn.metrics import f1_score, roc_auc_score
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import DualHead                     # noqa: E402

HIGH = {2, 4, 5}
OUT = ROOT / "results" / "tta_decompose.json"

CONFIGS = {
    "384（训练尺度）": [(384, False)],
    "448": [(448, False)],
    "512": [(512, False)],
    "384 + 翻转": [(384, False), (384, True)],
    "384+448": [(384, False), (448, False)],
    "384+448+512": [(384, False), (448, False), (512, False)],
    "全 TTA（默认，4 路）": [(384, False), (448, False), (512, False), (384, True)],
}


class Runner:
    def __init__(self):
        ck = torch.load(ROOT / "models/current/best.pt", map_location="cpu", weights_only=False)
        bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
        self.m = DualHead(bb, bb.num_features)
        self.m.load_state_dict(ck["state_dict"])
        self.m.eval().cuda()
        self.mean, self.std = ck["mean"], ck["std"]
        self._tf = {}

    def tf(self, size):
        if size not in self._tf:
            self._tf[size] = T.Compose([
                T.Resize(int(size * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                T.CenterCrop(size), T.ToTensor(), T.Normalize(self.mean, self.std)])
        return self._tf[size]

    @torch.no_grad()
    def probs(self, img: Image.Image, combos):
        acc = None
        for size, flip in combos:
            im = ImageOps.mirror(img) if flip else img
            x = self.tf(size)(im.convert("RGB")).unsqueeze(0).cuda()
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, _ = self.m(x)
            p = torch.softmax(l5.float(), 1).cpu().numpy()[0]
            acc = p if acc is None else acc + p
        return acc / len(combos)


def load_sets():
    o = json.loads((ROOT / "datasets/opmd/index.json").read_text(encoding="utf-8"))
    ours = [(ROOT / "datasets/opmd/raw/mouth_data" / o["items"][i]["path"],
             o["items"][i]["label"]) for i in o["splits"]["test"]]
    idx = json.loads((ROOT / "datasets/srilanka/index.json").read_text(encoding="utf-8"))
    sl = [(ROOT / "datasets/srilanka" / it["path"], it["class"])
          for it in idx["items"] if it["fold"] == 0 and it["image"] != "N-260-01"]
    return {"内部测试(204)": ours, "斯里兰卡fold0(426)": sl}


def score(P, y):
    pred = P.argmax(1) + 1
    f1 = float(f1_score(y, pred, average="macro"))
    auc = float(roc_auc_score(np.isin(y, list(HIGH)).astype(int), P[:, [1, 3, 4]].sum(1)))
    oca = float((pred[y == 5] == 5).mean()) if (y == 5).sum() else float("nan")
    return f1, auc, oca


def main() -> int:
    r = Runner()
    sets = load_sets()
    res = {}

    for name, pairs in sets.items():
        print(f"\n===== {name} =====")
        ys = np.array([y for _, y in pairs])
        cache = {}
        for cname, combos in CONFIGS.items():
            Ps = [r.probs(Image.open(p).convert("RGB"), combos) for p, _ in pairs]
            P = np.array(Ps)
            cache[cname] = P
            f1, auc, oca = score(P, ys)
            print(f"  {cname:<22} F1 {f1:.4f}   AUROC {auc:.4f}   OCA {oca:.3f}")
        base = score(cache["384（训练尺度）"], ys)
        print(f"  {'（相对 384 的变化）':<22}")
        for cname in CONFIGS:
            f1, auc, oca = score(cache[cname], ys)
            print(f"    {cname:<22} ΔF1 {f1-base[0]:+.4f}  ΔAUROC {auc-base[1]:+.4f}")
        res[name] = {c: {"f1": score(P, ys)[0], "auroc": score(P, ys)[1],
                         "oca": score(P, ys)[2]}
                     for c, P in cache.items()}

    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存 {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
