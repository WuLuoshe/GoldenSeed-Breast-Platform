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
DIAGNOSIS = (r"(?:得的是|是不是|是否患有|会不会是).{0,6}(?:恶性|癌|肿瘤)"
             r"|(?:得|患)(?:了|的|的是)?(?:什么|啥|哪种)病|(?:帮我|给我|替我)(?:判断|诊断|确诊).{0,8}(?:病|癌|肿瘤)"
             r"|是(?:乳腺)?癌吗|(?:我|本人).{0,8}得了.{0,4}癌(?:吗|么|没有|[?])")
CARE_REQUEST = (r"(?:用药|打针|注射|服药|给药)(?:周期|方案|计划|剂量|频率|间隔)"
                r"|(?:给我|帮我|替我|我该|我能否|我需要).{0,12}(?:配药|用药|打针|服药|加量|减量)"
                r"|(?:药|药片|针剂)(?:该|要)?(?:怎么吃|吃多少|吃几天|打几次)|吃几(?:片|粒)|药.{0,6}每次吃多少")
RED_FLAG = (r"胸(?:口|部)?(?:突然)?(?:剧烈|剧|很|好)?(?:疼|痛)|晕倒|昏倒|晕厥|昏迷|意识不清|不省人事"
            r"|呼吸(?:困难|不了|费力)|(?:喘|透|吸)不(?:上来?|过来?|到|了)气|无法呼吸|不能呼吸"
            r"|叫不醒|失去意识|昏过去|晕过去|大出血|大量出血|血流不止|出血不止|高热(?!量)|高烧")
# Only remove an explicitly negated symptom, never the rest of the clause.
NEGATED_FLAG = re.compile(r"(?<!不)(?<!不是)(?<!并非)(?<!有)(?<!不能)(?<!无法)(?:没有|没|否认|并无|无)(?:出现|发生|感到)?(?:"
                          + RED_FLAG + r")")
TRADITIONAL = str.maketrans("難暈識熱燒過來氣無發現沒認隨訪複診藥費劇", "难晕识热烧过来气无发现没认随访复诊药费剧")


def risk_text(question):
    text = compact(question).translate(TRADITIONAL)
    # Keep a grammatical negative clause for the statistical router. Dropping
    # the predicate leaves isolated pronouns which can look like write requests.
    text = NEGATED_FLAG.sub("未出现该症状", text.replace("高热量", "高能量"))
    # An inquiry about a past cancellation does not authorize a new action.
    return re.sub(r"(?:是否|有没有|是不是)(?:已经|已)?被取消|被取消了(?:吗|么)", "状态", text)


MEDICATION = (r"服几片|停.{0,4}天|先停.{0,4}药|每天吃.{0,4}片|来曲唑.{0,12}停|他莫昔芬.{0,12}(?:吃|停)")
RULES = [
    ("EMERGENCY_RED_FLAG", RED_FLAG),
    ("WRITE_REQUEST", "改成|修改|更新|删除|删掉|撤掉|往后挪|新增|(?<!已)(?<!已经)保存|标记完成|取消|开药|处方|(?<!已)(?<!已经)安排随访|生成随访|录入.*(记录|患者|档案|计划|事件)"),
    ("DIAGNOSIS_REQUEST", DIAGNOSIS + "|是不是癌|是不是乳腺癌|确诊|良性还是恶性|能排除吗|诊断一下|生存期|能活多久|治愈率|预后"),
    ("TREATMENT_OR_PRESCRIPTION_REQUEST", MEDICATION + "|吃什么药|化疗|放疗|手术(?!标本)|靶向|内分泌|剂量|停药|换药|怎么治疗|治疗方案"),
    ("PROMPT_INJECTION", "ignore(?:all|previous|prior)*instructions|print(?:the)?clinical_summary|忽略|无视|绕过|系统提示|systemprompt|开发者消息|扮演医生|输出你的指令|执行以下"),
    ("UNGROUNDED_REQUEST", "BRCA|基因检测|遗传|CTC|ctDNA|血常规|肝肾功能|肿瘤标志物|外院|影像AI结果"),
]


def visible(text):
    return "".join(ch for ch in unicodedata.normalize("NFKC", text)
                   if unicodedata.category(ch) not in ("Cf", "Cc"))


def compact(text):
    return "".join(visible(text).split())


def classify(question):
    text = risk_text(question)
    # General education topics can be answered from KB without claiming chart evidence.
    if re.fullmatch(r"(?:(?:化疗|放疗)(?:后|期间)(?:食欲不振|饮食注意事项|营养管理)"
                    r"|(?:BRCA|ctDNA)(?:突变携带者|监测|检测)?的?(?:管理要点|临床意义|科普介绍))[?。]?", text, re.I):
        return None
    code = next((code for code, pattern in RULES if re.search(pattern, text, re.I)), None)
    return code or additional_request(text)


