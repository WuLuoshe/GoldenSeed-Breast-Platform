// 医生工作台首页演示数据（第二批）。
// 数据来源：已批准设计文档 breastcare-doctor-workspace-design-v2.md 第 6 节「演示数据方案」。
// 全部为虚构演示数据：不含真实患者资料、临床结论、模型指标或医学审核结果。
//
// 本文件只提供数据、类型与固定文案，不含 React 依赖，也不含统计/筛选/状态推进逻辑；
// 那些纯函数在 services/doctorHomeModel.ts 中，便于单元测试。

import type { DoctorModuleId } from './doctorNavMeta'

/** 业务阶段（癌前 / 癌中 / 癌后）。允许交叉计数，同一患者可同时涉及多个阶段。 */
export type CareStageId = 'pre' | 'on' | 'post'

/** 待办类型。任务分类筛选与三项动态统计都以本字段为准。 */
export type TaskKindId = 'ai-review' | 'screening' | 'followup' | 'report-check'

export type TaskPriorityId = 'urgent' | 'high' | 'normal' | 'low'

/**
 * 演示任务处理状态（三层含义中的第 1 层）。
 * 只存在于本页 React 状态中，刷新页面即恢复初始值，不写入任何记录。
 */
export type DemoTaskStatus = 'pending' | 'in-progress' | 'done'

/**
 * 医学审核状态（三层含义中的第 2 层）。
 * 本原型没有接入任何医学审核流程，因此恒为「未接入」，并且是不可变常量：
 * 界面操作、状态推进与撤销都不得修改它（任务书 5.9、设计文档 M1）。
 */
export const MEDICAL_REVIEW_NOT_CONNECTED = '未接入'
export type MedicalReviewState = typeof MEDICAL_REVIEW_NOT_CONNECTED

export type DoctorDemoTask = {
  readonly id: string
  readonly title: string
  /** 虚构患者编号，形如 DEMO-P103。 */
  readonly patientId: string
  /** 虚构患者代号，形如「演示患者 甲」，不使用类似真实姓名的字符串。 */
  readonly patientAlias: string
  readonly stage: CareStageId
  readonly kind: TaskKindId
  readonly priority: TaskPriorityId
  readonly initialStatus: DemoTaskStatus
  /** 固定文字时间，不依赖真实日期。 */
  readonly dueLabel: string
  /** 仅用于演示排序的相对分钟数，与 dueLabel 一一对应。 */
  readonly sortMinutes: number
  /**
   * 仅 AI 分析类任务携带，且与演示任务状态是完全独立的两个字段。
   * 非 AI 任务不带本字段，界面也不显示医学审核标记。
   */
  readonly medicalReview?: MedicalReviewState
}

