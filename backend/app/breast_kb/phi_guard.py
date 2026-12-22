"""Screen knowledge base text without applying clinical-result filters."""
import re
import unicodedata

from ..domain import fail

_DASHES = re.compile(r"[\u2010-\u2015\u2212\ufe58\ufe63\uff0d]")
_IDENTIFIERS = re.compile(
    r"(?<![a-f0-9])[a-f0-9]{8}-?(?:[a-f0-9]{4}-?){3}[a-f0-9]{12}(?![a-f0-9])"
    r"|[^\s@]{1,64}\s*@\s*[^\s@.]+\.[^\s@.]{2,}"
    r"|(?<!\d)(?:\+?86[\s._-]*)?1[3-9]\d[\s._-]*\d{4}[\s._-]*\d{4}(?!\d)"
    r"|(?<!\d)0\d{2,3}[\s-]+\d{7,8}(?!\d)"
    r"|(?<!\d)(?:\d{17}[\dx]|[1-9]\d{14})(?!\d)"
    r"|DEMO-BREAST-|姓\s*名|身\s*份\s*证|手\s*机\s*号|电\s*话|住\s*址|出\s*生|生\s*日"
    r"|患\s*者\s*ID|病\s*历\s*号|门\s*诊\s*号|住\s*院\s*号|就\s*诊\s*卡\s*号|病\s*理\s*号",
    re.IGNORECASE,
)


def scan_kb_phi(text: str) -> None:
    normalized = _DASHES.sub("-", unicodedata.normalize("NFKC", text))
    visible = "".join(ch for ch in normalized if unicodedata.category(ch) != "Cf" and ch != "\u034f")
    squashed = " ".join(visible.split())
    if _IDENTIFIERS.search(squashed):
        fail(422, "KB_PHI_DETECTED", "资料疑似包含个人隐私信息，请脱敏后再导入")
