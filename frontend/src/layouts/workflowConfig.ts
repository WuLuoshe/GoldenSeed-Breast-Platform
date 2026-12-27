import {
  Bell,
  CalendarCheck,
  ChartLineUp,
  ChatCircleDots,
  ClipboardText,
  Files,
  Heartbeat,
  House,
  IdentificationCard,
  Stethoscope,
  UserCircle,
  Users
} from '@phosphor-icons/react'
import type { Icon } from '@phosphor-icons/react'
import type { DiseaseStage, LesionType, Workflow } from '../services/breastApi'
import type {
  FollowupPlan,
  PatientFeedback,
  RecurrenceRisk
} from '../services/followupModel'

export const roles: Record<string, string> = {
  patient: '患者',
  clinician: '医生',
  screener: '病理 / 影像工作人员',
  admin: '管理员'
}

export type WorkflowTab = {
  path: string
  label: string
  icon: Icon
}

export const workflowTabs: WorkflowTab[] = [
  { path: 'workspace', label: '健康概览', icon: House },
  { path: 'profile', label: '统一健康档案', icon: IdentificationCard },
  { path: 'screening', label: '检查与评估', icon: Stethoscope },
  { path: 'reports', label: '检查报告', icon: Files },
  { path: 'treatment', label: '诊疗管理', icon: Heartbeat },
  { path: 'followup', label: '随访与康复', icon: CalendarCheck },
  { path: 'timeline', label: '诊疗时间线', icon: ChartLineUp },
  { path: 'appointments', label: '就诊安排', icon: CalendarCheck },
  { path: 'messages', label: '医患沟通', icon: ChatCircleDots },
  { path: 'education', label: '健康科普', icon: ClipboardText },
  { path: 'notifications', label: '消息通知', icon: Bell },
  { path: 'account', label: '个人中心', icon: UserCircle }
]

const patientLabels: Record<string, string> = {
  workspace: '我的首页', profile: '健康档案', screening: '症状检查',
  reports: '检查报告', treatment: '治疗安排', followup: '随访康复',
  timeline: '就医历程', appointments: '就医安排', messages: '联系医护',
  education: '健康知识', notifications: '消息通知', account: '个人中心'
}
export const patientTabs = workflowTabs.map(item => ({ ...item, label: patientLabels[item.path] || item.label }))

export function patientTabLabel(tab: string) {
  if (tab === 'stage2') return patientLabels.treatment
  if (tab === 'stage3') return patientLabels.followup
  return patientLabels[tab] || '我的健康管理'
}

export const patientListTab: WorkflowTab = {
  path: 'patients',
  label: '患者列表',
  icon: Users
}

export const doctorTabs: WorkflowTab[] = [
  { path: 'workspace', label: '工作概览', icon: House },
  { path: 'patients', label: '患者管理', icon: Users },
  { path: 'screening', label: '诊断评估', icon: Stethoscope },
  { path: 'treatment', label: '治疗管理', icon: Heartbeat },
  { path: 'followup', label: '随访管理', icon: CalendarCheck },
  { path: 'appointments', label: '就诊安排', icon: CalendarCheck },
  { path: 'messages', label: '患者沟通', icon: ChatCircleDots },
  { path: 'notifications', label: '消息待办', icon: Bell },
  { path: 'account', label: '个人设置', icon: UserCircle }
]

export function doctorSection(tab: string) {
  if (['profile', 'reports', 'timeline', 'education'].includes(tab)) return 'patients'
  if (['viewer', 'ocr'].includes(tab)) return 'screening'
  if (tab === 'stage2') return 'treatment'
  if (tab === 'stage3') return 'followup'
  return tab
}

export function doctorTabLabel(tab: string) {
  return doctorTabs.find(item => item.path === doctorSection(tab))?.label || tabLabel(tab)
}

export const imagingTabs: WorkflowTab[] = [
  { path:'workspace', label:'工作概览', icon:House },
  { path:'reports', label:'资料接收', icon:Files },
  { path:'viewer', label:'阅片工作', icon:Stethoscope },
  { path:'ocr', label:'报告处理', icon:ClipboardText },
  { path:'timeline', label:'处理记录', icon:ChartLineUp },
  { path:'messages', label:'团队沟通', icon:ChatCircleDots },
  { path:'notifications', label:'消息通知', icon:Bell },
  { path:'account', label:'个人设置', icon:UserCircle }
]

export function roleBase(role: string) {
  if (role === 'patient') return '/patient/'
  if (role === 'screener') return '/imaging/'
  if (role === 'clinician' || role === 'admin') return '/doctor/'
  return ''
}

const knownTabs = new Set([
  ...workflowTabs.map((item) => item.path),
  'patients',
  'stage2',
  'stage3',
  'ocr',
  'viewer'
])

export function canOpenTab(role: string, tab: string) {
  const base = roleBase(role)
  if (!base) return false
  if (!knownTabs.has(tab)) return true
  if (role === 'screener' && ['profile', 'screening'].includes(tab)) return true
  if (tab === 'ocr' || tab === 'viewer') return base !== '/patient/'
  const menuTab = tab === 'stage2' ? 'treatment' : tab === 'stage3' ? 'followup' : tab
  if (base === '/doctor/') return true // Preserve all existing authorized patient-detail tools.
  const tabs = base === '/patient/' ? workflowTabs : imagingTabs
  return tabs.some(item => item.path === menuTab)
}

export const formatDate = (value: string) =>
  new Date(value).toLocaleString('zh-CN', { hour12: false })

export const sexLabels: Record<string, string> = {
  female: '女',
  male: '男',
  other: '其他',
  unknown: '未说明'
}

export function parseWorkflowPath(pathname: string) {
  const segments = pathname.split('/').filter(Boolean)
  const index = segments[1]?.toLowerCase() === 'patient' ? 1 : -1
  const patientId =
    index >= 1 && segments[index + 1]
      ? segments[index + 1]
      : ''
  const tab = patientId
    ? segments[index + 2] || 'profile'
    : segments[1] || 'workspace'
  return { patientId, tab: tab.toLowerCase() }
}

export function tabLabel(tab: string) {
  if (tab === patientListTab.path) return patientListTab.label
  if (tab === 'stage2') return '第二阶段建档'
  if (tab === 'stage3') return '第三阶段随访康复'
  if (tab === 'viewer') return '病理阅片与标注'
  if (tab === 'ocr') return '报告文字提取'
  return workflowTabs.find((item) => item.path === tab)?.label || '工作台'
}

export type CurrentPatient = Workflow['patient'] & {
  diseaseStage: DiseaseStage
  lesionType: LesionType
  followupPlans: FollowupPlan[]
  patientFeedback: PatientFeedback[]
  recurrenceRisk: RecurrenceRisk
}

export function patientDisplayName(patient: {
  id: string
  name?: string | null
}) {
  return patient.name || `仿真患者 ${patient.id.slice(0, 8)}`
}

export function patientBasePath(base: string, patientId: string) {
  return `${base}patient/${patientId}/`
}