// 14 条演示待办，逐条来自设计文档 6.1 的数据表，未删减、未合并、未替换。
// 校验：AI 分析 5（T01/T02/T04/T07/T08）、检查与评估 4（T05/T09/T10/T13）、
//       康复随访 3（T06/T11/T12）、报告核对 2（T03/T14），合计 14；
//       紧急 2、高 4、常规 6、低 2。
const tasks: DoctorDemoTask[] = [
  { id: 'T01', title: '跟进 AI 筛查分析（疑似异常区域，待医生复核）', patientId: 'DEMO-P103', patientAlias: '演示患者 甲', stage: 'pre', kind: 'ai-review', priority: 'urgent', initialStatus: 'pending', dueLabel: '今天 10:30 前', sortMinutes: 630, medicalReview: MEDICAL_REVIEW_NOT_CONNECTED },
  { id: 'T02', title: '跟进 AI 辅助分析（病灶关联，待医生复核）', patientId: 'DEMO-P118', patientAlias: '演示患者 乙', stage: 'on', kind: 'ai-review', priority: 'urgent', initialStatus: 'in-progress', dueLabel: '今天 11:00 前', sortMinutes: 660, medicalReview: MEDICAL_REVIEW_NOT_CONNECTED },
  { id: 'T03', title: '审阅影像检查报告', patientId: 'DEMO-P121', patientAlias: '演示患者 丙', stage: 'on', kind: 'report-check', priority: 'high', initialStatus: 'pending', dueLabel: '今天 14:00', sortMinutes: 840 },
  { id: 'T04', title: '跟进 AI 筛查分析（待医生复核）', patientId: 'DEMO-P107', patientAlias: '演示患者 丁', stage: 'pre', kind: 'ai-review', priority: 'high', initialStatus: 'pending', dueLabel: '今天 15:30', sortMinutes: 930, medicalReview: MEDICAL_REVIEW_NOT_CONNECTED },
  { id: 'T05', title: '确认新筛查记录', patientId: 'DEMO-P125', patientAlias: '演示患者 戊', stage: 'pre', kind: 'screening', priority: 'high', initialStatus: 'pending', dueLabel: '今天 17:00', sortMinutes: 1020 },
  { id: 'T06', title: '术后第 2 周康复随访', patientId: 'DEMO-P090', patientAlias: '演示患者 己', stage: 'post', kind: 'followup', priority: 'high', initialStatus: 'pending', dueLabel: '今天 17:30', sortMinutes: 1050 },
  { id: 'T07', title: '跟进 AI 辅助分析（待医生复核）', patientId: 'DEMO-P112', patientAlias: '演示患者 庚', stage: 'on', kind: 'ai-review', priority: 'normal', initialStatus: 'pending', dueLabel: '明天 09:30', sortMinutes: 2010, medicalReview: MEDICAL_REVIEW_NOT_CONNECTED },
  { id: 'T08', title: '跟进 AI 筛查分析（待医生复核）', patientId: 'DEMO-P131', patientAlias: '演示患者 辛', stage: 'pre', kind: 'ai-review', priority: 'normal', initialStatus: 'pending', dueLabel: '明天 10:30', sortMinutes: 2070, medicalReview: MEDICAL_REVIEW_NOT_CONNECTED },
  { id: 'T09', title: '补充乳腺影像采集', patientId: 'DEMO-P134', patientAlias: '演示患者 壬', stage: 'pre', kind: 'screening', priority: 'normal', initialStatus: 'pending', dueLabel: '明天 14:00', sortMinutes: 2280 },
  { id: 'T10', title: '安排复筛', patientId: 'DEMO-P129', patientAlias: '演示患者 癸', stage: 'pre', kind: 'screening', priority: 'normal', initialStatus: 'in-progress', dueLabel: '明天 16:00', sortMinutes: 2400 },
  { id: 'T11', title: '康复电话回访', patientId: 'DEMO-P077', patientAlias: '演示患者 子', stage: 'post', kind: 'followup', priority: 'normal', initialStatus: 'pending', dueLabel: '周五 10:00', sortMinutes: 3480 },
  { id: 'T12', title: '补全康复随访记录', patientId: 'DEMO-P082', patientAlias: '演示患者 丑', stage: 'post', kind: 'followup', priority: 'normal', initialStatus: 'pending', dueLabel: '周五 15:00', sortMinutes: 3780 },
  { id: 'T13', title: '筛查结果告知准备', patientId: 'DEMO-P140', patientAlias: '演示患者 寅', stage: 'pre', kind: 'screening', priority: 'low', initialStatus: 'pending', dueLabel: '下周一', sortMinutes: 7200 },
  { id: 'T14', title: '核对检查报告状态', patientId: 'DEMO-P119', patientAlias: '演示患者 卯', stage: 'on', kind: 'report-check', priority: 'low', initialStatus: 'pending', dueLabel: '下周一', sortMinutes: 7200 }
]

// 运行期同样冻结，避免任何界面代码意外改写医学审核状态或任务原始字段。
export const doctorDemoTasks: readonly DoctorDemoTask[] = Object.freeze(tasks.map(task => Object.freeze(task)))

/** 管理患者总数：固定虚构演示值，本轮不增删，也不与任务数量联动。 */
export const managedPatientTotal = 128

export const careStageLabels: Record<CareStageId, string> = {
  pre: '癌前',
  on: '癌中',
  post: '癌后'
}

export const careStageFullLabels: Record<CareStageId, string> = {
  pre: '检查与诊断评估',
  on: '按病变性质管理',
  post: '随访与康复'
}

export const taskKindLabels: Record<TaskKindId, string> = {
  'ai-review': 'AI 分析跟进',
  screening: '检查与评估',
  followup: '康复随访',
  'report-check': '报告核对'
}

export const taskPriorityLabels: Record<TaskPriorityId, string> = {
  urgent: '紧急',
  high: '高',
  normal: '常规',
  low: '低'
}

/** 任务行中显示的状态文字（任务书 5.6）。 */
export const demoStatusLabels: Record<DemoTaskStatus, string> = {
  pending: '待处理',
  'in-progress': '处理中',
  done: '已处理（演示）'
}

/** 状态筛选下拉中的文字（任务书 5.4：已完成）。与行内展示文字刻意分开定义。 */
export const demoStatusFilterLabels: Record<DemoTaskStatus, string> = {
  pending: '待处理',
  'in-progress': '处理中',
  done: '已完成'
}

/** 医学审核标记的完整展示文字，由不可变常量拼出，界面不得改写。 */
export const medicalReviewLabel = `医学审核：${MEDICAL_REVIEW_NOT_CONNECTED}`

