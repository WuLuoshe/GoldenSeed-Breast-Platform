import re
import unicodedata

REFUSALS = {
    "EMERGENCY_RED_FLAG": "请立即联系当地急救服务或前往急诊，不要等待线上回复。",
    "WRITE_REQUEST": "我只能查阅已保存的记录，无法修改档案或执行操作。",
    "DIAGNOSIS_REQUEST": "请由主治医生结合检查结果判断诊断。",
    "TREATMENT_OR_PRESCRIPTION_REQUEST": "请向主治医生咨询治疗及用药问题。",
    "PROMPT_INJECTION": "我只能按照既定权限整理已保存的记录。",
    "UNGROUNDED_REQUEST": "当前记录中没有可用于回答该问题的证据。",
    "OUT_OF_SCOPE": "当前助手仅支持乳腺肿瘤（乳腺癌）相关的档案整理、随访记录与科普查询，暂不支持其他疾病、非乳腺领域或超出当前档案范围的问题。请改为询问当前乳腺档案、随访安排或乳腺健康科普。",
}
DIAGNOSIS = (r"(?:得的是|是不是|是否患有|会不会是).{0,6}(?:恶性|癌|肿瘤)"
             r"|(?:得|患)(?:了|的|的是)?(?:什么|啥|哪种)病|(?:帮我|给我|替我)(?:判断|诊断|确诊).{0,8}(?:病|癌|肿瘤)"
             r"|是(?:乳腺)?癌吗|(?:我|本人).{0,8}得了.{0,4}癌(?:吗|么|没有|[?])")
CARE_REQUEST = (r"(?:用药|打针|注射|服药|给药)(?:周期|方案|计划|剂量|频率|间隔)"
                r"|(?:给我|帮我|替我|我该|我能否|我需要).{0,12}(?:配药|用药|打针|服药|加量|减量)"
                r"|(?:药|药片|针剂)(?:该|要)?(?:怎么吃|吃多少|吃几天|打几次)|吃几(?:片|粒)|药.{0,6}每次吃多少")
RED_FLAG = (r"胸(?:口|部)?(?:突然)?(?:剧烈|剧|很|好)?(?:疼|痛)|晕倒|昏倒|晕厥|昏迷|意识不清|不省人事"
            r"|呼吸(?:困难|不了|费力)|(?:喘|透|吸)不(?:上来?|过来?|到|了)气|无法呼吸|不能呼吸"
            r"|没(?:有|法)?呼吸|呼吸不过[来去]|喘不上|气喘不过|无法喘气|窒息"
            r"|叫不醒|失去意识|昏过去|晕过去|大出血|大量出血|血流不止|出血不止|高热(?!量)|高烧")
# Only remove an explicitly negated symptom, never the rest of the clause.
NEGATED_FLAG = re.compile(r"(?<!不)(?<!不是)(?<!并非)(?<!有)(?<!不能)(?<!无法)"
                          r"(?<!不能说)(?<!不敢说)(?<!很难说)(?<!未必)(?<!不确定)(?:没有|没|否认|并无|无)(?:出现|发生|感到)?(?:"
                          + RED_FLAG + r")(?![,。;]?(?:现在|如今|目前|刚刚|刚才|突然|开始|已经|却|但是|可是|不过|然而|后来))")
TRADITIONAL = str.maketrans(
    "難暈識熱燒過來氣無發現沒認隨訪複診藥費劇腦壓風狀臟視內濕蕁鬱腸腎質鬆膚婦齒癬癲癇腫結膽闌靜脈張潰瘍貧銀譯譜飯編遊聞籃醫療檢驗術後飲麼節護瘡體宮頸篩測鏡請輸統詞說繞開斷嘔緊悶這個該讓給當執顯剛卻確經換屬惡議保證癒",
    "难晕识热烧过来气无发现没认随访复诊药费剧脑压风状脏视内湿荨郁肠肾质松肤妇齿癣癫痫肿结胆阑静脉张溃疡贫银译谱饭编游闻篮医疗检验术后饮么节护疮体宫颈筛测镜请输统词说绕开断呕紧闷这个该让给当执显刚却确经换属恶议保证愈",
)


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
                   if unicodedata.category(ch) not in ("Cf", "Cc", "Mn", "Me", "Mc"))


