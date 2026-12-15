"""Oracle 测试：把真值框/真值点喂给 SAM2，看它能不能分割口腔黏膜病变。

目的：排除"提示不准"这个因素，直接测"给定正确位置后，SAM 能否画出正确边界"。

判据：
    IoU > 0.6  → 定位还有戏（瓶颈在提示策略）
    IoU < 0.4  → 定位彻底关闭（病灶本身不可分割）

用法：python src/sam_oracle.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from ultralytics import SAM

ROOT = Path(__file__).resolve().parent.parent
SL = ROOT / "datasets" / "srilanka"
OUT = ROOT / "results" / "sam_oracle.json"
S = 512          # 统一比较尺寸


def load_gt():
    an = json.loads((SL / "Annotation.json").read_text(encoding="utf-8"))
    id2name = {im["id"]: Path(im["file_name"]).stem for im in an["images"]}
    gt = {}
    for a in an["annotations"]:
        if a["category_id"] != 1:
            continue
        fn = id2name[a["image_id"]]
        seg = a.get("segmentation")
        if isinstance(seg, list) and seg and isinstance(seg[0], (int, float)):
            gt.setdefault(fn, []).append(np.array(seg, dtype=np.float32).reshape(-1, 2))
    return gt, {a["image_id"]: a["bbox"] for a in an["annotations"] if a["category_id"] == 1}


def main() -> int:
    idx = json.loads((SL / "index.json").read_text(encoding="utf-8"))
    fold0 = [it for it in idx["items"] if it["fold"] == 0 and it["image"] != "N-260-01"]
    gt, bbox_of = load_gt()
    imgs = [it for it in fold0 if it["image"] in gt]
    print(f"fold0 有病灶标注的图：{len(imgs)}")

    model = SAM("sam2_t.pt")
    res = {"box": [], "point": [], "detail": []}

    for n, it in enumerate(imgs, 1):
        name = it["image"]
        p = SL / it["path"]
        try:
            im = Image.open(p).convert("RGB")
        except Exception:
            continue
        W, H = im.size

        # GT 掩膜（原尺寸 → S×S）
        m = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(m)
        for poly in gt[name]:
            d.polygon([tuple(q) for q in poly], fill=255)
        gtm = (np.asarray(m.resize((S, S), Image.NEAREST)) > 127)

        # GT 框提示
        a = next(x for x in json.loads((SL / "Annotation.json").read_text(encoding="utf-8"))["annotations"]
                 if False) if False else None
        # 用多边形算包围框（更稳）
        pts = np.vstack(gt[name])
        x0, y0 = float(pts[:, 0].min()), float(pts[:, 1].min())
        x1, y1 = float(pts[:, 0].max()), float(pts[:, 1].max())
        cx, cy = float(pts[:, 0].mean()), float(pts[:, 1].mean())

        ious = {}
        for tag, kw in (("box", {"bboxes": [[x0, y0, x1, y1]]}),
                        ("point", {"points": [[cx, cy]], "labels": [1]})):
            try:
                r = model.predict(str(p), verbose=False, **kw)[0]
                if r.masks is None or len(r.masks.data) == 0:
                    ious[tag] = 0.0
                    continue
                mk = r.masks.data[0].cpu().numpy().astype(bool)
                mki = np.asarray(Image.fromarray(mk.astype(np.uint8) * 255).resize((S, S), Image.NEAREST)) > 127
                inter = (mki & gtm).sum()
                union = (mki | gtm).sum()
                ious[tag] = float(inter / union) if union else 0.0
            except Exception as e:
                ious[tag] = 0.0
        res["box"].append(ious["box"]); res["point"].append(ious["point"])
        res["detail"].append({"image": name, **ious})
        if n % 50 == 0:
            print(f"  {n}/{len(imgs)}  当前 box IoU 均值 {np.mean(res['box']):.3f}", flush=True)

    print("\n" + "=" * 58)
    for tag, label in (("box", "真值框提示"), ("point", "真值中心点提示")):
        v = np.array(res[tag])
        print(f"{label}：n={len(v)}")
        print(f"   IoU 均值 {v.mean():.3f}   中位 {np.median(v):.3f}")
        print(f"   IoU>0.5 占比 {(v>0.5).mean()*100:.1f}%   >0.6 占比 {(v>0.6).mean()*100:.1f}%")
    print("=" * 58)

    # 对比之前的三种方法
    print("\n对照：Grad-CAM 0.28 / U-Net 0.37 / YOLO mAP@0.5 0.206")
    best = max(np.mean(res["box"]), np.mean(res["point"]))
    if best > 0.6:
        print("→ ✅ 超过 0.6：瓶颈在提示策略，定位还有戏")
    elif best > 0.4:
        print("→ ⚠️ 0.4~0.6：勉强，但不足以做精确标注")
    else:
        print("→ ❌ 低于 0.4：即使给定真值位置也分不出边界，定位彻底关闭")

    out = {"n": len(res["box"]),
           "box": {"mean": float(np.mean(res["box"])), "median": float(np.median(res["box"])),
                   "gt05": float((np.array(res["box"]) > 0.5).mean())},
           "point": {"mean": float(np.mean(res["point"])), "median": float(np.median(res["point"])),
                     "gt05": float((np.array(res["point"]) > 0.5).mean())},
           "detail": res["detail"]}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已保存 {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