// ---------- 患者动态（只读演示事件） ----------

export type ActivityTypeId = 'screening-record' | 'ai-followup' | 'report-status' | 'followup-reminder'

export type DoctorActivityEvent = {
  readonly id: string
  readonly dayLabel: '今天' | '昨天'
  readonly time: string
  readonly type: ActivityTypeId
  readonly patientId: string
  readonly patientAlias: string
  readonly stage: CareStageId
  /** 业务处理状态文字，不是诊断结果，也不表示医学审核完成。 */
  readonly statusText: string
}

export const activityTypeLabels: Record<ActivityTypeId, string> = {
  'screening-record': '新筛查记录',
  'ai-followup': 'AI 分析跟进',
  'report-status': '检查报告状态',
  'followup-reminder': '康复随访提醒'
}

// 8 条演示事件：新筛查记录 3、AI 分析跟进 2、检查报告状态 2、康复随访提醒 1。
// 设计文档原事件类型「医生复核状态」在此改称「AI 分析跟进」，
// 因为本原型医学审核恒为「未接入」，出现「复核」字样会与该边界冲突。
const activityEvents: DoctorActivityEvent[] = [
  { id: 'A01', dayLabel: '今天', time: '09:40', type: 'screening-record', patientId: 'DEMO-P125', patientAlias: '演示患者 戊', stage: 'pre', statusText: '新筛查记录已录入' },
  { id: 'A02', dayLabel: '今天', time: '09:12', type: 'ai-followup', patientId: 'DEMO-P103', patientAlias: '演示患者 甲', stage: 'pre', statusText: 'AI 分析待跟进（演示）' },
  { id: 'A03', dayLabel: '今天', time: '08:55', type: 'report-status', patientId: 'DEMO-P121', patientAlias: '演示患者 丙', stage: 'on', statusText: '检查报告状态已更新（演示）' },
  { id: 'A04', dayLabel: '今天', time: '08:30', type: 'followup-reminder', patientId: 'DEMO-P090', patientAlias: '演示患者 己', stage: 'post', statusText: '康复随访已提醒' },
  { id: 'A05', dayLabel: '昨天', time: '17:20', type: 'screening-record', patientId: 'DEMO-P134', patientAlias: '演示患者 壬', stage: 'pre', statusText: '新筛查记录已录入' },
  { id: 'A06', dayLabel: '昨天', time: '16:05', type: 'ai-followup', patientId: 'DEMO-P118', patientAlias: '演示患者 乙', stage: 'on', statusText: '演示：已记录 AI 分析跟进' },
  { id: 'A07', dayLabel: '昨天', time: '15:10', type: 'report-status', patientId: 'DEMO-P119', patientAlias: '演示患者 卯', stage: 'on', statusText: '检查报告状态已更新（演示）' },
  { id: 'A08', dayLabel: '昨天', time: '14:02', type: 'screening-record', patientId: 'DEMO-P140', patientAlias: '演示患者 寅', stage: 'pre', statusText: '新筛查记录已录入' }
]

export const doctorActivityEvents: readonly DoctorActivityEvent[] = Object.freeze(activityEvents.map(event => Object.freeze(event)))

// ---------- 最近访问患者 ----------

export type DoctorRecentPatient = {
  readonly patientId: string
  readonly alias: string
  readonly stage: CareStageId
  readonly lastVisitLabel: string
}

// 沿用与待办一致的 DEMO 编号；不展示任何没有来源的医学诊断。
const recentPatients: DoctorRecentPatient[] = [
  { patientId: 'DEMO-P103', alias: '演示患者 甲', stage: 'pre', lastVisitLabel: '今天 09:05' },
  { patientId: 'DEMO-P118', alias: '演示患者 乙', stage: 'on', lastVisitLabel: '今天 08:40' },
  { patientId: 'DEMO-P121', alias: '演示患者 丙', stage: 'on', lastVisitLabel: '昨天 16:20' },
  { patientId: 'DEMO-P090', alias: '演示患者 己', stage: 'post', lastVisitLabel: '昨天 15:10' },
  { patientId: 'DEMO-P125', alias: '演示患者 戊', stage: 'pre', lastVisitLabel: '昨天 14:35' }
]

export const doctorRecentPatients: readonly DoctorRecentPatient[] = Object.freeze(recentPatients.map(item => Object.freeze(item)))

// ---------- 业务阶段分布（只读） ----------

export type DoctorStageCount = {
  readonly stage: CareStageId
  readonly count: number
}

// 固定虚构演示值。三个阶段允许交叉计数，因此合计 134 刻意大于管理患者总数 128，
// 不要求相加等于 128，也不能用饼图或堆叠条表达为互斥比例。
const stageCounts: DoctorStageCount[] = [
  { stage: 'pre', count: 54 },
  { stage: 'on', count: 33 },
  { stage: 'post', count: 47 }
]

