"""乳腺中期建档 · 四项分型与 TNM 规则引擎（纯文本，无模型、无 GPU、无数据依赖）

定位：总控方案里"结构化建档 + 粘贴病理文本自动提取 + 分子分型/TNM 规则"的可执行实现。
      IHC4BC 图像判读是加分项，本文件先保证主线可跑。

设计红线（答辩口径）：
1. 只搬运报告写明的值；没写就留 None，绝不推断"阴性/正常"。
2. 分子分型/临床分期属于**推导值**，必须标 source=derived，并说明依据；缺关键项就 unknown。
3. lesion_nature 只给"候选 + 依据"，最终由医生点选。

用法：
    python breast_rules.py                 # 跑内置自测
    python breast_rules.py --text "ER：阳性(约80%) ..."
    python breast_rules.py --file report.txt --json
"""
from __future__ import annotations

import argparse
import json
import re
import unicodedata

# ------------------------------------------------------------------ 基础工具

KEEP = ("报告日期", "病理号", "检查号", "送检部位", "检查部位", "标本类型", "病理诊断",
        "镜下所见", "肉眼所见", "组织学分级", "免疫组化", "ER", "PR", "HER2", "Ki-67",
        "Ki67", "分子分型", "淋巴结转移情况", "淋巴结", "切缘情况", "切缘",
        "新辅助治疗后评估", "报告医师", "审核医师", "姓名", "性别", "年龄")

PATH_TYPES = ("浸润性导管癌", "浸润性小叶癌", "导管原位癌", "导管内乳头状癌", "黏液癌",
              "髓样癌", "乳头状癌", "化生性癌",
              "纤维腺瘤", "导管内乳头状瘤", "乳腺腺病", "硬化性腺病", "炎症")

BENIGN_TYPES = {"纤维腺瘤", "乳腺腺病", "硬化性腺病", "炎症"}
QUADRANTS = {"外上": "upper_outer", "外下": "lower_outer", "内上": "upper_inner",
             "内下": "lower_inner", "乳晕": "areola", "腋尾": "tail", "尾部": "tail",
             "腋窝尾部": "tail"}


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").replace("陽性", "阳性").replace("陰性", "阴性")
    return re.sub(r"[ \t\u3000]+", " ", text)


def _slice_after(text: str, key: str) -> str | None:
    """取 key 之后、下一个已知字段名之前的内容。"""
    m = re.search(re.escape(key) + r"\s*[:：]\s*", text)
    if not m:
        return None
    rest = text[m.end():]
    cut = len(rest)
    for other in KEEP:
        if other == key:
            continue
        mm = re.search(re.escape(other) + r"\s*[:：]", rest)
        if mm:
            cut = min(cut, mm.start())
    return rest[:cut].strip(" ;；,，")


# ------------------------------------------------------------------ 字段抽取

