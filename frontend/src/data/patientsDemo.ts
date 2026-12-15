// 患者中心与患者档案演示数据（第三批）。
// 全部为虚构演示资料：编号沿用第二批待办与动态中的 DEMO-P 系列，
// 姓名沿用「演示患者 甲」式代号，不使用类似真实姓名的字符串，也不含临床结论。
//
// 本文件只提供数据、类型与固定文案；筛选/排序/统计/校验等纯逻辑在
// services/patientCenterModel.ts，跨路由共享的演示状态在 services/patientStore.tsx。

import { MEDICAL_REVIEW_NOT_CONNECTED } from './doctorHomeDemo'
import type { CareStageId, MedicalReviewState } from './doctorHomeDemo'

/** 患者管理状态（演示管理资料，可被批量操作修改）。 */
export type ManagementStatusId = 'active' | 'contact-pending' | 'archived'

export const managementStatusLabels: Record<ManagementStatusId, string> = {
  active: '在管',
  'contact-pending': '待联系',
  archived: '已归档'
}

export type DemoGender = '男' | '女' | '其他'

export const demoGenderOptions: readonly DemoGender[] = ['男', '女', '其他']

/** 演示医生名单：仅用于分配与展示，不代表真实医务人员。 */
export const demoDoctors: readonly string[] = ['演示医生 甲', '演示医生 乙', '演示医生 丙', '演示医生 丁']

/** 当前演示登录医生对应的默认负责医生。 */
export const currentDemoDoctor = demoDoctors[0]

export type DemoPatient = {
  /** 与 patientCode 相同，作为路由参数与列表 key。 */
  readonly id: string
  readonly patientCode: string
  readonly name: string
  readonly age: number
  readonly gender: DemoGender
  /** 同一患者可同时涉及多个业务阶段。 */
  readonly businessStages: readonly CareStageId[]
  readonly managementStatus: ManagementStatusId
  readonly responsibleDoctor: string
  /** 建档日期，YYYY-MM-DD。 */
  readonly createdAt: string
  /** 最近一次业务活动时间，YYYY-MM-DDTHH:mm（本地、无时区后缀）。 */
  readonly lastActivityAt: string
  /** 可选演示字段：不收集真实手机号，界面明确标注仅演示。 */
  readonly contactPhone?: string
  readonly administrativeNote?: string
}

/** 时间轴事件类别：只描述业务处理，不描述诊断或治疗结论。 */
export type TimelineEventTypeId =
  | 'intake'
  | 'screening-record'
  | 'ai-analysis'
  | 'report-status'
  | 'followup'
  | 'status-change'

export const timelineEventTypeLabels: Record<TimelineEventTypeId, string> = {
  intake: '建档登记',
  'screening-record': '筛查记录',
  'ai-analysis': 'AI 分析',
  'report-status': '报告状态',
  followup: '康复随访',
  'status-change': '管理状态调整'
}

export type TimelineProcessingStatus = 'done' | 'ongoing' | 'pending'

export const timelineProcessingLabels: Record<TimelineProcessingStatus, string> = {
  done: '已完成',
  ongoing: '进行中',
  pending: '待处理'
}

export type DemoTimelineEvent = {
  readonly id: string
  readonly patientId: string
  /** 实际发生时间，YYYY-MM-DDTHH:mm；时间轴按它排序，不强制阶段顺序。 */
  readonly occurredAt: string
  readonly businessStage: CareStageId
  readonly eventType: TimelineEventTypeId
  readonly title: string
  readonly description: string
  readonly source: string
  readonly processingStatus: TimelineProcessingStatus
  /** 仅 AI 分析类事件携带，恒为「未接入」的不可变常量。 */
  readonly medicalReview?: MedicalReviewState
}