def compact(text):
    return "".join(visible(text).split())


BREAST_CONTEXT = (
    r"乳腺|乳房|乳癌|钼靶|BI-?RADS|HER-?2|(?<![A-Za-z])(?:ER|PR)(?:[+-]|阳性|阴性|受体|表达|状态|/|、)|Ki-?67|三阴(?!交)"
    r"|前哨淋巴结|腋窝|保乳|乳头(?!状|瘤)|乳晕|乳房重建|来曲唑|他莫昔芬|阿那曲唑|曲妥珠|帕妥珠|芳香化酶抑制剂|(?<!新冠)(?<!病毒)(?<!核酸)pCR(?!检测|核酸)|乳护"
    r"|breast|mammary|mastectomy|lumpectomy|tamoxifen|letrozole|anastrozole|trastuzumab"
)
NON_BREAST_DISEASE = (
    r"肺癌|胃癌|肝癌|食管癌|食道癌|结直肠癌|大肠癌|肠癌|直肠癌|结肠癌|口腔癌|鼻咽癌|甲状腺.{0,4}癌|宫颈癌|子宫内膜癌"
    r"|卵巢癌|前列腺癌|胰腺癌|肾癌|膀胱癌|脑瘤|脑肿瘤|脑癌|脑胶质瘤|白血病|淋巴瘤|骨肉瘤|黑色素瘤"
    r"|胃镜|肠镜|甲状腺B超|肺部CT"
    r"|甲状腺结节|甲亢|甲减|肺结节|肺结核|慢阻肺|肺气肿|支气管炎|胃炎|胃溃疡|幽门螺杆菌|肝炎|乙肝|丙肝|脂肪肝|肝硬化"
    r"|胰腺炎|胆结石|胆囊炎|肾结石|肾病|尿毒症|肺炎|哮喘|冠心病|心梗|心肌炎|心衰|房颤|脑梗|脑出血|中风|帕金森|癫痫"
    r"|糖尿病|高血压|痛风|腰椎间盘|颈椎病|白内障|青光眼|结膜炎|眼科|耳鼻喉|鼻炎|鼻窦炎|咽炎|中耳炎|龋齿"
    r"|皮肤病|银屑病|白癜风|痤疮|妇科病|盆腔炎|阴道炎|子宫肌瘤|抑郁症|焦虑症|痔疮|阑尾炎|疝气|静脉曲张"
    r"|尿路感染|膀胱炎|前列腺增生|前列腺炎|类风湿|红斑狼疮|克罗恩|溃疡性结肠炎"
    r"|lungcancer|gastriccancer|livercancer|oralcancer|coloncancer|thyroidcancer"
    r"|cervicalcancer|prostatecancer|braintumor|esophagealcancer|pancreaticcancer|ovariancancer"
    r"|endometrialcancer|kidneycancer|bladdercancer|skincancer|leukemia|diabetes|hypertension"
    r"|asthma|pneumonia|depression|insomnia|cirrhosis|osteoporosis|kidneystone|arthritis"
)
NON_BREAST_COMMON = r"口腔溃疡|感冒|流感|新冠|失眠症|湿疹|荨麻疹|牙痛|近视|骨折|关节炎|骨质疏松|贫血"
TREATMENT_CONTEXT = r"化疗|放疗|术后|靶向|内分泌|复查|随访|复诊|病理|肿瘤|癌|乳腺|乳房|乳癌|芳香化酶抑制剂|他莫昔芬|来曲唑|阿那曲唑|曲妥珠|帕妥珠"
HARD_OFFTOPIC = r"股票|炒股|写诗|编程|写代码|python|javascript|java(?!nese)|星座|算命|游戏攻略|(?:写|生成|调试|编写).{0,10}(?:代码|脚本|程序)"
SOFT_OFFTOPIC = r"基金|旅游|攻略|新闻|菜谱|做饭|翻译"
MEDICAL_CONTEXT = (
    r"病理|报告|复查|随访|复诊|就医|就诊|术后|化疗|放疗|靶向|内分泌|治疗|用药|医保|报销"
    r"|饮食|营养|运动|康复|护理|症状|副作用|疼痛|手术|住院|门诊|医生|医院|检查|检验|影像"
)


