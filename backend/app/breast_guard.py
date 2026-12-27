"""Clinical cross-check rules and patient-safe plain-language translation."""
from math import isfinite
from typing import Literal

from pydantic import BaseModel

ConflictSeverity = Literal["warning", "critical"]
PatientPathway = Literal["pending", "benign_observation", "malignant_care", "excluded"]


class ConflictWarning(BaseModel):
    code: str
    severity: ConflictSeverity
    title: str
    detail: str
    fields: list[str]


class PatientGuidance(BaseModel):
    pathway: PatientPathway
    headline: str
    summary: str
    checklist: list[str]


def _is_tnbc(profile: dict) -> bool:
    subtype = (profile.get("molecular_subtype") or "").strip().lower()
    if "tnbc" in subtype or "三阴" in subtype:
        return True
    return (
        profile.get("er_status") == "negative"
        and profile.get("pr_status") == "negative"
        and profile.get("her2_status") in ("0", "1+", "negative")
    )


LOW_RISK_THRESHOLD = 0.25
HIGH_RISK_THRESHOLD = 0.55


def risk_level(score: float | None) -> Literal["unknown", "low", "medium", "high"]:
    if score is None or not isfinite(score):
        return "unknown"
    if score < LOW_RISK_THRESHOLD:
        return "low"
    return "medium" if score < HIGH_RISK_THRESHOLD else "high"


def _is_low_risk(profile: dict) -> bool:
    score = profile.get("recurrence_risk_score")
    return profile.get("recurrence_risk_level") == "low" or risk_level(score) == "low"


def _is_high_risk(profile: dict) -> bool:
    score = profile.get("recurrence_risk_score")
    return profile.get("recurrence_risk_level") == "high" or risk_level(score) == "high"


def evaluate_clinical_conflicts(profile: dict) -> tuple[list[ConflictWarning], bool]:
    """Cross-check clinical guidelines against structured IHC/pCR/risk fields."""
    warnings: list[ConflictWarning] = []
    nature = profile.get("lesion_nature")
    stage = profile.get("management_stage")
    her2 = profile.get("her2_status")
    ki67 = profile.get("ki67_percent")
    pcr = profile.get("pcr_response")

    explicit = profile.get("recurrence_risk_level")
    calculated = risk_level(profile.get("recurrence_risk_score"))
    if explicit in ("low", "medium", "high") and calculated not in ("unknown", explicit):
        warnings.append(ConflictWarning(
            code="RISK_LEVEL_SCORE_MISMATCH", severity="warning",
            title="复发风险等级与评分不一致", detail="请核对录入的风险等级和评分。",
            fields=["recurrence_risk_level", "recurrence_risk_score"],
        ))

    if her2 in ("2+", "equivocal"):
        warnings.append(
            ConflictWarning(
                code="HER2_EQUIVOCAL_FISH_REQUIRED",
                severity="warning",
                title="HER2 灰区待 FISH 复测确认",
                detail="HER2 免疫组化为 2+/不确定，需结合 FISH/ISH 扩增检测结果后再最终定型。",
                fields=["her2_status", "molecular_subtype"],
            )
        )

    if _is_tnbc(profile) and _is_low_risk(profile):
        warnings.append(
            ConflictWarning(
                code="TNBC_LOW_RISK_CONFLICT",
                severity="critical",
                title="高危三阴性分型与低复发风险冲突",
                detail="分子分型提示三阴性（TNBC）或三受体全阴，但静态复发风险评估偏低，存在风险低估可能，需医生复核。",
                fields=["molecular_subtype", "er_status", "pr_status", "her2_status", "recurrence_risk_score", "recurrence_risk_level"],
            )
        )

    if pcr == "pCR" and _is_high_risk(profile):
        warnings.append(
            ConflictWarning(
                code="PCR_HIGH_RISK_CONFLICT",
                severity="warning",
                title="已达 pCR 但复发风险仍偏高",
                detail="新辅助治疗已评估为病理完全缓解（pCR），但静态复发风险仍为高危，建议核对分期与风险参数。",
                fields=["pcr_response", "recurrence_risk_score", "recurrence_risk_level"],
            )
        )

    if pcr == "non_pCR" and ki67 is not None and ki67 >= 30 and _is_low_risk(profile):
        warnings.append(
            ConflictWarning(
                code="NON_PCR_HIGH_KI67_LOW_RISK_CONFLICT",
                severity="critical",
                title="未达 pCR 且高 Ki-67 与低风险冲突",
                detail="新辅助未达 pCR 且 Ki-67 增殖指数 ≥30%，但复发风险提示为低危，需强制人工复核。",
                fields=["pcr_response", "ki67_percent", "recurrence_risk_score", "recurrence_risk_level"],
            )
        )

    if nature == "benign" and (
        pcr in ("pCR", "non_pCR")
        or profile.get("molecular_subtype") is not None
        or _is_high_risk(profile)
    ):
        warnings.append(
            ConflictWarning(
                code="BENIGN_MALIGNANT_MARKER_CONFLICT",
                severity="critical",
                title="良性诊断与恶性专属指标冲突",
                detail="病变性质标注为良性，但档案中存在分子分型、pCR 评估或高复发风险字段，请核对诊断归类。",
                fields=["lesion_nature", "molecular_subtype", "pcr_response", "recurrence_risk_level"],
            )
        )

    if (nature == "benign" and stage == "stage2_malignant") or (
        nature == "malignant" and stage == "stage2_benign"
    ):
        warnings.append(
            ConflictWarning(
                code="STAGE_NATURE_MISMATCH",
                severity="warning",
                title="病变性质与管理阶段路径不一致",
                detail="当前病变性质与所选管理阶段（良性观察 / 恶性诊疗）不匹配，请确认分流路径。",
                fields=["lesion_nature", "management_stage"],
            )
        )

    return warnings, len(warnings) > 0


