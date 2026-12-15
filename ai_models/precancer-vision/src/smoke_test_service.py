"""服务链路冒烟测试：用随机权重的假 checkpoint 验证 predict / gradcam / server 的代码。

不依赖真实训练结果，跑通说明整条链路没写错。

用法：
    .venv-01\\Scripts\\python.exe src\\smoke_test_service.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import timm
import torch
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from predict import DualHead, Predictor          # noqa: E402

DUMMY = ROOT / "runs" / "_dummy" / "best.pt"
SAMPLE = ROOT / "datasets" / "opmd" / "raw" / "mouth_data" / "OCA"


def make_dummy_ckpt() -> Path:
    arch = "vit_base_patch16_dinov3"
    bb = timm.create_model(arch, pretrained=True, num_classes=0, dynamic_img_size=True)
    model = DualHead(bb, bb.num_features)
    DUMMY.parent.mkdir(parents=True, exist_ok=True)
    torch.save({
        "state_dict": model.state_dict(),
        "arch": arch,
        "size": 384,
        "mean": [0.485, 0.456, 0.406],
        "std": [0.229, 0.224, 0.225],
        "best_epoch": 0,
        "val_macro_f1": 0.0,
        "classes": ["Normal", "OLK", "OLP", "OSF", "OCA"],
    }, DUMMY)
    return DUMMY


def pick_image() -> Path:
    imgs = [p for p in SAMPLE.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"}]
    if not imgs:
        raise RuntimeError(f"{SAMPLE} 下没有图片")
    return sorted(imgs)[0]


def main() -> int:
    print("[1/3] 造一个假权重（随机初始化）")
    ckpt = make_dummy_ckpt()
    print(f"      {ckpt.relative_to(ROOT)}")

    print("[2/3] 加载 Predictor 并推理")
    p = Predictor(ckpt)
    img = Image.open(pick_image())
    r = p.predict(img, want_heatmap=True)

    assert "five_class" in r and len(r["five_class"]) == 5, "五分类字段缺失"
    assert "risk" in r and "level" in r["risk"], "风险字段缺失"
    assert "heatmap_png_base64" in r, f"热力图失败：{r.get('heatmap_error')}"
    hm = r["heatmap_png_base64"]
    assert len(hm) > 1000, "热力图 base64 太短，可能没生成成功"

    show = dict(r)
    show.pop("heatmap_png_base64")
    print(json.dumps(show, ensure_ascii=False, indent=2))
    print(f"      热力图 base64 长度 {len(hm)}")

    print("[3/3] 校验 FastAPI 应用可导入")
    import server
    routes = [getattr(rt, "path", "") for rt in server.app.routes]
    need = {"/health", "/classes", "/predict", "/predict_base64"}
    missing = need - set(routes)
    assert not missing, f"缺少路由：{missing}"
    print(f"      路由齐全：{sorted(need)}")

    print("\n[OK] 推理链路全部跑通。真权重到位后只需把 --ckpt 指过去。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