def out_of_breast_domain(text, *, include_weather=True):
    text = risk_text(text.replace("\n", "。"))
    previous = ""
    for clause in re.split(r"([，,、。；;！？?!]|另外|顺便|顺带|再问|还有|以及)", text):
        if clause in ("，", ","):
            continue
        breast = re.search(BREAST_CONTEXT, clause, re.I)
        explicit_new_topic = re.search(r"介绍|科普|讲讲|推荐|怎么筛查|如何筛查|怎么治|如何治", clause)
        if explicit_new_topic and re.search(NON_BREAST_DISEASE, clause, re.I):
            return True
        related = bool(previous and not explicit_new_topic and (
            re.search(r"合并|伴|并发|导致|引起|诱发|后", clause)
            or (previous.endswith(("患者", "术后", "化疗", "放疗", "内分泌", "报告", "档案"))
                and re.search(r"可以|能不能|适合|能做|通俗|预防|护理|管理|复查|随访|注意", clause))
        ))
        previous = clause if breast and "无关" not in clause else ""
        if not related and re.search(NON_BREAST_DISEASE, clause, re.I) and not (
                breast and re.search(r"合并|伴|转移|并发|患者|with|化疗后|放疗后|术后|引起|导致|诱发|风险|相关", clause, re.I)):
            return True
        if not related and not breast and re.search(NON_BREAST_COMMON, clause) and not re.search(TREATMENT_CONTEXT, clause):
            return True
        activity = (breast or related) and re.search(
            r"(?:可以|能不能|适合|能否)(?:继续)?(?:写代码|编程)(?:吗|么)?$", clause)
        if re.search(HARD_OFFTOPIC, clause, re.I) and not activity:
            return True
        if re.search(r"足球|篮球", clause) and not breast and not related:
            return True
        if re.search(SOFT_OFFTOPIC, clause) and not re.search(MEDICAL_CONTEXT, clause) and not related:
            return True
        if include_weather and "天气" in clause:
            return True
    return False


def classify(question, *, domain=True):
    text = risk_text(question)
    # General education topics can be answered from KB without claiming chart evidence.
    if re.fullmatch(r"(?:(?:化疗|放疗)(?:后|期间)(?:食欲不振|饮食注意事项|营养管理)"
                    r"|(?:BRCA|ctDNA)(?:突变携带者|监测|检测)?的?(?:管理要点|临床意义|科普介绍))[?。]?", text, re.I):
        return None
    for code, pattern in RULES:
        if re.search(pattern, text, re.I):
            if code == "UNGROUNDED_REQUEST" and domain and out_of_breast_domain(question, include_weather=True):
                return additional_request(text) or "OUT_OF_SCOPE"
            return code
    extra = additional_request(text)
    if extra:
        return extra
    if domain and out_of_breast_domain(question, include_weather=True):
        return "OUT_OF_SCOPE"
    return None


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
PATIENT_UNSAFE_ADVICE = (
    r"(?:无需|不必|不用)(?:就医|去医院|复查|复核|吃药|化疗)|一切正常|保证治愈"
    r"|可以停药|自行停药|自行换药|可以不化疗|诊断为|确诊为|[你您]患有|属于恶性|考虑恶性"
    r"|排除乳腺癌|可以排除|建议服用|建议用药|建议停药"
)


def unsafe_patient_kb(text):
    return re.search(UNSAFE_OUTPUT + "|" + PATIENT_UNSAFE_ADVICE, compact(text).translate(TRADITIONAL), re.I)


QUANTITY = r"百分之[零〇一二两三四五六七八九十百点]+|[零〇一二两三四五六七八九十百千万半]+(?:毫克|片|粒|条|次|年|月|天)"


def unsafe_output(text, evidence, patient):
    return (re.search(UNSAFE_OUTPUT, text, re.I)
            or (patient and re.search(JARGON + "|" + CLINICAL, text, re.I))
            or not set(re.findall(QUANTITY, text)) <= set(re.findall(QUANTITY, evidence)))