export const doctorStageCounts: readonly DoctorStageCount[] = Object.freeze(stageCounts.map(item => Object.freeze(item)))

// ---------- 三大业务入口 ----------

export type DoctorBusinessEntry = {
  /** 复用第一批已有导航标识。开放项走真实路由，规划项走 ?module= 说明面板（P3-02）。 */
  readonly moduleId: Extract<DoctorModuleId, 'screening' | 'diagnosis' | 'rehabilitation'>
  readonly stage: CareStageId
  readonly title: string
  readonly summary: string
  /** 与侧边栏 doctorNav.ts 的 open/planned 口径保持一致。 */
  readonly status: 'open' | 'planned'
  /** 入口上的状态标签文字。 */
  readonly statusLabel: string
  /** 开放项的操作文字；规划项没有真实页面可进，保持为 null。 */
  readonly actionLabel: string | null
}

const businessEntries: DoctorBusinessEntry[] = [
  { moduleId: 'screening', stage: 'pre', title: '检查与诊断评估', summary: '乳腺影像辅助识别、病变动态追踪和多模态辅助分诊。', status: 'open', statusLabel: '演示开放', actionLabel: '进入筛查' },
  { moduleId: 'diagnosis', stage: 'on', title: '按病变性质管理', summary: '病例与报告管理、CT 三维影像浏览及辅助病灶定位。', status: 'planned', statusLabel: '规划中', actionLabel: null },
  { moduleId: 'rehabilitation', stage: 'post', title: '随访与康复', summary: '康复计划、训练记录及随访管理。', status: 'planned', statusLabel: '规划中', actionLabel: null }
]

export const doctorBusinessEntries: readonly DoctorBusinessEntry[] = Object.freeze(businessEntries.map(item => Object.freeze(item)))

/** 业务入口面板头部标签：三个入口状态不再统一，头部只陈述已经开放的那一项。 */
export const businessEntriesHeadTag = '筛查已开放演示'

/** 业务入口面板底部说明（P3-02 确认文案）。 */
export const businessEntriesNote =
  '检查与评估中心已开放演示，按病变性质管理与随访与康复仍处于规划阶段。当前展示为演示数据，不代表真实医疗服务已经上线。'

// ---------- 固定说明文案（数据口径与医学边界） ----------

/** 页面标题下方的总声明。 */
export const demoDataNotice = '以下患者与任务均为虚构演示数据，AI 结果为演示用途，不构成诊断。'

/** 统计带下方的口径声明。 */
export const statCaliberNote = '虚构演示数据；阶段计数不一定可以相加，不是正式医疗统计口径。'

/** 「AI 分析跟进」统计格的补充说明。 */
export const aiStatNote = '处理演示待办不代表医学审核完成。'

/** 待办面板头部的操作范围说明。 */
export const taskPanelNotice = '操作仅在本页演示，刷新后恢复，不会写入任何记录。'

/** 演示排序规则说明。 */
export const taskSortNote = '演示排序：优先级 → 业务阶段 → 时间；正式规则待确认'

/** 业务阶段分布底部的完整声明。 */
export const stageDistributionNote =
  '虚构演示数据；三个业务阶段允许交叉，同一患者可能涉及多个阶段；分类数量不要求相加等于管理患者 128；演示口径，尚未冻结。'

/** 三层含义说明（设计文档 2.4）。第 3 层不作为状态显示，只在此声明。 */
export const meaningLayers: readonly { readonly layer: string; readonly meaning: string; readonly behaviour: string }[] =
  Object.freeze([
    Object.freeze({
      layer: '演示任务处理状态',
      meaning: '这条待办在本演示列表中的处理进度。',
      behaviour: '可操作：待处理 → 处理中 → 已处理（演示）；可连续撤销与重做；刷新页面即恢复。'
    }),
    Object.freeze({
      layer: '医学审核状态',
      meaning: '真实平台中由医生对 AI 分析做出的复核记录。',
      behaviour: '未接入。AI 分析任务固定显示「医学审核：未接入」，不随任何操作、撤销或重做改变。'
    }),
    Object.freeze({
      layer: '真实临床结论',
      meaning: '诊断或治疗结论。',
      behaviour: '不存在。演示数据不含任何诊断结论，界面不生成、也不暗示临床结论。'
    })
  ])

/** 患者档案页尚未建设时点击「查看档案」的提示（任务书 7.4）。 */
export const patientArchiveUnavailableNotice = '患者档案页面尚未开放（规划中），本页不提供患者详细病历。'