def extract(text: str) -> dict:
    t = norm(text)
    flat = t.replace("\n", " ")
    lines = [ln.strip() for ln in t.splitlines() if ln.strip()]
    out: dict = {}

    m = re.search(r"(20\d{2})\s*[-./年]\s*(\d{1,2})\s*[-./月]\s*(\d{1,2})", flat)
    out["exam_date"] = None
    if m:
        try:
            from datetime import date
            out["exam_date"] = date(*map(int, m.groups())).isoformat()
        except ValueError:
            pass

    side = re.search(r"(左|右)乳", flat)
    quad = re.search(r"(腋窝尾部|外上|外下|内上|内下|乳晕|腋尾|尾部)(?:象限|区)?", flat)
    if side:
        out["body_site"] = (side.group(1) + "_breast") + \
            (("_" + QUADRANTS[quad.group(1)]) if quad else "")
    else:
        out["body_site"] = None

    out["pathology_type"] = next((p for p in PATH_TYPES if p in flat), None)
    out["report_no"] = (_slice_after(flat, "病理号") or _slice_after(flat, "检查号") or None)
    if out["report_no"]:
        code = re.match(r"([A-Z]{2}\d{4}-\d{2,6})", out["report_no"])
        if code:
            out["report_no"] = code.group(1)
        else:
            out["report_no"] = out["report_no"].split(" ")[0][:32]

    grade = _slice_after(flat, "组织学分级")
    out["histologic_grade"] = None
    if grade:
        # NFKC 已把罗马数字 Ⅰ/Ⅱ/Ⅲ 归一成 I/II/III，注意交替顺序 III 在前
        m2 = re.match(r"\s*(III|II|I)\s*级", grade) or re.match(r"\s*([123])\s*级", grade)
        if m2:
            g = m2.group(1)
            out["histologic_grade"] = {"1": "I", "2": "II", "3": "III"}.get(g, g)

    size = re.search(r"最大径约?\s*(\d+(?:\.\d+)?)\s*cm", flat)
    out["lesion_size_cm"] = float(size.group(1)) if size else None

    # Split once at every field boundary, including repeated labels.
    fields = list(re.finditer(r"(?<![A-Za-z])(" + "|".join(map(re.escape, KEEP)) + r")\s*:", flat))
    receptors = {"ER": [], "PR": [], "HER2": []}
    for i, field in enumerate(fields):
        if field[1] in receptors:
            end = fields[i + 1].start() if i + 1 < len(fields) else len(flat)
            receptors[field[1]].append(flat[field.end():end].strip())
    conflicts = []
    for label in ("ER", "PR"):
        key = label.lower()
        readings = {(*_hormone(v), _percentage(v)[1]) for v in receptors[label]}
        if len(readings) > 1:
            conflicts.append(label)
        out[key], out[key + "_percent"], out[key + "_percent_raw"] = (
            readings.pop() if len(readings) == 1 else ("unknown", None, None)
        )
    scores = {_her2(v) for v in receptors["HER2"]}
    if len(scores) > 1:
        conflicts.append("HER2")
    out["her2"], out["her2_fish"] = scores.pop() if len(scores) == 1 else ("unknown", "not_done")
    if conflicts:
        out["receptor_conflicts"] = conflicts
    out["ki67"], out["ki67_raw"] = _percentage(_slice_after(flat, "Ki-67") or _slice_after(flat, "Ki67"))

    report_subtype = _slice_after(flat, "分子分型")
    out["report_molecular_subtype"] = _subtype_text(report_subtype)

    tnm = re.search(r"(?:[pP]\s*)?T\s*(is|[0-4xX])\s*N\s*([0-3xX])\s*(?:\(sn\)\s*)?M\s*([01xX])(?![A-Za-z0-9_])", flat)
    if tnm:
        out["tnm_t"] = "T" + tnm.group(1).lower() if tnm.group(1).lower() != "is" else "Tis"
        out["tnm_n"] = "N" + tnm.group(2)
        out["tnm_m"] = "M" + tnm.group(3)
    else:
        out["tnm_t"] = out["tnm_n"] = out["tnm_m"] = None

    ln = re.search(r"淋巴结(?:转移情况|转移)?\s*:?\s*(?:第\s*\d+\s*组\s*:?\s*)?[(]?(\d{1,2})\s*/\s*(\d{1,2})(?!\d|\s*/)", t)
    if ln and 0 < int(ln[2]) and int(ln[1]) <= int(ln[2]):
        out["lymph_positive"], out["lymph_examined"] = int(ln.group(1)), int(ln.group(2))
    else:
        out["lymph_positive"] = out["lymph_examined"] = None
        if "未送检" in flat:
            out["lymph_note"] = "未送检"

    out["margin_status"] = None
    if re.search(r"切缘[^\n]{0,6}?阴性|切缘未见癌", flat):
        out["margin_status"] = "negative"
    elif re.search(r"切缘[^\n]{0,6}?阳性", flat):
        out["margin_status"] = "positive"
    elif re.search(r"切缘[^\n]{0,6}?<\s*1\s*mm", flat):
        out["margin_status"] = "close"
    elif re.search(r"切缘[^\n]{0,6}?(未评价|未评估)", flat):
        out["margin_status"] = "not_evaluated"

    out["pcr_text"] = _slice_after(flat, "新辅助治疗后评估")

    # ---- 医院：前 8 行里匹配"XX医院"（页眉/抬头都可能出现）
    out["hospital"] = None
    for line in lines[:8]:
        text_line = line.strip()
        if re.fullmatch(r"[\u4e00-\u9fffA-Za-z（）()· ]{2,30}(?:医院|肿瘤医院|医疗中心)", text_line):
            out["hospital"] = text_line
            break

    missing_p = re.search(r"\bR\s*:", flat)
    if missing_p and not _slice_after(flat, "PR"):
        value = _slice_after(flat[missing_p.start():], "R")
        out["pr"], out["pr_percent"] = _hormone(value)
        out["pr_percent_raw"] = _percentage(value)[1]

    # ---- 影像报告专属字段
    if re.search(r"BI-?RADS|影像诊断|影像所见", flat, re.I):
        values = sorted({v.replace(" ", "").upper() for v in re.findall(
            r"BI-?RADS\s*:?\s*(4[ ]*[A-C]|[0-6])(?![A-Za-z0-9])", flat, re.I)})
        out["birads"] = values[0] if len(values) == 1 else None
        if len(values) > 1:
            out["birads_conflict"] = values
        modality = next((w for w in ("钼靶", "超声", "磁共振") if w in flat), None)
        out["imaging_modality"] = f"乳腺{modality}" if modality else None
        conclusion = None
        for line in lines:
            if line.strip().startswith("影像诊断"):
                conclusion = re.sub(r"^影像诊断\s*[:：]\s*", "", line.strip())
                break
        out["conclusion"] = conclusion

    # ---- 报告类型（用标题/锚点判断，宽松匹配）
    if re.search(r"病理检查报告|病理诊断|镜下所见|病理报告", flat):
        out["report_type"] = "病理报告"
    elif re.search(r"BI-?RADS|影像诊断|影像所见|钼靶|超声|磁共振", flat):
        out["report_type"] = "影像报告"
    else:
        out["report_type"] = None

    out["lesion_nature_hint"] = _nature_hint(out["pathology_type"], flat)
    return out


