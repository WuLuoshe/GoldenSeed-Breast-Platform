"""推理服务：给前端（J）和后端（I）调用的 HTTP 接口。

启动：
    .venv-01\\Scripts\\python.exe src\\server.py --ckpt runs/01/.../best.pt --port 8000

接口：
    GET  /health              健康检查 + 模型信息
    GET  /classes             类别列表与免责声明
    POST /predict             上传图片文件（multipart/form-data，字段名 image）
    POST /predict_base64      JSON 传 base64 图片

示例（PowerShell）：
    curl.exe -X POST "http://127.0.0.1:8000/predict?want_heatmap=true&threshold=0.5" `
             -F "image=@C:\\path\\to\\photo.jpg"
"""
from __future__ import annotations

import argparse
import base64
import io
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image
from pydantic import BaseModel

from predict import CLASS_NAMES_EN, CLASS_NAMES_ZH, DISCLAIMER, HIGH_RISK, Predictor

app = FastAPI(
    title="口腔智护 · 癌前病变视觉识别服务",
    description="输入口腔照片，输出病变分型、风险分级与可疑区域热力图。仅供辅助提示，不构成诊断。",
    version="0.1.0",
)

# 允许前端跨域调用（J 的前端可能跑在别的端口）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],          # 演示阶段放开；上线要收紧成具体域名
    allow_methods=["*"],
    allow_headers=["*"],
)

# 筛查流程扩展接口（规则 / 报告 / 随访），见 api_extra.py
try:
    from api_extra import router as _extra_router
    app.include_router(_extra_router)
except Exception as _e:      # 扩展模块缺失不应影响主推理服务
    print('扩展接口未加载:', _e)

PREDICTOR: Predictor | None = None
GUARD = None
START_TIME = time.time()
CALLS = {"total": 0, "failed": 0, "rejected_quality": 0, "flagged_ood": 0}
ROOT_GATE = Path("models/current")


class Base64Req(BaseModel):
    image_base64: str
    want_heatmap: bool = False
    threshold: float = 0.5


def get_predictor() -> Predictor:
    if PREDICTOR is None:
        raise HTTPException(503, "模型尚未加载")
    return PREDICTOR


def _run(pil_img: Image.Image, want_heatmap: bool, threshold: float) -> dict:
    CALLS["total"] += 1
    try:
        pr = get_predictor()
        feat = pr.embed(pil_img) if GUARD is not None else None

        # ① 质量门控：图不能看就直接拒绝，不给出假结论
        if GUARD is not None:
            q = GUARD.quality(pil_img, feat)
            if not q["ok"]:
                CALLS["rejected_quality"] += 1
                return {
                    "status": "rejected_quality",
                    "quality": q,
                    "decision": "图像质量不足，请重新拍摄：" + "；".join(q["reasons"]),
                    "disclaimer": DISCLAIMER,
                    "request_id": uuid.uuid4().hex[:12],
                }

        r = pr.predict(pil_img, want_heatmap=want_heatmap, threshold=threshold)

        # ② 分布外拒识：不认识就提示复核
        if GUARD is not None and feat is not None:
            ood = GUARD.ood(feat)
            r["ood"] = ood
            if ood["unknown"]:
                CALLS["flagged_ood"] += 1

        r["status"] = "ok"
        r["request_id"] = uuid.uuid4().hex[:12]
        return r
    except Exception as e:
        CALLS["failed"] += 1
        raise HTTPException(500, f"推理失败：{e}")


@app.get("/health")
def health():
    ok = PREDICTOR is not None
    return {
        "status": "ok" if ok else "model_not_loaded",
        "uptime_seconds": int(time.time() - START_TIME),
        "calls": CALLS,
        "model": PREDICTOR.meta if ok else None,
        "device": PREDICTOR.device if ok else None,
    }


@app.get("/classes")
def classes():
    return {
        "classes_en": CLASS_NAMES_EN,
        "classes_zh": [CLASS_NAMES_ZH[c] for c in CLASS_NAMES_EN],
        "high_risk_classes": sorted(HIGH_RISK),
        "note": "五分类给出病变类型；risk 才是产品真正输出的『要不要转诊』。",
        "disclaimer": DISCLAIMER,
    }


@app.post("/predict")
async def predict(
    image: UploadFile = File(..., description="口腔照片"),
    want_heatmap: bool = Query(False, description="是否返回热力图(base64)"),
    threshold: float = Query(0.5, ge=0.0, le=1.0, description="高风险判定阈值，筛查建议 0.35~0.5"),
):
    raw = await image.read()
    if not raw:
        raise HTTPException(400, "文件为空")
    try:
        pil = Image.open(io.BytesIO(raw))
    except Exception:
        raise HTTPException(400, "无法解析为图片，支持 jpg/png/webp")
    return _run(pil, want_heatmap, threshold)


@app.post("/predict_base64")
def predict_b64(req: Base64Req):
    try:
        raw = base64.b64decode(req.image_base64.split(",")[-1])
        pil = Image.open(io.BytesIO(raw))
    except Exception:
        raise HTTPException(400, "base64 解码或图片解析失败")
    return _run(pil, req.want_heatmap, req.threshold)


def main() -> None:
    global PREDICTOR
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True, help="best.pt 路径")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--gate", default="models/current/gate.json",
                    help="质量门控 + OOD 配置；不存在则跳过守卫")
    args = ap.parse_args()

    global PREDICTOR, GUARD
    print(f"加载权重：{args.ckpt}")
    PREDICTOR = Predictor(Path(args.ckpt))
    print(f"就绪：{PREDICTOR.meta}")

    gp = Path(args.gate)
    if gp.exists():
        from guard import Guard
        GUARD = Guard(gp, ROOT_GATE / "quality_model.json")
        print(f"守卫已启用：质量门控 + OOD 拒识（阈值 {GUARD.ood_thr:.3f}）")
    else:
        print(f"[!] 未找到 {gp}，跳过质量门控与 OOD 拒识")
    print(f"文档： http://{args.host}:{args.port}/docs")

    import uvicorn
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
