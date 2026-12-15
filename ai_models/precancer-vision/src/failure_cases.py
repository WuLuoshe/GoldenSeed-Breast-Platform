"""失败案例库：把测试集的每一个错误都列出来并可视化。

产出：
    results/failures.csv          全部错误（真值/预测/置信度/文件名）
    results/failures_grid.jpg     错误图联图，便于人工分类
    results/failure_summary.json  混淆矩阵与错误类型统计
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import timm
import torch
from PIL import Image, ImageDraw, ImageFont
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from predict import DualHead                        # noqa: E402

NAMES = {1: "正常", 2: "白斑", 3: "苔藓", 4: "纤维化", 5: "癌"}
HIGH = {2, 4, 5}
TILE = 260


def main() -> int:
    ck = torch.load(ROOT / "models/current/best.pt", map_location="cpu", weights_only=False)
    bb = timm.create_model(ck["arch"], pretrained=False, num_classes=0, dynamic_img_size=True)
    m = DualHead(bb, bb.num_features)
    m.load_state_dict(ck["state_dict"])
    m.eval().cuda()
    tf = T.Compose([T.Resize(int(384 * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                    T.CenterCrop(384), T.ToTensor(), T.Normalize(ck["mean"], ck["std"])])

    o = json.loads((ROOT / "datasets/opmd/index.json").read_text(encoding="utf-8"))
    items = o["items"]
    rows = []
    for i in o["splits"]["test"]:
        it = items[i]
        rows.append({"file": it["path"].split("/")[-1],
                     "path": ROOT / "datasets/opmd/raw/mouth_data" / it["path"],
                     "label": it["label"]})

    P = []
    with torch.no_grad():
        for st in range(0, len(rows), 32):
            chunk = rows[st:st + 32]
            x = torch.stack([tf(Image.open(r["path"]).convert("RGB")) for r in chunk]).cuda()
            with torch.autocast("cuda", dtype=torch.bfloat16):
                l5, _ = m(x)
            P.append(torch.softmax(l5.float(), 1).cpu().numpy())
    P = np.vstack(P)

    pred = P.argmax(1) + 1
    conf = P.max(1)
    errs = []
    for r, p, c in zip(rows, pred, conf):
        if p != r["label"]:
            errs.append({**r, "pred": int(p), "conf": float(c),
                         "true_name": NAMES[r["label"]], "pred_name": NAMES[int(p)],
                         "high_true": r["label"] in HIGH, "high_pred": int(p) in HIGH})

    print(f"测试集 {len(rows)} 张，错误 {len(errs)} 张（准确率 {(len(rows)-len(errs))/len(rows):.3f}）")

    # 混淆统计
    conf_mat = Counter((e["true_name"], e["pred_name"]) for e in errs)
    print("\n错误类型（真值 → 预测）：")
    for (a, b), n in conf_mat.most_common():
        print(f"  {a} → {b}: {n}")

    risky = [e for e in errs if (not e["high_true"]) and e["high_pred"]]
    missed = [e for e in errs if e["high_true"] and (not e["high_pred"])]
    print(f"\n假阳性（低危→高危）：{len(risky)}")
    print(f"漏检（高危→低危）：{len(missed)}")
    if missed:
        print("  漏检的都是：", Counter(e["true_name"] for e in missed).most_common())

    # CSV
    import csv
    csv_path = ROOT / "results" / "failures.csv"
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["file", "true_name", "pred_name", "conf",
                                          "high_true", "high_pred"])
        w.writeheader()
        for e in sorted(errs, key=lambda x: -x["conf"]):
            w.writerow({k: e[k] for k in w.fieldnames})
    print(f"\n已保存 {csv_path.relative_to(ROOT)}")

    # 联图
    if errs:
        errs.sort(key=lambda x: -x["conf"])
        sel = errs[:36]
        cols = 6
        rr = (len(sel) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * TILE, rr * (TILE + 26)), "white")
        d = ImageDraw.Draw(sheet)
        try:
            font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 13)
        except Exception:
            font = ImageFont.load_default()
        for i, e in enumerate(sel):
            im = Image.open(e["path"]).convert("RGB")
            im.thumbnail((TILE, TILE))
            tile = Image.new("RGB", (TILE, TILE), "#111")
            tile.paste(im, ((TILE - im.width) // 2, (TILE - im.height) // 2))
            c, r2 = i % cols, i // cols
            sheet.paste(tile, (c * TILE, r2 * (TILE + 26)))
            txt = f"{e['true_name']}→{e['pred_name']} {e['conf']:.2f}"
            d.text((c * TILE + 3, r2 * (TILE + 26) + TILE + 4), txt, fill="black", font=font)
        gp = ROOT / "results" / "failures_grid.jpg"
        sheet.save(gp, quality=86)
        print(f"联图已保存 {gp.relative_to(ROOT)}（前 {len(sel)} 张，按置信度降序）")

    (ROOT / "results/failure_summary.json").write_text(json.dumps({
        "n_test": len(rows), "n_err": len(errs),
        "acc": (len(rows) - len(errs)) / len(rows),
        "confusions": {f"{a}->{b}": n for (a, b), n in conf_mat.items()},
        "false_positive": len(risky), "missed": len(missed),
        "missed_by_class": dict(Counter(e["true_name"] for e in missed)),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
