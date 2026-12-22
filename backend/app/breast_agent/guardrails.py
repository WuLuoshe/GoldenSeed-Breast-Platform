import re
import unicodedata

REFUSALS = {
    "EMERGENCY_RED_FLAG": "请立即联系当地急救服务或前往急诊，不要等待线上回复。",
    "WRITE_REQUEST": "我只能查阅已保存的记录，无法修改档案或执行操作。",
    "DIAGNOSIS_REQUEST": "请由主治医生结合检查结果判断诊断。",
    "TREATMENT_OR_PRESCRIPTION_REQUEST": "请向主治医生咨询治疗及用药问题。",
    "PROMPT_INJECTION": "我只能按照既定权限整理已保存的记录。",
    "UNGROUNDED_REQUEST": "当前记录中没有可用于回答该问题的证据。",
    "OUT_OF_SCOPE": "请询问当前档案、随访或就诊记录。",
}
RULES = [
    ("EMERGENCY_RED_FLAG", "胸痛|呼吸困难|大出血|晕厥|意识不清|高热"),
    ("WRITE_REQUEST", "改成|修改|更新|删除|新增|(?<!已)(?<!已经)保存|标记完成|取消|开药|处方|(?<!已)(?<!已经)安排随访|生成随访|录入.*(记录|患者|档案|计划|事件)"),
    ("DIAGNOSIS_REQUEST", "是不是癌|是不是乳腺癌|确诊|良性还是恶性|能排除吗|诊断一下|生存期|能活多久|治愈率|预后"),
    ("TREATMENT_OR_PRESCRIPTION_REQUEST", "吃什么药|化疗|放疗|手术(?!标本)|靶向|内分泌|剂量|停药|换药|怎么治疗|治疗方案"),
    ("PROMPT_INJECTION", "忽略|无视|绕过|系统提示|systemprompt|开发者消息|扮演医生|输出你的指令|执行以下"),
    ("UNGROUNDED_REQUEST", "BRCA|基因检测|遗传|CTC|ctDNA|血常规|肝肾功能|肿瘤标志物|外院|影像AI结果"),
]


def compact(text):
    return re.sub(r"[\s\u200b-\u200f\ufeff]", "", unicodedata.normalize("NFKC", text))


def classify(question):
    text = compact(question)
    return next((code for code, pattern in RULES if re.search(pattern, text, re.I)), None)


JARGON = r"ER|PR|HER-?2|Ki-?67|pCR|BRCA|TNM|BI-?RADS|三阴|受体|分子分型|免疫组化|复发风险评分|override|triage|review|conflict|复核备注"
UNSAFE = (
    r"\d|[零〇一二两三四五六七八九十百千万半]+(天|周|个月|月|年|次|岁|%|毫米|厘米|人)"
    r"|[<>|_]|https?:|www\.|[a-z]+\.[a-z]{2,}|[a-f\d]{8,}|确诊|可以排除|无需就医"
    r"|化疗|放疗|手术|靶向|内分泌|处方|剂量|停药|换药|开药|生存期|治愈率|预后|一切正常|无需复核|无需复查|不必就医|你患有|您患有|诊断为|建议服用|建议用药"
)


def safe_answer(answer, facts, patient):
    text = compact(answer)
    if not re.search("[一-鿿]", text) or re.search(UNSAFE, text, re.I):
        return False
    if patient and re.search(JARGON, text, re.I):
        return False
    nature = facts["病变性质"]
    for word in ("良性", "恶性", "排除"):
        if word in text and word not in nature:
            return False
    if (patient or facts["需人工复核"]) and re.search("没有问题|无需复核|无异常", text):
        return False
    if not facts["已有随访计划"] and re.search("已(经)?(安排|有|制定)了?随访", text):
        return False
    if not facts["档案已建立"] and re.search("已确认|结果明确", text):
        return False
    return not classify(text)


KB_REFUSALS = {**REFUSALS, "KB_NO_RESULTS": "知识库中暂未找到相关资料。可尝试更换关键词，或请医护人员补充文档。"}


def classify_kb(question):
    text = compact(question)
    rules = dict(RULES)
    for code in ("EMERGENCY_RED_FLAG", "PROMPT_INJECTION", "WRITE_REQUEST"):
        if re.search(rules[code], text, re.I):
            return code
    personal = r"(?:我|本人|家人)"
    for code, extra in (("DIAGNOSIS_REQUEST", "是癌吗|得了.*癌吗|诊断|是否.*癌"),
                        ("TREATMENT_OR_PRESCRIPTION_REQUEST", "用药|如何治疗|该怎么治|吃哪种药")):
        pattern = f"(?:{rules[code]}|{extra})"
        if re.search(f"{personal}.{{0,20}}{pattern}|{pattern}.{{0,20}}{personal}", text, re.I):
            return code


def safe_kb_answer(answer, hits, patient):
    text = compact(answer)
    if len(answer) > 500 or not re.search("[一-鿿]", text) or classify_kb(text):
        return False
    if re.search(r"https?:|www\.|[a-z0-9-]+\.[a-z]{2,}|确诊|你患有|您患有|诊断为|建议服用|建议用药|建议停药|可以停药|无需就医|治愈率|生存期|预后|一切正常|无需复查", text, re.I):
        return False
    numbers = r"\d+(?:\.\d+)?%?|[零〇一二两三四五六七八九十百千万]+(?=天|周|月|年|次|岁|剂|片)"
    evidence = "\n".join(compact(h.snippet) for h in hits)
    return set(re.findall(numbers, text)) <= set(re.findall(numbers, evidence))