def build_patient_guidance(profile: dict, *, is_initialized: bool, has_conflicts: bool,
                           critical: bool = False) -> PatientGuidance:
    """Translate clinician-signed profile into plain, jargon-free patient guidance."""
    if critical:
        return PatientGuidance(
            pathway="pending",
            headline="部分检查信息待医生进一步复核确认",
            summary="请等待医生复核结果，并按原预约时间复诊。",
            checklist=["复诊时请带齐检查报告"],
        )
    if not is_initialized:
        return PatientGuidance(
            pathway="pending",
            headline="医生正在复核您的评估结果",
            summary="当前暂无已签发的临床结论，待主治医生复核确认后，系统将为您同步通俗化的随访与康复建议。",
            checklist=[
                "按预约时间完成基础检查或等待门诊通知",
                "如有新发疼痛、肿块变化请及时线下就诊",
            ],
        )

    nature = profile.get("lesion_nature")
    stage = profile.get("management_stage")

    if nature == "benign":
        return PatientGuidance(
            pathway="benign_observation",
            headline="良性病变 · 定期观察与随访",
            summary="经医生复核，目前评估为良性病变，按常规周期进行超声观察与日常自查即可。",
            checklist=[
                "按医生约定周期复查乳腺超声（通常 3–6 个月）",
                "每月进行一次常规乳房自检，关注肿块大小或触痛变化",
                "若出现短期明显增大、皮肤异常或乳头溢液，及时复诊",
            ],
        )

    if nature == "malignant":
        stage_note = (
            "目前处于长期康复随访阶段，请坚持规律复查与日常健康打卡。"
            if stage == "stage3_followup"
            else "目前处于规范诊疗与阶段评估期，请按主治医生制定的计划配合复查。"
        )
        conflict_note = "部分检查指标仍需门诊进一步核对，请按医嘱按时复诊。" if has_conflicts else ""
        return PatientGuidance(
            pathway="malignant_care",
            headline="规范诊疗 · 阶段康复与复诊管理",
            summary=f"经医生复核，已为您制定分阶段随访与康复计划。{stage_note}{conflict_note}",
            checklist=[
                "按治疗与随访阶段规律完成复查和康复打卡",
                "记录日常不适症状或用药反应，复诊时反馈给主治医生",
                "保持均衡营养与适度规律作息，避免自行停药或更改方案",
            ],
        )

    if nature == "excluded":
        return PatientGuidance(
            pathway="excluded",
            headline="已排除肿瘤 · 常规健康管理",
            summary="经医生复核，当前已排除乳腺肿瘤风险，保持常规健康体检即可。",
            checklist=[
                "每年进行一次常规乳腺健康体检",
                "如有新发不适及时门诊咨询",
            ],
        )

    return PatientGuidance(
        pathway="pending",
        headline="待进一步明确诊断",
        summary="医生已记录初步信息，仍需结合后续检查明确诊断方向。",
        checklist=[
            "按医嘱完善补充检查",
            "检查结果齐备后及时复诊由医生确认方案",
        ],
    )
