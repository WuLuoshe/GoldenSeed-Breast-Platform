"""对照实验：六分类模型是不是在靠“域”而不是“病理”识别良性？

如果模型把斯里兰卡的癌前/癌图也判成 benign，说明它学的是**画风**（域捷径），
而不是良性病变本身——那这个功能就是假的。

对照组：斯里兰卡 fold0 的 5 类图（同域、不同病理）。
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import numpy as np
import timm
import torch
from PIL import Image
from torchvision import transforms as T
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from step2_finetune import DualHead          # noqa: E402

NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA", 6: "Benign"}
SL = ROOT / "datasets" / "srilanka"


def main() -> int:
    ck = torch.load(ROOT / "runs/sixclass/best6.pt", map_location="cpu", weights_only=False)
    mean, std = ck["mean"], ck["std"]
    tf = T.Compose([T.Resize(int(384 * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                    T.CenterCrop(384), T.ToTensor(), T.Normalize(mean, std)])
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    m = DualHead(bb, bb.num_features)
    m.five = torch.nn.Linear(bb.num_features, 6)
    m.load_state_dict(ck["state_dict"])
    m.eval().cuda()

    idx = json.loads((SL / "index.json").read_text(encoding="utf-8"))
    items = [it for it in idx["items"] if it["fold"] == 0 and it["image"] != "N-260-01"]
    print(f"斯里兰卡 fold0 五类图：{len(items)} 张（同域、真值不是良性）")

    from collections import defaultdict
    by_cls = defaultdict(lambda: Counter())
    n = 0
    with torch.no_grad():
        for st in range(0, len(items), 32):
            chunk = items[st:st + 32]
            xs = []
            for it in chunk:
                xs.append(tf(Image.open(SL / it["path"]).convert("RGB")))
            x = torch.stack(xs).cuda()
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l6, _ = m(x)
            pred = torch.softmax(l6.float(), 1).cpu().numpy().argmax(1)
            for it, pd in zip(chunk, pred):
                by_cls[it["class"]][int(pd) + 1] += 1
            n += len(chunk)

    print("\n按真值类别，预测分布：")
    total_benign = 0
    for c in [1, 2, 3, 4, 5]:
        cnt = by_cls[c]
        nb = cnt.get(6, 0)
        tot = sum(cnt.values())
        total_benign += nb
        dist = "  ".join(f"{NAMES[k]}={v}" for k, v in sorted(cnt.items()))
        print(f"  {NAMES[c]:<7} n={tot:>3}  判为 Benign {nb:>3} ({nb/tot*100:5.1f}%)   {dist}")

    rate = total_benign / n * 100
    print(f"\n★ 同域癌前/癌被判为 benign 的比例：{total_benign}/{n} = {rate:.1f}%")
    if rate > 40:
        print("→ 结论：**模型主要靠“域”判断良性，不是病理**。功能不可信。")
    elif rate > 15:
        print("→ 结论：存在明显域捷径，良性识别被高估，需同域良性数据。")
    else:
        print("→ 结论：域捷径影响有限，良性识别主要靠病理特征。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
