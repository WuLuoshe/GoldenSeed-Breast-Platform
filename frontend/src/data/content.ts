import { Scan, Cube, Heartbeat, Brain, Stack, ShieldCheck } from '@phosphor-icons/react'
export const navigation = [
  { label: '平台概览', id: 'overview', path: '/platform' },
  { label: '核心业务', id: 'care', path: '/#care' },
  { label: 'AI 技术', id: 'technology', path: '/technology' },
  { label: '科研创新', id: 'research', path: '/research' },
  { label: '关于我们', id: 'about', path: '/about' }
]
/** 首页长卷导航：三项对应纵向四幕中的前三个可视区块。 */
export const primaryNavigation = [
  { label: '平台概览', id: 'section-overview' },
  { label: '核心流程', id: 'section-journey' },
  { label: '角色体验', id: 'section-roles' }
]
export const careModules = [
  { slug: 'screening', title: '检查与诊断评估', english: 'SCREENING', icon: Scan, summary: '让早期关注，有迹可循。', description: '围绕乳腺影像、病变识别与动态追踪，探索面向早期筛查的辅助流程。', tags: ['乳腺影像', '病变识别', '动态追踪'], image: '/assets/breast-anatomy.svg', imageLabel: '乳腺组织观察与区域标注示意', detail: '未来连接乳腺影像与筛查记录，保留人工训练标注、AI 预测和医生复核三类信息的区别。未经医生审核的结果不能作为诊断结论。', entry: 'doctor' },
  { slug: 'diagnosis', title: '按病变性质管理', english: 'DIAGNOSIS ASSISTANCE', icon: Cube, summary: '让多源信息，汇聚成线索。', description: '关联影像、病理报告与分子特征，支持良恶性双路径诊疗管理。', tags: ['ER / PR / HER2', 'Ki-67', 'pCR 疗效'], image: '/assets/breast-anatomy.svg', imageLabel: '报告与临床字段关联示意', detail: '支持 ER、PR、HER2、Ki-67、分子分型与 pCR 字段登记，由医生复核后保存，患者只读查看。', entry: 'imaging' },
  { slug: 'rehabilitation', title: '随访与康复', english: 'RECOVERY & FOLLOW-UP', icon: Heartbeat, summary: '让持续关怀，延伸至日常。', description: '连接康复计划、康复记录与随访管理，探索院内外连续照护。', tags: ['康复计划', '康复记录', '随访管理'], image: '/assets/breast-anatomy.svg', imageLabel: '康复计划与随访示意，虚构示例', detail: '以患者实际发生的康复与随访事件组织记录，不要求患者依次经过全部业务阶段。具体康复方案需要专业人员制定，当前不提供治疗建议。', entry: 'patient' }
] as const
export const plannedCapabilities = [
  { icon: Brain, status: '待确认', title: '智能影像分析', description: '乳腺影像相关分析的产品方向，具体模型与可用能力待团队确认。' },
  { icon: Stack, status: '待确认', title: '多模态信息关联', description: '探索影像、病例与报告的关联方式，技术方案和数据流程待确认。' },
  { icon: ShieldCheck, status: '已实现', title: '医生复核机制', description: '保留医生判断的位置，区分 AI 建议、人工标注与医生复核信息。' }
]
export type CapabilityStatus = '已实现' | '研发中' | '规划中' | '待确认'
export const statusLegend: { status: CapabilityStatus; meaning: string }[] = [
  { status: '已实现', meaning: '原型中已可实际操作，并已通过本地构建与测试核验。' },
  { status: '研发中', meaning: '团队已确认正在开发。目前暂无经核实的条目。' },
  { status: '规划中', meaning: '已有产品设计方向，尚未开始实现。' },
  { status: '待确认', meaning: '缺少可核实的材料，等待团队确认，不作任何能力表述。' }
]
export const capabilityStatus: { title: string; status: CapabilityStatus; note: string }[] = [
  { title: '产品门户与公共介绍页面', status: '已实现', note: '首页及公共详情页面可浏览。' },
  { title: '登录入口与三种角色演示', status: '已实现', note: '对接 Python JWT 与角色权限，本机提供明确标记的虚构病例演示入口。' },
  { title: '乳腺教育与流程示意', status: '已实现', note: '使用项目原生乳腺组织教育示意，非患者影像。' },
  { title: '医生复核与医学信息分层', status: '已实现', note: '临床字段由医生复核维护，患者反馈独立记录，统一时间线可追溯。' },
  { title: '智能影像分析模型', status: '待确认', note: '模型、数据与验证状态待技术团队提供，不展示任何准确率。' },
  { title: '多模态信息关联', status: '待确认', note: '技术方案与数据流程待确认。' },
  { title: 'Python 后端与共享患者工作台', status: '已实现', note: 'JWT 身份、统一临床档案、医生计划、患者反馈与复评时间线接入本地 Python 后端。' }
]
export const patientProfile = { displayName: '演示患者', recordId: 'DEMO-P001', careTeam: '演示管理团队', note: '这是一份虚构资料，仅用于确认流程展示。' }
export const detailContent: Record<string, { title: string; intro: string; sections: { title: string; text: string }[] }> = {
  platform: { title: '一个平台，连接全周期关怀', intro: '乳衡智枢面向医疗机构乳腺专科，探索医学与人工智能技术融合的全周期管理体验。', sections: [
    { title: '连接不同角色', text: '医生、医学影像工作人员和患者共享品牌及信息组织体系，拥有适合自身职责的入口。当前可体验模拟登录与角色入口。' },
    { title: '围绕实际就诊事件', text: '筛查、辅助诊疗和康复管理是关联的业务方向，不是所有患者必须依次经过的固定路径。' },
    { title: '从可信原型开始', text: '已连接 Python 身份权限、统一患者档案、随访与复评时间线。各 AI 模型需独立验证，平台不提供临床效能声明。' }
  ] },
  technology: { title: '让技术的边界，清晰可见', intro: '医学 AI 的价值，需要由真实成果与专业复核共同支撑。当前尚未获得团队模型成果清单，以下均为产品方向。', sections: [
    { title: '模型能力 · 待确认', text: '智能影像与多模态分析的具体模型、训练数据、推理服务和验证状态，等待技术团队确认，不展示准确率或未经验证的医学指标。' },
    { title: '共享档案与持久化流程', text: '前端统一访问 Python /v1 接口。医生临床档案、患者反馈、随访安排和复评写入同一数据库，按角色控制访问。' },
    { title: '医学信息分层', text: '人工训练标注、AI 预测区域和医生复核标记应分别保存；原始医学影像不得被覆盖。未经医生审核的 AI 结果不能成为诊断结论。' }
  ] },
  research: { title: '以医学场景，定义创新方向', intro: '从实际照护流程出发，探索专业知识、数字化影像与人工智能的协同方式。', sections: [
    { title: '医学与人工智能融合', text: '以乳腺肿瘤科场景组织信息和操作，让 AI 的辅助位置清晰、医生的专业判断可追溯。此处为研究目标，非临床成果声明。' },
    { title: '全周期信息连续', text: '以真实发生的筛查、诊疗与康复事件组织信息，减少跨阶段资料分散带来的理解成本，具体成效需后续验证。' },
    { title: '应用价值与验证', text: '面向协同、复核及随访流程构建可交互原型。尚无临床验证结果，不提供诊断或治疗结论。' }
  ] },
  about: { title: '关于乳衡智枢', intro: '一项围绕乳腺癌全周期管理的大学生竞赛科研原型，持续探索医学与新一代人工智能技术的结合。', sections: [
    { title: '项目与竞赛', text: '项目：MammoAxis · 乳衡智枢 · 乳腺肿瘤全程管理平台。竞赛背景：金种子杯；届次、赛道和学校信息待补充。' },
    { title: '团队', text: '前端负责人：曾静怡。项目总控及第一版产品设计负责人：项目发起人。指导老师、其他团队成员与介绍资料待补充。' },
    { title: '联系与合作', text: '联系方式尚未提供，待团队确认后补充。本演示不收集真实患者资料或真实账号密码。' }
  ] }
}