const patients: DemoPatient[] = [
  { id: 'DEMO-P103', patientCode: 'DEMO-P103', name: '演示患者 甲', age: 58, gender: '男', businessStages: ['pre'], managementStatus: 'active', responsibleDoctor: '演示医生 甲', createdAt: '2026-08-14', lastActivityAt: '2026-11-08T09:40', contactPhone: '138-0000-0103（演示）', administrativeNote: '筛查随访中，下次复筛时间待确认。' },
  { id: 'DEMO-P118', patientCode: 'DEMO-P118', name: '演示患者 乙', age: 69, gender: '男', businessStages: ['on'], managementStatus: 'active', responsibleDoctor: '演示医生 乙', createdAt: '2026-07-02', lastActivityAt: '2026-11-08T08:40' },
  { id: 'DEMO-P121', patientCode: 'DEMO-P121', name: '演示患者 丙', age: 58, gender: '女', businessStages: ['on'], managementStatus: 'contact-pending', responsibleDoctor: '演示医生 乙', createdAt: '2026-09-21', lastActivityAt: '2026-11-07T16:20', administrativeNote: '报告状态更新后待联系告知。' },
  { id: 'DEMO-P090', patientCode: 'DEMO-P090', name: '演示患者 己', age: 71, gender: '女', businessStages: ['post'], managementStatus: 'active', responsibleDoctor: '演示医生 丙', createdAt: '2026-05-01', lastActivityAt: '2026-11-07T15:10' },
  { id: 'DEMO-P125', patientCode: 'DEMO-P125', name: '演示患者 戊', age: 45, gender: '男', businessStages: ['pre'], managementStatus: 'active', responsibleDoctor: '演示医生 甲', createdAt: '2026-10-01', lastActivityAt: '2026-11-07T09:40' },
  { id: 'DEMO-P134', patientCode: 'DEMO-P134', name: '演示患者 壬', age: 52, gender: '女', businessStages: ['pre'], managementStatus: 'contact-pending', responsibleDoctor: '演示医生 丁', createdAt: '2026-10-12', lastActivityAt: '2026-11-06T16:05' },
  { id: 'DEMO-P119', patientCode: 'DEMO-P119', name: '演示患者 卯', age: 65, gender: '男', businessStages: ['on'], managementStatus: 'archived', responsibleDoctor: '演示医生 乙', createdAt: '2026-06-11', lastActivityAt: '2026-10-30T15:10', administrativeNote: '演示归档案例，用于展示归档状态。' },
  { id: 'DEMO-P140', patientCode: 'DEMO-P140', name: '演示患者 寅', age: 49, gender: '女', businessStages: ['pre'], managementStatus: 'active', responsibleDoctor: '演示医生 丁', createdAt: '2026-10-20', lastActivityAt: '2026-11-06T14:02' },
  { id: 'DEMO-P077', patientCode: 'DEMO-P077', name: '演示患者 子', age: 71, gender: '男', businessStages: ['post'], managementStatus: 'active', responsibleDoctor: '演示医生 丙', createdAt: '2026-04-25', lastActivityAt: '2026-11-05T10:00' },
  { id: 'DEMO-P082', patientCode: 'DEMO-P082', name: '演示患者 丑', age: 67, gender: '女', businessStages: ['post'], managementStatus: 'contact-pending', responsibleDoctor: '演示医生 丙', createdAt: '2026-05-19', lastActivityAt: '2026-11-04T15:00', administrativeNote: '康复随访待联系，暂无时间轴记录。' },
  { id: 'DEMO-P112', patientCode: 'DEMO-P112', name: '演示患者 庚', age: 55, gender: '男', businessStages: ['pre', 'on'], managementStatus: 'active', responsibleDoctor: '演示医生 乙', createdAt: '2026-08-01', lastActivityAt: '2026-11-06T09:30', administrativeNote: '筛查后转入辅助诊疗流程的演示案例。' },
  { id: 'DEMO-P129', patientCode: 'DEMO-P129', name: '演示患者 癸', age: 61, gender: '女', businessStages: ['pre', 'post'], managementStatus: 'archived', responsibleDoctor: '演示医生 甲', createdAt: '2026-09-01', lastActivityAt: '2026-10-25T16:00' }
]

export const demoPatients: readonly DemoPatient[] = Object.freeze(patients.map(patient => Object.freeze(patient)))