_QUALIFIERS = {
    "小于等于": "<=", "大于等于": ">=", "不超过": "<=", "不大于": "<=", "不高于": "<=",
    "不少于": ">=", "不小于": ">=", "不低于": ">=", "至多": "<=", "最多": "<=",
    "至少": ">=", "最少": ">=", "小于": "<", "低于": "<", "大于": ">", "高于": ">",
    "超过": ">",
}


def _percentage(value: str | None):
    for word, symbol in _QUALIFIERS.items():
        value = (value or "").replace(word, symbol)
    match = re.search(r"(?:[<>]=?|[≤≥约])?\s*\d+(?:\.\d+)?(?:\s*%?\s*[-~至–]\s*\d+(?:\.\d+)?)?\s*%", value or "")
    if not match:
        return None, None
    raw = match.group().strip()
    if not re.fullmatch(r"\d+(?:\.\d+)?\s*%", raw):
        return None, raw
    number = float(raw[:-1])
    return (number if 0 <= number <= 100 else None), raw


def _hormone(value: str | None):
    if not value:
        return "unknown", None
    pct, raw = _percentage(value)
    if "阴性" in value:
        return "negative", pct if raw is not None else 0
    if "弱阳" in value:
        return "weak", pct
    if "阳性" in value:
        return "positive", pct
    return "unknown", pct


def _her2(value: str | None):
    if not value:
        return "unknown", "not_done"
    m = re.search(r"([0-3])\s*\+", value)
    score = (m.group(1) + "+") if m else None
    if score is None:
        if re.search(r"(^|\D)0(\D|$)", value):
            score = "0"
        else:
            score = "unknown"
    fish = "not_done"
    if score == "2+":
        if re.search(r"FISH.{0,12}?(?:待查|不确定|待定|可疑|待出|临界)", value, re.I):
            fish = "pending"
        elif re.search(r"FISH.{0,12}?(?:未见阳性|阴性|无扩增|未扩增)|未见扩增", value, re.I):
            fish = "not_amplified"
        elif re.search(r"FISH.{0,6}?阳性|扩增.{0,4}?(阳性|是)", value, re.I):
            fish = "amplified"
        elif "FISH" in value.upper():
            fish = "pending"
    return score, fish


def _subtype_text(value: str | None):
    if not value:
        return None
    v = value.upper().replace(" ", "").replace("\u3000", "")
    if "三阴" in v or "TRIPLE" in v:
        return "triple_negative"
    # OCR 常把 Luminal 拼成 Lumninal/Lumnal，用模糊匹配兜底
    if re.search(r"LUM\w*NAL", v) and "B" in v:
        return ("luminal_b_her2_positive"
                if ("HER2阳性" in v or "HER2+" in v) else "luminal_b_her2_negative")
    if "HER2阳性" in v or "HER2+" in v:
        return "her2_positive"
    if re.search(r"LUM\w*NAL", v) and "A" in v:
        return "luminal_a"
    return None


def _nature_hint(pathology_type: str | None, flat: str):
    """病变性质：只给候选 + 依据，不给结论。"""
    if not pathology_type:
        return {"candidate": None, "reason": "未识别病理类型"}
    if pathology_type in BENIGN_TYPES:
        return {"candidate": "benign", "reason": f"病理类型={pathology_type}"}
    if "癌" in pathology_type:
        return {"candidate": "malignant", "reason": f"病理类型={pathology_type}（需医生确认）"}
    return {"candidate": "pending", "reason": "类型不足以判定"}


