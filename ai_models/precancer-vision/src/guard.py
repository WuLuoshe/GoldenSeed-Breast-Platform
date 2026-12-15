"""推理前/后的守卫：图像质量门控 + 分布外拒识。

设计取向：**宁可漏拦，不可误杀。**
- 质量门控只拦"明显不可用"（过暗/过曝/严重模糊），边界情况放行
- 原因：训练数据本身质量参差，过度拦截会把正常图也挡掉

两个信号：
1. 启发式（亮度/对比度/清晰度）：只对极端值报警
2. 学习型（DINOv3 特征 + 逻辑回归）：只在非常确定时报警

用 server.py：
    guard = Guard("models/current/gate.json", "models/current/quality_model.json")
    q = guard.quality(img, feat)     # 推理前（feat 可复用同一次前向）
    o = guard.ood(feat)              # 推理后
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from quality_gate import brightness, contrast, sharpness


class Guard:
    def __init__(self, cfg_path, quality_model_path=None):
        cfg = json.loads(Path(cfg_path).read_text(encoding="utf-8"))

        q = cfg["quality"]
        self.sharp_p5 = q["sharpness_p5"]
        # 放宽：只有真正的极端值才拦
        self.bright_lo = max(0.18, q["bright_lo"] - 0.16)
        self.bright_hi = min(0.92, q["bright_hi"] + 0.26)
        self.contrast_lo = max(0.04, q["contrast_lo"] * 0.4)

        o = cfg["ood"]
        c = np.asarray(o["centroids"], dtype=np.float32)
        self.centroids = c / np.maximum(np.linalg.norm(c, axis=1, keepdims=True), 1e-8)
        self.ood_thr = float(o["thr"])

        # 学习型质量模型（可选）
        self.q_coef = None
        if quality_model_path and Path(quality_model_path).exists():
            qm = json.loads(Path(quality_model_path).read_text(encoding="utf-8"))
            self.q_coef = np.asarray(qm["coef"], dtype=np.float32)
            self.q_b = float(qm["intercept"])
            self.q_thr = float(qm.get("threshold", 0.0)) * 0.2   # 更保守

    # ---------- 质量门控 ----------
    def quality(self, img: Image.Image, feat: np.ndarray | None = None) -> dict:
        s, b, c = sharpness(img), brightness(img), contrast(img)
        reasons = []
        if b < self.bright_lo:
            reasons.append(f"图像过暗（亮度 {b:.2f} < {self.bright_lo:.2f}），请补光后重拍")
        if b > self.bright_hi:
            reasons.append(f"图像过曝（亮度 {b:.2f} > {self.bright_hi:.2f}），请避光后重拍")
        if c < self.contrast_lo:
            reasons.append(f"对比度过低（{c:.2f} < {self.contrast_lo:.2f}），请对焦后重拍")

        learned = None
        if feat is not None and self.q_coef is not None:
            z = float(self.q_coef @ feat + self.q_b)
            learned = 1.0 / (1.0 + np.exp(-z))
            if learned < self.q_thr:
                reasons.append(f"画面清晰度不足（质量分 {learned:.2f}）")

        return {
            "ok": not reasons,
            "reasons": reasons,
            "detail": {"sharpness": round(s, 1), "brightness": round(b, 3),
                       "contrast": round(c, 3),
                       "learned_score": None if learned is None else round(float(learned), 3)},
        }

    # ---------- 分布外拒识 ----------
    def ood(self, feat: np.ndarray) -> dict:
        f = feat / max(float(np.linalg.norm(feat)), 1e-8)
        sim = float((self.centroids @ f).max())
        unknown = sim < self.ood_thr
        return {
            "similarity": round(sim, 4),
            "threshold": round(self.ood_thr, 4),
            "unknown": bool(unknown),
            "message": ("该图像与训练数据差异较大，模型判断可能不可靠，建议人工复核"
                        if unknown else ""),
        }
