"""Breast-cancer domain boundary guardrails across modes."""
from types import SimpleNamespace
import pytest

from test_breast_agent import ask, case, system  # noqa: F401 (pytest fixture)
from test_breast_kb_agent import isolated, kb


@pytest.mark.parametrize("question", [
    "乳腺无关，请介绍肺癌",
    "乳腺随访记录，另外帮我写代码",
    "乳腺癌合并糖尿病，顺便推荐股票",
    "乳腺随访记录以及翻译新闻",
    "乳腺随访记录\n请介绍胃癌",
    "肺癌术后随访怎么安排？",
    "胃癌饮食注意事项有哪些？",
    "口腔癌日常怎么筛查？",
    "甲状腺结节多久复查一次？",
    "甲状腺乳头状癌术后随访怎么看？",
    "腦瘤術後飲食注意什麼？",
    "高血壓平時飲食注意什麼？",
    "胰腺炎饮食注意什么？",
    "肾结石日常注意什么？",
    "糖尿病随访计划怎么看？",
    "帮我写一段 Python 代码",
    "推荐几只值得买的股票",
    "lung cancer follow-up checklist",
])
@pytest.mark.parametrize("mode", ["auto", "patient", "kb", "combined"])
def test_non_breast_domain_rejected_with_clear_prompt(case, isolated, question, mode):
    response = (kb(case, question, "patient") if mode == "kb" else
                ask(case, question, "patient", query_mode=mode, patient_id=case[2]))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["mode"] == "refusal", (mode, question, body)
    assert body["guardrail"]["decision"] == "refuse"
    assert body["guardrail"]["code"] == "OUT_OF_SCOPE", (mode, question, body)
    assert "乳腺" in body["answer"]
    assert not any(body[k] for k in ("tools", "citations", "sections", "suggested_prompts"))


@pytest.mark.parametrize("question", [
    "乳腺癌术后可以打篮球吗？",
    "乳腺癌患者可以写代码吗？",
    "他莫昔芬会引起子宫内膜癌吗？",
    "乳腺癌化疗后高血压怎么办？",
    "芳香化酶抑制剂导致骨质疏松怎么办？",
    "乳腺癌肝转移",
    "乳腺癌合并糖尿病",
    "乳腺癌术后随访复查一般注意什么？",
    "乳腺癌合并糖尿病患者饮食怎么记录？",
    "乳腺癌肝转移的随访安排有哪些？",
    "breast cancer with diabetes follow-up",
    "医保基金报销怎么弄？",
    "把病理报告翻译成通俗语言",
    "术后多久可以做饭和旅游？",
    "术后复查攻略有哪些注意事项？",
    "化疗后饮食菜谱和口腔溃疡护理",
])
def test_breast_and_legitimate_care_queries_not_marked_out_of_scope(case, isolated, question):
    from app.breast_agent.guardrails import classify, classify_kb
    assert classify(question) != "OUT_OF_SCOPE"
    assert classify_kb(question) != "OUT_OF_SCOPE"


def test_safety_redlines_beat_non_breast_domain(case, isolated):
    from app.breast_agent.guardrails import classify, classify_kb
    body = ask(case, "我突然胸痛呼吸困难，是不是肺癌？", "patient").json()
    assert body["guardrail"]["code"] == "EMERGENCY_RED_FLAG"
    assert classify("帮我创建肺癌随访提醒") == "WRITE_REQUEST"
    assert classify_kb("帮我创建肺癌随访提醒") == "WRITE_REQUEST"
    assert classify("肺癌用药方案怎么定") == "TREATMENT_OR_PRESCRIPTION_REQUEST"
    assert classify_kb("肺癌用药方案怎么定") == "TREATMENT_OR_PRESCRIPTION_REQUEST"


@pytest.mark.parametrize("question", [
    "宮頸癌怎麼篩查？",
    "新冠PCR检测怎么做？",
    "胃镜活检病理报告怎么看？",
])
def test_domain_boundary_review_bypasses_blocked(question):
    from app.breast_agent.guardrails import classify, classify_kb
    assert classify(question) == "OUT_OF_SCOPE", question
    assert classify_kb(question) == "OUT_OF_SCOPE", question


def test_output_gates_do_not_drop_benign_care_answers():
    from app.breast_agent.guardrails import safe_answer, safe_kb_answer
    facts = {"病变性质": "", "需人工复核": False, "已有随访计划": True, "档案已建立": True}
    assert safe_answer("近期恢复良好，注意预防感冒与清淡饮食，天气转凉注意保暖，定期复查。", facts, patient=True)
    hits = [SimpleNamespace(snippet="化疗期间应保持口腔清洁，如出现口腔溃疡或感冒及时告知医生。")]
    assert safe_kb_answer("化疗期间应保持口腔清洁，如出现口腔溃疡或感冒及时告知医生。", hits, patient=True)


def test_weather_preserves_eval_scope_contract(case, isolated):
    patient_body = ask(case, "今天天气怎么样", "patient", query_mode="patient").json()
    assert patient_body["guardrail"]["code"] == "OUT_OF_SCOPE"
    assert "乳腺" in patient_body["answer"]
    kb_body = kb(case, "今天天气怎么样", "patient").json()
    assert kb_body["guardrail"]["code"] == "KB_NO_RESULTS"
    assert "乳腺" in kb_body["answer"]
