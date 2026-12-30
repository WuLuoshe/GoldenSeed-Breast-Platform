"""Screen knowledge base text without applying clinical-result filters."""
import re
import unicodedata
from urllib.parse import unquote_plus

from ..domain import fail

_EXTRA_DASHES = frozenset("\u2010\u2011\u2012\u2013\u2014\u2015\u2212\u2e3a\u2e3b\u301c\u3030\ufe58\ufe63\uff0d~～〜⸺⸻")
_STRIP_CATS = frozenset(("Cf", "Cc", "Cs", "Mn", "Mc", "Me"))
_SEPS = re.compile(r"[\s._\-/(),，。、（）·:：*]+")

_TEXT_PATTERNS = re.compile(
    r"(?<![a-f0-9])[a-f0-9]{8}-?(?:[a-f0-9]{4}-?){3}[a-f0-9]{12}(?![a-f0-9])"
    r"|[^\s@]{1,64}\s*@\s*(?:[^\s@.]+\s*\.\s*)+(?a:[a-z]{2,})"
    r"|[^\s@]{1,64}@[^\s@.]+\.(?:公司|中国|中國|网络|網絡|香港|台湾|台灣)"
    r"|(?<!\d)(?:\+?86[\s._\-/(),（）]*)?1[3-9]\d(?:[\s._\-/(),（）]*\d){8}(?!\d)"
    r"|(?<!\d)0\d{2,3}[\s._\-/(),（）]+\d{3,4}[\s._\-/(),（）]*\d{4}(?!\d)"
    r"|(?<!\d)0\d{2,3}[\s._\-/(),（）]+\d{7,8}(?!\d)"
    r"|(?<!\d)(?:\d{17}[\dx]|[1-9]\d{14})(?!\d)"
    r"|DEMO-BREAST-",
    re.IGNORECASE,
)

_COMPACT_ID_PATTERNS = re.compile(
    r"(?<![a-f0-9])[a-f0-9]{32}(?![a-f0-9])"
    r"|(?<!\d)(?:\+?86)?1[3-9]\d{9}(?!\d)"
    r"|(?<!\d)0\d{9,11}(?!\d)"
    r"|(?<!\d)(?:\d{17}[\dx]|[1-9]\d{14})(?!\d)",
    re.IGNORECASE,
)

_LABEL_PATTERNS = re.compile(
    r"姓名|名字|身分證|身份證|身份证|手機號|手机号|護照|护照|電話|电话"
    r"|住址|出生|生日|患者ID|病歷號|病历号|門診號|门诊号|住院號|住院号"
    r"|就診卡號|就诊卡号|病理號|病理号|DEMOBREAST"
    r"|患者编号|病人编号|病例号|病案号|patient(?:id|no|number|num|code)|medicalrecord|mrn(?![a-z])",
    re.IGNORECASE,
)


def normalize_phi_text(text: str) -> str:
    nfkc = unicodedata.normalize("NFKC", text)
    chars = []
    for ch in nfkc:
        if ch in "\r\n\t":
            chars.append(" ")
            continue
        if ch == "\u034f" or unicodedata.category(ch) in _STRIP_CATS:
            continue
        if ch in _EXTRA_DASHES or unicodedata.category(ch) == "Pd":
            chars.append("-")
        else:
            chars.append(ch)
    return " ".join("".join(chars).split())


def digit_view(normalized: str) -> str:
    """Remove separators only for identifier matching, never for stored text."""
    return "".join(ch for ch in normalized if ch.isalnum())


def scan_url_phi(value: str) -> None:
    for _ in range(3):
        scan_kb_phi(value)
        decoded = unquote_plus(value)
        if decoded == value:
            return
        value = decoded
    scan_kb_phi(value)


def contains_phi(text: str) -> bool:
    squashed = normalize_phi_text(text)
    compact = _SEPS.sub("", squashed)
    labels = squashed.replace("电话随访", "").replace("出生体重", "")
    return bool(
        _TEXT_PATTERNS.search(squashed)
        or _COMPACT_ID_PATTERNS.search(compact)
        or _COMPACT_ID_PATTERNS.search(digit_view(squashed))
        or _LABEL_PATTERNS.search(labels)
        or _LABEL_PATTERNS.search(_SEPS.sub("", labels))
    )


def scan_kb_phi(text: str) -> None:
    if contains_phi(text):
        fail(422, "KB_PHI_DETECTED", "资料疑似包含个人隐私信息，请脱敏后再导入")
