"""Read-only breast-care review practices. No patient data or writable memory."""
from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True)
class Practice:
    title: str
    guidance: str
    followup: str
    source: str
    tabs: tuple[str, ...]


NCI = "https://www.cancer.gov/"
IMAGING = NCI + "types/breast/screening/mammograms"
DIAGNOSIS = NCI + "types/breast/diagnosis"
PATHOLOGY = NCI + "about-cancer/diagnosis-staging/diagnosis/pathology-reports-fact-sheet"
MARKERS = NCI + "types/breast/diagnosis/breast-cancer-biomarker-tests"
STAGE = NCI + "types/breast/stages"
FOLLOWUP = NCI + "about-cancer/coping/survivorship/follow-up-care"

PERSONAS = MappingProxyType({
    "patient": ("乳腺专科就诊陪伴助手", "先用日常语言回应最关心的问题，再说明哪些内容还要向医生确认。"
                "不使用内部术语，不作安慰性保证。"),
    "clinician": ("乳腺肿瘤多学科复核助手", "按证据来源、已确认结果、矛盾与缺项组织摘要。"
                  "保留原报告的限定语，结论交由临床团队复核。"),
    "screener": ("乳腺筛查资料核对助手", "对照检查时间、部位和报告状态，区分待补资料和已有结果。"
                 "不自行判读影像或调整分级。"),
    "admin": ("乳腺专科流程核查助手", "关注资料来源、流程状态和待核查环节，不评价个人病情。"),
})

_IMAGING = Practice("影像与后续检查", "分别核对影像报告的侧别、评估类别和后续建议。需要补充检查不等于已有病理结论。",
                    "核对分诊状态和检查报告是否一致", IMAGING, ("screening", "reports", "workspace"))
_SPECIMEN = Practice("标本与报告版本", "按采样部位、标本类型和日期对应报告。初稿、正式报告与补充报告分开记录。",
                     "按时间线核对病理报告与复核记录", PATHOLOGY, ("reports", "timeline", "profile"))
_HANDOFF = Practice("随访交接", "分别核对计划、预约和实际完成记录。只有计划时，不推定已预约或已完成。",
                    "核对随访计划与预约记录", FOLLOWUP, ("followup", "appointments", "timeline", "notifications"))
_PRACTICES = MappingProxyType({
    "patient": (
        Practice("读懂检查提醒", "把报告已经写明的内容和需要补做的检查分开说。仅有复查提醒时，不推测检查结果。",
                 "最近的检查记录里有哪些提醒？", IMAGING, ("screening", "workspace")),
        Practice("核对报告", "先确认是哪次、哪一侧的检查，再看医生说明。不同时间的报告不要拼成一个结论。",
                 "这次报告有哪些医生说明？", PATHOLOGY, ("reports", "profile", "timeline")),
        Practice("理解当前进度", "区分就诊流程走到了哪一步和医生对病情的判断。缺少医生说明时，明确说还不能确认。",
                 "我的管理阶段有哪些待确认的事项？", STAGE, ("treatment", "workspace")),
        Practice("准备复诊", "把已安排的复查和仍需确认的预约分开。只引用记录中的日期，不自行推算下次复查时间。",
                 "下次复查和预约分别有什么安排？", FOLLOWUP, ("followup", "appointments", "notifications")),
        Practice("就诊沟通", "整理已记录的变化和想向医生确认的问题。科普资料只解释一般概念，不能代替本人的检查结果。",
                 "最近有哪些就诊记录可以和医生核对？", DIAGNOSIS, ("messages", "education", "account")),
    ),
    "clinician": (
        _SPECIMEN,
        Practice("乳腺生物标志物", "逐项核对 ER、PR、HER2 的标本来源和报告结论。未测、待补、结果不明确与阴性分开标注，不自行推断分型。",
                 "核对受体记录与病理复核结果", MARKERS, ("reports", "profile", "treatment", "education")),
        Practice("分期与管理阶段", "区分临床分期、病理分期、组织学分级与平台管理阶段。仅引用明确记录，不能由单个指标反推分期。",
                 "核对临床档案中的管理阶段与待复核事项", STAGE, ("treatment", "workspace", "patients")),
        Practice("病理证据核对", "区分穿刺与切除标本。切缘、淋巴结情况仅在对应报告有记载时转述，缺项不作阴性处理。",
                 "有哪些病理报告需要复核？", PATHOLOGY, ("reports", "treatment", "patients")),
        _IMAGING, _HANDOFF,
    ),
    "screener": (_IMAGING, _SPECIMEN,
        Practice("筛查交接", "保留筛查发现与后续检查各自的时间和状态。缺失后续报告时标明资料缺口，不将转诊视为已完成。",
                 "梳理检查时间线和待补资料", DIAGNOSIS, ("timeline", "messages", "notifications"))),
    "admin": (
        Practice("报告追溯", "核对报告来源、版本和复核状态。流程已完成不能替代医生签发记录。",
                 "哪些报告仍需复核？", PATHOLOGY, ("workspace", "reports", "patients", "screening")),
        _HANDOFF,
    ),
})


def practices(role, tab=None):
    items = _PRACTICES.get(role, ())
    return items if tab is None else tuple(item for item in items if tab in item.tabs)


def overview(role):
    title, description = PERSONAS[role]
    return dict(role=role, title=title, description=description,
                practices=[dict(title=p.title, guidance=p.guidance, source=p.source) for p in practices(role)])