const BUILTIN_SOURCE = '内置演示数据'

const timelineEvents: DemoTimelineEvent[] = [
  { id: 'E01', patientId: 'DEMO-P103', occurredAt: '2026-08-14T10:00', businessStage: 'pre', eventType: 'intake', title: '建立演示档案', description: '医生工作台登记演示患者资料，分配负责医生。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E02', patientId: 'DEMO-P103', occurredAt: '2026-09-02T09:20', businessStage: 'pre', eventType: 'screening-record', title: '乳腺影像筛查记录录入', description: '演示筛查记录，仅用于展示业务事件形态。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E03', patientId: 'DEMO-P103', occurredAt: '2026-09-05T14:10', businessStage: 'pre', eventType: 'ai-analysis', title: 'AI 筛查分析生成（演示）', description: '演示用 AI 分析摘要，不构成诊断，也不代表医学审核完成。', source: BUILTIN_SOURCE, processingStatus: 'ongoing', medicalReview: MEDICAL_REVIEW_NOT_CONNECTED },
  { id: 'E04', patientId: 'DEMO-P103', occurredAt: '2026-11-08T09:40', businessStage: 'pre', eventType: 'followup', title: '筛查随访提醒', description: '复筛时间待确认的随访提醒（演示）。', source: BUILTIN_SOURCE, processingStatus: 'pending' },
  { id: 'E05', patientId: 'DEMO-P118', occurredAt: '2026-07-02T09:00', businessStage: 'on', eventType: 'intake', title: '建立演示档案', description: '医生工作台登记演示患者资料。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E06', patientId: 'DEMO-P118', occurredAt: '2026-07-20T11:30', businessStage: 'on', eventType: 'report-status', title: '检查报告状态更新（演示）', description: '演示报告状态流转，不含报告结论。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E07', patientId: 'DEMO-P118', occurredAt: '2026-11-08T08:40', businessStage: 'on', eventType: 'ai-analysis', title: 'AI 辅助分析生成（演示）', description: '演示用 AI 分析摘要，不构成诊断。', source: BUILTIN_SOURCE, processingStatus: 'ongoing', medicalReview: MEDICAL_REVIEW_NOT_CONNECTED },
  { id: 'E08', patientId: 'DEMO-P121', occurredAt: '2026-09-21T15:00', businessStage: 'on', eventType: 'intake', title: '建立演示档案', description: '医生工作台登记演示患者资料。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E09', patientId: 'DEMO-P121', occurredAt: '2026-11-07T16:20', businessStage: 'on', eventType: 'report-status', title: '检查报告状态更新（演示）', description: '更新后待联系患者告知（演示）。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E10', patientId: 'DEMO-P090', occurredAt: '2026-05-01T09:00', businessStage: 'post', eventType: 'intake', title: '建立演示档案', description: '医生工作台登记演示患者资料。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E11', patientId: 'DEMO-P090', occurredAt: '2026-08-15T10:30', businessStage: 'post', eventType: 'followup', title: '康复随访记录', description: '演示随访记录，只反映业务处理状态。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E12', patientId: 'DEMO-P090', occurredAt: '2026-11-07T15:10', businessStage: 'post', eventType: 'followup', title: '康复随访提醒', description: '下一次随访提醒（演示）。', source: BUILTIN_SOURCE, processingStatus: 'pending' },
  { id: 'E13', patientId: 'DEMO-P125', occurredAt: '2026-10-01T09:00', businessStage: 'pre', eventType: 'intake', title: '建立演示档案', description: '医生工作台登记演示患者资料。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E14', patientId: 'DEMO-P125', occurredAt: '2026-11-07T09:40', businessStage: 'pre', eventType: 'screening-record', title: '乳腺影像筛查记录录入', description: '演示筛查记录。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E15', patientId: 'DEMO-P134', occurredAt: '2026-10-12T14:00', businessStage: 'pre', eventType: 'intake', title: '建立演示档案', description: '医生工作台登记演示患者资料。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E16', patientId: 'DEMO-P134', occurredAt: '2026-11-06T16:05', businessStage: 'pre', eventType: 'screening-record', title: '乳腺影像筛查记录录入', description: '演示筛查记录，待补充采集说明。', source: BUILTIN_SOURCE, processingStatus: 'ongoing' },
  { id: 'E17', patientId: 'DEMO-P119', occurredAt: '2026-06-11T10:00', businessStage: 'on', eventType: 'intake', title: '建立演示档案', description: '医生工作台登记演示患者资料。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E18', patientId: 'DEMO-P119', occurredAt: '2026-10-30T15:10', businessStage: 'on', eventType: 'status-change', title: '管理状态调整为已归档（演示）', description: '演示管理状态变更，不修改任何医学记录。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E19', patientId: 'DEMO-P140', occurredAt: '2026-10-20T09:30', businessStage: 'pre', eventType: 'intake', title: '建立演示档案', description: '医生工作台登记演示患者资料。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E20', patientId: 'DEMO-P140', occurredAt: '2026-11-06T14:02', businessStage: 'pre', eventType: 'screening-record', title: '乳腺影像筛查记录录入', description: '演示筛查记录。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E21', patientId: 'DEMO-P077', occurredAt: '2026-04-25T09:00', businessStage: 'post', eventType: 'intake', title: '建立演示档案', description: '医生工作台登记演示患者资料。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E22', patientId: 'DEMO-P077', occurredAt: '2026-11-05T10:00', businessStage: 'post', eventType: 'followup', title: '康复电话回访（演示）', description: '演示回访记录。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E23', patientId: 'DEMO-P112', occurredAt: '2026-08-01T09:00', businessStage: 'pre', eventType: 'intake', title: '建立演示档案', description: '医生工作台登记演示患者资料。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E24', patientId: 'DEMO-P112', occurredAt: '2026-09-10T10:00', businessStage: 'pre', eventType: 'screening-record', title: '乳腺影像筛查记录录入', description: '演示筛查记录。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E25', patientId: 'DEMO-P112', occurredAt: '2026-10-15T11:00', businessStage: 'on', eventType: 'ai-analysis', title: 'AI 辅助分析生成（演示）', description: '筛查后转入辅助诊疗流程的演示分析，不构成诊断。', source: BUILTIN_SOURCE, processingStatus: 'ongoing', medicalReview: MEDICAL_REVIEW_NOT_CONNECTED },
  { id: 'E26', patientId: 'DEMO-P112', occurredAt: '2026-11-06T09:30', businessStage: 'on', eventType: 'report-status', title: '检查报告状态更新（演示）', description: '演示报告状态流转。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E27', patientId: 'DEMO-P129', occurredAt: '2026-09-01T09:00', businessStage: 'pre', eventType: 'intake', title: '建立演示档案', description: '医生工作台登记演示患者资料。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E28', patientId: 'DEMO-P129', occurredAt: '2026-09-25T10:00', businessStage: 'post', eventType: 'followup', title: '康复随访记录', description: '跨阶段演示：筛查建档后直接进入康复随访。', source: BUILTIN_SOURCE, processingStatus: 'done' },
  { id: 'E29', patientId: 'DEMO-P129', occurredAt: '2026-10-25T16:00', businessStage: 'post', eventType: 'status-change', title: '管理状态调整为已归档（演示）', description: '演示管理状态变更。', source: BUILTIN_SOURCE, processingStatus: 'done' }
]

export const demoTimelineEvents: readonly DemoTimelineEvent[] = Object.freeze(timelineEvents.map(event => Object.freeze(event)))

/** 患者中心与档案页的总声明。 */
export const patientDemoNotice = '以下患者与记录均为虚构演示数据，不含真实患者资料、临床诊断或治疗建议。'

/** 患者档案中 AI 分析记录的固定医学审核标记。 */
export const patientMedicalReviewLabel = `医学审核：${MEDICAL_REVIEW_NOT_CONNECTED}`

/** 三大业务模块尚未接入时的固定说明。 */
export const moduleNotConnectedNotice = '模块尚未接入。当前暂无可展示的演示记录。后续将关联对应业务资料。'