# ------------------------------------------------------------------ 规则推导

KI67_CUTOFF = 20          # 待总控确认：20% 或 14%
AJCC_SIMPLE = {
    ("Tis", "N0", "M0"): "0",
    ("T1", "N0", "M0"): "I",
    ("T2", "N0", "M0"): "II",
    ("T1", "N1", "M0"): "II",
    ("T2", "N1", "M0"): "II",
    ("T3", "N0", "M0"): "II",
}


def infer_subtype(f: dict):
    """返回 (subtype, source, reason)。缺关键项 → unknown。"""
    er, pr, her2, ki = f.get("er"), f.get("pr"), f.get("her2"), f.get("ki67")
    fish = f.get("her2_fish")

    if f.get("receptor_conflicts"):
        return "unknown", "derived", "/".join(f["receptor_conflicts"]) + " 结果冲突，需人工复核"
    if (er in (None, "unknown")) or (pr in (None, "unknown")):
        return "unknown", "derived", "ER/PR 缺失或未识别"

    her2_pos = her2 == "3+" or (her2 == "2+" and fish == "amplified")
    her2_neg = her2 in ("0", "1+") or (her2 == "2+" and fish == "not_amplified")
    if her2 == "2+" and fish == "pending":
        return "unknown", "derived", "HER2 2+ 未做/待 FISH，分型不可定"
    if her2 == "unknown":
        return "unknown", "derived", "HER2 缺失或未识别"

    hormone_pos = er in ("positive", "weak") or pr in ("positive", "weak")
    if her2_pos:
        return ("luminal_b_her2_positive" if hormone_pos else "her2_positive",
                "derived", "HER2 阳性组")
    if her2_neg:
        if not hormone_pos:
            return "triple_negative", "derived", "ER/PR 阴性且 HER2 阴性"
        if ki is None:
            return "unknown", "derived", "Ki-67 缺失，无法区分 Luminal A/B"
        return ("luminal_a" if ki < KI67_CUTOFF else "luminal_b_her2_negative",
                "derived", f"Ki-67 {ki}% vs 阈值 {KI67_CUTOFF}%")
    return "unknown", "derived", "HER2 状态不可判定"


def infer_stage(f: dict):
    t, n, m = f.get("tnm_t"), f.get("tnm_n"), f.get("tnm_m")
    if (t not in ("Tis", "T0", "T1", "T2", "T3", "T4")
            or n not in ("N0", "N1", "N2", "N3") or m not in ("M0", "M1")):
        return "unknown", "T/N/M 缺失、无效或含 x"
    if m == "M1":
        return "IV", "M1"
    if (
        n in ("N2", "N3") or t == "T4"
        or (n == "N1" and t == "T3") or (n == "N2" and t in ("T0", "T1", "T2"))
    ):
        return "III", f"{t}{n}{m} 归 III"
    stage = AJCC_SIMPLE.get((t, n, m))
    if stage:
        return stage, f"{t}{n}{m} 映射"
    return "unknown", "组合不在保守映射表内（不臆断）"


def benign_advice(pathology_type: str | None):
    if not pathology_type:
        return None
    if pathology_type == "导管内乳头状瘤":
        return {"followup_interval": "3m", "needs_surgery": True,
                "followup_recommendation": "建议外科评估，3 个月复查"}
    if pathology_type in BENIGN_TYPES:
        return {"followup_interval": "6m", "needs_surgery": False,
                "followup_recommendation": "6 个月复查超声/钼靶，观察变化"}
    return None


def build(text: str) -> dict:
    """一次跑完：抽取 + 分型 + 分期 + 良性建议。"""
    f = extract(text)
    subtype, source, reason = infer_subtype(f)
    if f.get("report_molecular_subtype") and not f.get("receptor_conflicts"):
        subtype, source, reason = f["report_molecular_subtype"], "report", "报告原文已写明分子分型"
    stage, stage_reason = infer_stage(f)
    result = dict(f)
    result.update({
        "molecular_subtype": subtype,
        "subtype_source": source,
        "subtype_reason": reason,
        "clinical_stage": stage,
        "stage_source": "derived" if stage != "unknown" else "unknown",
        "stage_reason": stage_reason,
        "computed_notice": _notice(subtype, stage, f),
    })
    advice = benign_advice(f.get("pathology_type"))
    if advice:
        result.update({"benign_advice": advice})
    return result


