"""
对外输出适配层：把二分类评估结果与字段前后对比整理成统一输出块。

边界：本模块只提供疗效评估提示与字段对比，不写诊断结论、不定分诊等级。
"""
from __future__ import annotations

from typing import Any

CLASS_NAMES = ["non_pCR", "pCR"]
CLASS_NAMES_ZH = {"non_pCR": "未达完全缓解", "pCR": "病理完全缓解"}

DISCLAIMER = "本结果为辅助评估提示，不构成诊断结论；是否缓解及后续方案以医生复核为准。"


def build_response_block(metrics: dict[str, Any], prob_pcr: float,
                         patient_id: str | None = None,
                         model_meta: dict[str, Any] | None = None,
                         threshold: float = 0.5) -> dict[str, Any]:
    """单样本/批量评估结果输出块。

    metrics: compute_metrics 输出；prob_pcr: P(pCR=1)。
    """
    pred_label = 1 if prob_pcr >= threshold else 0
    return {
        "patient_id": patient_id,
        "task": "pcr_binary",
        "model": model_meta or {},
        "prediction": {
            "label": CLASS_NAMES[pred_label],
            "label_zh": CLASS_NAMES_ZH[CLASS_NAMES[pred_label]],
            "prob_pcr": round(float(prob_pcr), 4),
            "threshold": threshold,
        },
        "metrics": {
            "auroc": metrics.get("auroc"),
            "f1": metrics.get("f1"),
            "sensitivity_pcr": metrics.get("sensitivity_pcr"),
            "specificity_nonpcr": metrics.get("specificity_nonpcr"),
        },
        "disclaimer": DISCLAIMER,
    }


def build_compare_block(compare_result: dict[str, Any]) -> dict[str, Any]:
    """报告字段前后对比输出块（透传 report_compare 结果）。"""
    return {
        "patient_id": compare_result.get("patient_id"),
        "rows": compare_result.get("rows", []),
        "post_only": compare_result.get("post_only", []),
        "disclaimer": compare_result.get(
            "disclaimer",
            "字段对比仅作辅助提示，不构成诊断结论；以医生复核为准。",
        ),
    }


def build_profile_suggestion(prob_pcr: float, threshold: float = 0.5,
                             model_meta: dict[str, Any] | None = None,
                             compare_result: dict[str, Any] | None = None) -> dict[str, Any]:
    """
    把 AI 预测映射为后端 breast_profile 的 pcr_response 建议值。

    重要：后端 PUT /v1/patients/{pid}/breast-profile 仅 clinician/admin 可写，
    AI 不得自动覆盖医生复核结论。本函数只产出“建议值 + 摘要草稿”，
    供前端展示 / 医生确认后由医生本人 PUT 落库。
    """
    label = "pCR" if prob_pcr >= threshold else "non_pCR"
    summary = (
        f"【AI辅助建议·待医生复核】模型预测{CLASS_NAMES_ZH[label]}"
        f"（P(pCR)={prob_pcr:.2f}，阈值{threshold}）。"
    )
    if compare_result:
        changed = [
            r for r in compare_result.get("rows", [])
            if r.get("change") not in ("不变", "一侧缺失", "无完整数值", "无完整分级")
        ]
        if changed:
            summary += "字段变化：" + "；".join(
                f"{r.get('label')}{r.get('change')}" for r in changed[:6]
            ) + "。"
    summary += "本建议不自动写入档案，须由医生复核后经 PUT /v1/patients/{pid}/breast-profile 落库。"

    return {
        "pcr_response": label,
        "clinical_summary_draft": summary[:1000],
        "prob_pcr": round(float(prob_pcr), 4),
        "threshold": threshold,
        "model": model_meta or {},
        "write_policy": "ai_suggestion_only__clinician_put_required",
        "disclaimer": DISCLAIMER,
    }
