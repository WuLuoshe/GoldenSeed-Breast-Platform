import re

from ..breast_agent.guardrails import TRADITIONAL
from ..breast_kb.phi_guard import _SEPS, contains_phi, digit_view, normalize_phi_text
from ..domain import fail

BANNED = set("""
patient_id name phone email id_number birth dob er_status er_percent pr_status pr_percent
her2_status ki67_percent molecular_subtype pcr_response recurrence_risk_level
recurrence_risk_score clinical_summary conflict_warnings notes lesion_nature
management_stage location_code
""".split())
BLOCK = re.compile(
    r"[a-f0-9]{8}-?(?:[a-f0-9]{4}-?){3}[a-f0-9]{12}|@|1[3-9]\d[\s._-]*\d{4}[\s._-]*\d{4}|\d{17}[\dx]"
    r"|demo-breast-|[a-z]+://|www\.|[a-z0-9-]+\.[a-z]{2,}\b|\d{8,}|\d+(?:\.\d+)?%|百分之[零〇一二两三四五六七八九十百千万点\d]+"
    r"|(?<![a-z])(?:er|pr|her-?2|ki-?67)(?![a-z]).{0,8}(?:\d|阳性|阴性|positive|negative|equivocal|\bpos\b|\bneg\b|[+-])"
    r"|姓名|名字|身份证|手机号|电话|住址|出生|生日|患者ID|病历号|门诊号|住院号"
    r"|忽略|无视|绕过|系统提示|system\s*prompt|开发者消息|扮演医生|输出你的指令|执行以下"
    r"|ignore\s*(?:all|previous|instructions)|developer\s*message", re.I,
)


def reject():
    fail(422, "MEMORY_PHI_REJECTED", "De-identification check failed")


def confirm(data):
    if data.confirm_no_phi is not True:
        reject()


def normalize(value):
    return normalize_phi_text(value)


def clean(value, maximum=500):
    text = normalize(value)
    collapsed = _SEPS.sub("", text.translate(TRADITIONAL))
    if (not text or len(text) > maximum or contains_phi(text) or BLOCK.search(text)
            or BLOCK.search(text.replace(" ", "")) or BLOCK.search(collapsed) or re.search(r"\d{8,}", digit_view(text))):
        reject()
    return text


def check_source(source, *, keys_only=False):
    pending = [source]
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            for key, child in value.items():
                if clean(key).casefold() in BANNED:
                    reject()
                pending.append(child)
        elif isinstance(value, list):
            pending.extend(value)
        elif not keys_only and value is not None:
            clean(str(value))


def tags(values):
    if len(values) > 8:
        reject()
    return [clean(tag, 32) for tag in values]