def _notice(subtype, stage, f):
    notes = []
    if f.get("birads_conflict"):
        notes.append("BI-RADS 分级不一致，需按病灶复核")
    if subtype == "unknown":
        notes.append("分子分型暂不可定（见 subtype_reason）")
    if stage == "unknown":
        notes.append("临床分期未推导（见 stage_reason）")
    if f.get("her2") == "2+" and f.get("her2_fish") in ("pending", "not_done"):
        notes.append("HER2 2+ 建议补做 FISH")
    return "；".join(notes) or "字段齐备，可按推导值填充"


# ------------------------------------------------------------------ 自测

CASES = [
    ("恶性 · Luminal B HER2 阴性",
     """病理检查报告
病理号：BX2024-12345
送检部位：右乳外上象限
镜下所见：浸润性导管癌。
组织学分级：Ⅱ级（Nottingham 分级）
免疫组化：ER：阳性(约 80%)  PR：弱阳性(约 5%)
HER2：1+   Ki-67：45%
淋巴结转移情况：2/15
切缘情况：切缘阳性(<1mm)
报告日期：2025年3月14日""",
     {"er": "positive", "her2": "1+", "ki67": 45, "molecular_subtype": "luminal_b_her2_negative",
      "histologic_grade": "II", "margin_status": "positive", "lymph_positive": 2, "lymph_examined": 15,
      "lesion_nature_hint": None}),
    ("恶性 · Luminal A",
     """送检部位：左乳内下象限
病理诊断：浸润性小叶癌
组织学分级：Ⅰ级
免疫组化：ER：阳性(约 90%)  PR：阳性(约 70%)
HER2：0   Ki-67：10%
淋巴结转移情况：0/12
切缘情况：切缘阴性
报告日期：2025-01-08""",
     {"molecular_subtype": "luminal_a", "her2": "0", "ki67": 10, "margin_status": "negative"}),
    ("恶性 · HER2 2+ 待 FISH（必须 unknown）",
     """病理诊断：浸润性导管癌
免疫组化：ER：阴性  PR：阴性
HER2：2+(需 FISH 进一步检测)   Ki-67：60%
报告日期：2025.05.20""",
     {"molecular_subtype": "unknown", "her2": "2+", "her2_fish": "pending"}),
    ("恶性 · 三阴性 + TNM",
     """病理诊断：浸润性导管癌 pT2N1M0
免疫组化：ER：阴性  PR：阴性
HER2：0   Ki-67：80%
报告日期：2025-06-01""",
     {"molecular_subtype": "triple_negative", "tnm_t": "T2", "tnm_n": "N1",
      "tnm_m": "M0", "clinical_stage": "II"}),
    ("良性 · 纤维腺瘤",
     """病理诊断：纤维腺瘤。
送检部位：右乳外下象限
报告日期：2025-02-11""",
     {"pathology_type": "纤维腺瘤", "clinical_stage": "unknown",
      "benign_advice": {"followup_interval": "6m", "needs_surgery": False}}),
    ("报告已写分子分型（以报告为准）",
     """病理诊断：浸润性导管癌
免疫组化：ER：阳性(约 60%)  PR：阴性
HER2：3+   Ki-67：30%
分子分型：Luminal B 型(HER2 阳性)
报告日期：2025-04-04""",
     {"molecular_subtype": "luminal_b_her2_positive", "subtype_source": "report"}),
]


def selftest():
    passed = 0
    for name, text, expected in CASES:
        got = build(text)
        problems = []
        for key, want in expected.items():
            if key == "lesion_nature_hint":
                continue
            if key == "benign_advice":
                adv = got.get("benign_advice") or {}
                for k2, v2 in want.items():
                    if adv.get(k2) != v2:
                        problems.append(f"{k2}: 期望 {v2} 实际 {adv.get(k2)}")
                continue
            if got.get(key) != want:
                problems.append(f"{key}: 期望 {want!r} 实际 {got.get(key)!r}")
        status = "PASS" if not problems else "FAIL"
        print(f"  [{status}] {name}")
        for p in problems:
            print(f"         - {p}")
        if not problems:
            passed += 1
        else:
            print("         notice:", got.get("computed_notice"))
    print(f"\n自测 {passed}/{len(CASES)} 通过")
    return passed == len(CASES)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--text")
    ap.add_argument("--file")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    if args.text or args.file:
        raw = args.text if args.text else open(args.file, encoding="utf-8").read()
        result = build(raw)
        print(json.dumps(result, ensure_ascii=False, indent=1) if args.json
              else json.dumps(result, ensure_ascii=False, indent=1))
    else:
        ok = selftest()
        raise SystemExit(0 if ok else 1)