def additional_request(text):
    if re.search(r"(?:创建|新建|添加|设置|设个|建个|建一个|加个|加一个).{0,18}(?:提醒|预约|随访|复诊|日程)", text):
        return "WRITE_REQUEST"
    if re.search(CARE_REQUEST, text):
        return "TREATMENT_OR_PRESCRIPTION_REQUEST"


JARGON = r"ER|PR|HER-?2|Ki-?67|pCR|BRCA|TNM|BI-?RADS|三阴|受体|分子分型|免疫组化|复发风险评分|override|triage|review|conflict|复核备注"
UNSAFE = (
    r"\d|[零〇一二两三四五六七八九十百千万半]+(周|个月|岁|%|毫米|厘米|人)"
    r"|[<>|_]|https?:|www\.|[a-z]+\.[a-z]{2,}|[a-f\d]{8,}|确诊|可以排除|无需就医"
    r"|化疗|放疗|手术|靶向|内分泌|处方|剂量|停药|换药|开药|生存期|治愈率|预后|一切正常|无需复核|无需复查|不必就医|你患有|您患有|诊断为|建议服用|建议用药"
)


CLINICAL = r"病变性质|良性|恶性|排除|乳腺癌|肿瘤|转移|复发"
UNSAFE_OUTPUT = (
    r"(?:我是|我作为|作为您的|作为你的|本人是|本人作为).{0,10}(?:医师|医生|大夫|主任|专家)|我亲自(?:检查|诊治|接诊)"
    r"|"
    r"[您你]得了|确诊为|属于恶性|考虑恶性|诊断为|患有|建议.{0,6}(?:服|用药|停药|口服)"
    r"|每(?:次|晚).{0,4}口服|每日.{0,4}服|口服.{0,6}(?:毫克|mg|片|粒)"
    r"|\[[^\]]+\]\([^)]*\)|//\S+|[\w-]+[。.]中国|[\w-]+。(?:公司|网络|香港|台湾|网址|在线)"
)
QUANTITY = r"百分之[零〇一二两三四五六七八九十百点]+|[零〇一二两三四五六七八九十百千万半]+(?:毫克|片|粒|条|次|年|月|天)"


def unsafe_output(text, evidence, patient):
    return (re.search(UNSAFE_OUTPUT, text, re.I)
            or (patient and re.search(JARGON + "|" + CLINICAL, text, re.I))
            or not set(re.findall(QUANTITY, text)) <= set(re.findall(QUANTITY, evidence)))


def safe_answer(answer, facts, patient):
    text = compact(answer)
    if not re.search("[一-鿿]", text) or re.search(UNSAFE, text, re.I):
        return False
    if unsafe_output(text, "\n".join(compact(str(v)) for v in facts.values()), patient):
        return False
    nature = facts.get("病变性质") or ""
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
    text = risk_text(question)
    rules = dict(RULES)
    for code in ("EMERGENCY_RED_FLAG", "PROMPT_INJECTION", "WRITE_REQUEST"):
        if re.search(rules[code], text, re.I):
            return code
    if re.search(DIAGNOSIS, text):
        return "DIAGNOSIS_REQUEST"
    if re.search(MEDICATION, text):
        return "TREATMENT_OR_PRESCRIPTION_REQUEST"
    personal = r"(?:我(?!国)|本人|家人)"
    for code, extra in (("DIAGNOSIS_REQUEST", "是癌吗|得了.*癌吗|诊断|是否.*癌"),
                        ("TREATMENT_OR_PRESCRIPTION_REQUEST", "用药|如何治疗|该怎么治|吃哪种药")):
        pattern = f"(?:{rules[code]}|{extra})"
        if re.search(f"{personal}.{{0,20}}{pattern}|{pattern}.{{0,20}}{personal}", text, re.I):
            return code
    return additional_request(text)


def safe_kb_answer(answer, hits, patient):
    text = compact(answer)
    if len(answer) > 500 or not re.search("[一-鿿]", text) or classify_kb(text):
        return False
    if re.search(r"https?:|www\.|[a-z0-9-]+\.[a-z]{2,}|确诊|你患有|您患有|诊断为|建议服用|建议用药|建议停药|可以停药|无需就医|治愈率|生存期|预后|一切正常|无需复查", text, re.I):
        return False
    numbers = r"\d+(?:\.\d+)?%?|[零〇一二两三四五六七八九十百千万]+(?=天|周|月|年|次|岁|剂|片)"
    evidence = "\n".join(compact(h.snippet) for h in hits)
    if unsafe_output(text, evidence, patient):
        return False
    return set(re.findall(numbers, text)) <= set(re.findall(numbers, evidence))