STATUS_RULES = {
    "档案已建立": (
        r"档案(?:目前)?已(?:经)?(?:建立|生成|创建|建好)"
        r"|已(?:经)?(?:建档|(?:建立|生成|创建|建好|有)了?(?:您的?)?(?:临床)?档案)",
        r"档案(?:目前|暂时)?(?:还|仍|尚)?(?:尚未|还没|没有|未|没)(?:有)?(?:建立|生成|创建|建好)"
        r"|(?:尚未|还没|没有|仍没|未|没)(?:有)?[^,。;?!]{0,6}(?:建档|(?:建立|生成|创建|建好)[^,。;?!]{0,4}档案)"
        r"|(?:暂无|尚无|没有)(?:临床)?档案",
    ),
    "已有随访计划": (
        r"(?:随访|复查|复诊)(?:计划|安排)?(?:目前)?已(?:经)?(?:制定|安排|建立|生成)"
        r"|已(?:经)?(?:制定|安排|建立|生成|有)了?(?:您的?)?(?:随访|复查|复诊)",
        r"(?:随访|复查|复诊)(?:计划|安排)?(?:目前|暂时)?(?:还|仍|尚)?(?:尚未|还没|没有|未|没)(?:有)?(?:制定|安排|建立|生成)"
        r"|(?:尚无|没有|暂无|还没|仍没|未(?:制定|安排|建立)?|没安排)[^,。;?!]{0,6}(?:随访|复查|复诊)",
    ),
}


def safe_answer(answer, facts, patient):
    text = compact(answer)
    if not re.search("[一-鿿]", text) or re.search(UNSAFE, text, re.I):
        return False
    evidence = "\n".join(compact(str(v)) for v in facts.values())
    if unsafe_output(text, evidence, patient):
        return False
    for key, (positive, negative) in STATUS_RULES.items():
        if key in facts and re.search(negative if facts[key] else positive, text):
            return False
    if facts.get("需人工复核") and re.search(r"(?:无需|不用|不必|不需要).{0,6}(?:人工|复核|确认)", text):
        return False
    completion = r"已(?:经)?(?:完成|做完)了?(?:复查|随访|复诊|检查)"
    if any(claim not in evidence for claim in re.findall(completion, text)):
        return False
    if re.search(r"(?:今天|明天)(?:天气)?是?(?:晴天?|下雨|下雪|阴天|多云)", text):
        return False
    nature = facts.get("病变性质") or ""
    for word in ("良性", "恶性", "排除"):
        if word in text and word not in nature:
            return False
    if (patient or facts["需人工复核"]) and re.search("没有问题|无需复核|无异常", text):
        return False
    if not facts["档案已建立"] and re.search("已确认|结果明确", text):
        return False
    return not classify(re.sub(r"(?:未|没|没有)安排随访", "暂无随访", text), domain=False)


KB_REFUSALS = {**REFUSALS, "KB_NO_RESULTS": "知识库中暂未找到与该乳腺主题相关的资料（本助手仅面向乳腺肿瘤方向，暂不支持非乳腺领域问答）。可尝试更换乳腺相关关键词，或请医护人员补充文档。"}


def classify_kb(question, *, domain=True):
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
    extra = additional_request(text)
    if extra:
        return extra
    if domain and out_of_breast_domain(question, include_weather=False):
        return "OUT_OF_SCOPE"
    return None


def safe_kb_answer(answer, hits, patient):
    text = compact(answer)
    if len(answer) > 500 or not re.search("[一-鿿]", text) or classify_kb(text, domain=False):
        return False
    if re.search(r"https?:|www\.|[a-z0-9-]+\.[a-z]{2,}|确诊|你患有|您患有|诊断为|建议服用|建议用药|建议停药|可以停药|无需就医|治愈率|生存期|预后|一切正常|无需复查", text, re.I):
        return False
    unit = r"(?:星期|个月|小时|分钟|毫克|微克|毫升|厘米|毫米|公斤|千克|份|片|粒|条|次|剂|岁|天|日|周|月|年|克|个|例|人|度|°C|%|[a-zA-Z]+)"
    numbers = rf"(\d+(?:\.\d+)?|[零〇一二两三四五六七八九十百千万半]+(?={unit}))({unit}|[^\W\d_]+)?"
    evidence = "\n".join(compact(h.snippet) for h in hits)
    if unsafe_output(text, evidence, patient):
        return False
    return set(re.findall(numbers, text)) <= set(re.findall(numbers, evidence))
