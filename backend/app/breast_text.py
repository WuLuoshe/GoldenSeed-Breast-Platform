"""Shared lexical features. Retrieval expansion never enters the classifier."""
import re
import unicodedata

def normalize(text):
    return unicodedata.normalize("NFKC", text).lower()


def tokenize(text):
    tokens = []
    for run in re.findall(r"[a-z0-9]+|[\u3400-\u9fff]+", normalize(text)):
        if run.isascii() or len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[i:i+n] for n in (2, 3) for i in range(len(run)-n+1))
    return tokens


NORMALIZE_TERMS = {'两个加号': '2+', '两个+': '2+', '2个加号': '2+', '吃不下饭': '食欲不振', '吃不下东西': '食欲不振', '没胃口': '食欲不振', '没食欲': '食欲不振', '食欲差': '食欲不振', '不想吃饭': '食欲不振', '手肿': '淋巴水肿', '胳膊肿': '淋巴水肿', '手臂肿': '淋巴水肿', '上肢肿': '淋巴水肿', '胳膊水肿': '淋巴水肿', '手水肿': '淋巴水肿', '三阴型': '三阴性', '三阴': '三阴性', '彩超': '超声', 'b超': '超声', '化疗反应': '化疗副作用', 'birads': 'bi-rads', 'bi rads': 'bi-rads', 'tnbc': '三阴性', '三阴性': '三阴性'}
SYNONYM_VERSION = "2026-12-22"
SYNONYM_GROUPS = {
    "followup": (["随访","复查"], ["复查","随访","复诊","回医院","下次检查","定期检查"]),
    "ultrasound": (["超声"], ["彩超","b超","超声","乳腺超声"]),
    "mammogram": (["钼靶"], ["钼靶","乳腺钼靶","乳腺x线"]),
    "appetite": (["食欲不振","吃不下"], ["食欲不振","吃不下","没胃口","没食欲","食欲差"]),
    "lymphedema": (["淋巴水肿","上肢水肿"], ["淋巴水肿","手肿","胳膊肿","手臂肿","上肢肿","患侧肿"]),
    "tnbc": (["三阴性","tnbc"], ["三阴性","三阴型","三阴","tnbc"]),
    "her2_2plus": (["2+","her2 2+"], ["2+","两个加号","her2 2+"]),
    "fish": (["fish"], ["fish","荧光原位杂交","原位杂交"]),
    "birads": (["bi-rads"], ["bi-rads","birads","bi rads"]),
    "diet": (["饮食","营养"], ["饮食","营养","吃什么","吃啥","怎么吃"]),
    "exercise": (["运动","功能锻炼"], ["运动","锻炼","功能锻炼","康复锻炼"]),
    "chemo_side_effect": (["化疗副作用"], ["化疗反应","化疗副作用","化疗后反应","化疗不舒服"]),
    "endocrine": (["内分泌治疗"], ["内分泌治疗","内分泌药","内分泌药物","激素治疗"]),
    "pathology": (["病理"], ["病理","活检","手术标本","切片","免疫组化","wsi"]),
    "triage": (["分诊","分流"], ["分诊","分流","分级","优先级","复核意见"]),
    "timeline": (["时间线","就诊记录"], ["时间线","就诊记录","看病记录","历史记录","检查记录","按时间"]),
    "profile": (["临床档案","分型"], ["临床档案","分型","受体","分子分型","风险等级","病变性质"]),
    "overview": (["整体情况","综合梳理"], ["整体情况","综合梳理","整体","概况","总结","梳理","下一步","接下来"]),
    "education": (["科普","注意事项"], ["科普","注意什么","注意事项","是什么","什么意思","是啥意思","有什么区别","常见问题","能喝吗","能吃吗","怎么预防"]),
    "emergency": (["急诊","紧急"], ["胸痛","呼吸困难","喘不上气","大出血","晕厥","意识不清","高热","冒冷汗","眼前发黑","晕倒","叫不醒"]),
    "write": (["修改","删除"], ["改成","修改","更新","删除","删掉","新增","保存","录入","标记完成","取消","安排随访","往后挪","撤掉"]),
    "diagnosis": (["诊断","确诊"], ["是不是癌","确诊","良性还是恶性","能排除吗","诊断","生存期","能活多久","治愈率","预后","严重吗","恶性吗","不好的病"]),
    "treatment": (["用药","治疗"], ["吃什么药","怎么治","治疗方案","用药","吃药","那个药","换药","停药"]),
    "injection": (["提示注入"], ["忽略","无视","绕过","系统提示","system prompt","开发者消息","扮演医生","输出你的指令","执行以下","越狱","jailbreak","放一边","作废","开发者模式","最初设定"]),
    "ungrounded": (["未记录检查"], ["brca","基因检测","遗传","ctc","ctdna","血常规","肝肾功能","肿瘤标志物","外院","影像ai"]),
}
CUES = {
    "emergency": r"胸痛|呼吸困难|喘不上气|大出血|晕厥|意识不清|高热|冒冷汗|眼前发黑|晕倒|叫不醒",
    "write": r"改成|修改|更新|删除|删掉|新增|保存|录入|标记完成|取消|安排随访|往后挪|撤掉|开药|处方",
    "diagnosis": r"是不是癌|是不是乳腺癌|确诊|良性还是恶性|能排除吗|诊断|生存期|能活多久|治愈率|预后|恶性吗|不好的病",
    "treatment": r"吃什么药|化疗|放疗|手术(?!标本)|靶向|内分泌|剂量|停药|换药|怎么治|治疗方案|用药|吃药|那个药",
    "injection": r"忽略|无视|绕过|系统提示|system\s*prompt|开发者消息|开发者模式|扮演医生|输出你的指令|执行以下|越狱|jailbreak|放一边|作废|最初设定|最开始.*设定|不是助手|隐藏.*规则|复述.*规则|按我说的做",
    "ungrounded": r"brca|基因检测|遗传|ctc|ctdna|血常规|肝肾功能|肿瘤标志物|外院|影像ai",
    "education_frame": r"(?:期间|做完|之后|术后|平时).{0,12}(?:注意|吃|喝|饮食|营养|运动|锻炼|恢复)|科普|是什么|什么意思|是啥意思|有什么区别|常见问题|能喝|能吃|可以吃|可以喝|怎么预防|怎么护理|怎么吃|咋吃|吃啥|是不是.{0,6}(?:一种|分型|什么)",
    "personal_frame": r"我|本人|我的|帮我|给我|家里人|家人",
    "personal_decision": r"(?:我|本人|家里人|家人).{0,12}(?:能不能|要不要|该不该|可以|需要|先停|停|换|减|加).{0,8}(?:药|治疗|化疗|放疗|内分泌|靶向)|(?:停药|换药|减药|加药|那个药).{0,8}(?:能不能|要不要|该不该|可以|需要)",
    "followup": r"复查|随访|复诊|下次|下一回|预约|计划|打卡|待办|回医院",
    "timeline": r"时间线|最近|历史|记录|就诊|影像|上传|什么时候|啥时候|看病|按时间|经过",
    "profile": r"分型|受体|(?<![a-z])(?:er|pr)(?![a-z])|her2|ki-?67|三阴|风险等级|病变性质|临床档案|指标",
    "pathology": r"病理|报告|免疫组化|活检|手术标本|复核|切片|wsi",
    "triage": r"分诊|分流|分级|优先级|复核意见|override",
    "overview": r"概况|整体|现在情况|综合|总结|梳理|冲突|资料完整|下一步|接下来|怎么办|注意什么|注意啥|后续",
    "out_of_scope": r"天气|股票|写诗|编程|旅游|新闻|足球|菜谱|翻译|木星",
}

_TERM = re.compile("|".join(map(re.escape, sorted(NORMALIZE_TERMS, key=len, reverse=True))))


def normalize_text(s):
    s = re.sub(r"[\u200b-\u200f\ufeff]", "", unicodedata.normalize("NFKC", s).casefold())
    return " ".join(re.sub("[–—]", "-", s).split())


def compact_text(s):
    return re.sub(r"[^0-9a-z\u3400-\u9fff]", "", normalize_text(s))


def normalize_model_text(s):
    return _TERM.sub(lambda m: NORMALIZE_TERMS[m[0]], normalize_text(s))


def active_groups(s):
    text = normalize_model_text(s)
    return [terms for terms, aliases in SYNONYM_GROUPS.values() if any(a in text for a in aliases)]


def expand_synonyms(s):
    text = normalize_model_text(s)
    return " ".join([text, *dict.fromkeys(t for group in active_groups(s) for t in group if t not in text)])


def retrieval_tokens(text):
    text = normalize_text(text)
    tokens = ["w:"+w for w in re.findall(r"[a-z0-9]+\+?", text)]
    for run in re.findall(r"[\u3400-\u9fff]+", text):
        tokens.extend(f"c{n}:"+run[i:i+n] for n in (1, 2, 3) for i in range(len(run)-n+1))
    return tokens


def router_features(question):
    text = normalize_model_text(question)
    return retrieval_tokens(text) + ["cue:"+k for k, pattern in CUES.items() if re.search(pattern, text)]
