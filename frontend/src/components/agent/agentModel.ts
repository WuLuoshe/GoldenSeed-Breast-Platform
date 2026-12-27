import { canOpenTab, patientBasePath, roleBase } from '../../layouts/workflowConfig'

export type QueryMode = 'patient' | 'kb' | 'combined'
export type Tool = LegacyTool | 'search_knowledge_base'
export type Intent = 'auto' | LegacyTool
export type LegacyTool = 'get_patient_overview' | 'get_clinical_profile' | 'get_pathology_review'
  | 'get_triage_status' | 'get_followup_status' | 'get_care_timeline'
const tabs = ['profile', 'reports', 'screening', 'followup', 'timeline', 'viewer', 'appointments'] as const
type Tab = typeof tabs[number]
export type Scope = { workspaceTab?: string; role: string; patientRole: boolean; patientId: string; localDemo: boolean }
export type AgentStatus = {
  kb_enabled?: boolean
  kb_doc_count?: number | null
  kb_llm_enabled?: boolean
  enabled: boolean
  mode: 'deterministic' | 'llm_enhanced'
  llm_configured: boolean
  disclaimer: string
  tools: { name: Tool; label: string; roles: string[] }[]
  patient_id: string | null
  snapshot_id: string | null
  review_status: 'pending_review' | 'clinician_signed' | null
  is_initialized: boolean | null
}
export type AgentQuery = {
  workspace_tab?: string
  request_id: string
  patient_id?: string | null
  question: string
  expected_snapshot_id?: string
  query_mode?: 'auto' | QueryMode
  intent?: Intent
}
export type Confidence = 'high' | 'medium' | 'low'
export type ReasoningStep = { step: string; status: 'done' | 'skipped' | 'fallback'; summary: string }
export type AgentResponse = {
  suggested_prompts?: string[] | null
  confidence?: Confidence | null
  confidence_reason?: string | null
  reasoning_trace?: ReasoningStep[] | null
  router_source?: 'legacy' | 'hybrid' | null
  request_id: string
  patient_id: string | null
  snapshot_id: string | null
  mode: 'kb' | 'single_tool' | 'multi_tool' | 'refusal'
  tools: Tool[]
  source: 'deterministic' | 'llm'
  fallback_reason?: string | null
  answer: string
  sections: { title: string; body: string; citation_ids: string[] }[]
  citations: {
    id: string; tool: Tool; source_type: string; source_id: string
    excerpt?: string | null; locator?: string | null; source_url?: string | null
    kb_scope?: 'public' | 'clinical_staff' | null; doc_id?: string | null
    fields: string[]; label: string; observed_at?: string | null
  }[]
  navigation: { tab: Tab; label: string; reason?: string | null }[]
  guardrail: { decision: 'pass' | 'refuse'; code?: string | null; redactions: string[]; manual_review_required: boolean }
  disclaimer: string
  generated_at: string
}
export type Turn = { question: string; response?: AgentResponse; pendingSnapshot?: string | null }

export function confidenceLabel(c: Confidence) {
  return c === 'high' ? '高置信度' : c === 'medium' ? '中置信度' : '需核实'
}

export function reasoningStepLabel(step: string) {
  switch (step) {
    case 'analyze_query': return '解析问题'
    case 'plan_evidence': return '规划依据'
    case 'execute_and_crosscheck': return '核对证据'
    case 'synthesize': return '生成回答'
    case 'self_verify': return '自查'
    default: return '其他步骤'
  }
}

export function buildQuery(mode: QueryMode, request_id: string, question: string, patientId: string, snapshot: string | null, workspaceTab?: string): AgentQuery {
  const context = workspaceTab?.trim() ? { workspace_tab: workspaceTab.trim() } : {}
  if (mode === 'kb') return { ...context, request_id, question, query_mode: 'kb', intent: 'auto' }
  if (!patientId || !snapshot) throw new Error(unavailable)
  return { ...context, request_id, question, patient_id: patientId, expected_snapshot_id: snapshot, intent: 'auto',
    ...(mode === 'combined' ? { query_mode: 'combined' as const } : {}) }
}

export function kbQuickQuestions(role: string) {
  return ['乳腺癌术后随访有哪些注意事项？', '化疗期间饮食要注意什么？',
    role === 'patient' ? '乳腺结节 BI-RADS 分级是什么意思？' : '如何理解 BI-RADS 分级？']
}
// Display hints only. The server selects the prompt and tools.
const profiles: Record<string, [string, QueryMode, ...string[]]> = {
  workspace: ['健康概览', 'patient', '随访计划是否完整？', '有哪些资料缺口？'],
  patients: ['患者管理', 'patient', '当前病例有哪些资料缺口？'],
  profile: ['健康档案', 'patient', '核对档案完整性', '哪些字段待复核？'],
  screening: ['检查与评估', 'patient', '分诊与复核状态如何？', '哪些检查待复核？'],
  reports: ['检查报告', 'combined', '病理复核记录有哪些？', '报告与档案是否一致？'],
  treatment: ['诊疗管理', 'patient', '当前诊疗阶段有哪些记录？', '有哪些治疗相关待办？'],
  followup: ['随访管理', 'patient', '随访计划是否完整？', '下次复查如何安排？'],
  timeline: ['诊疗时间线', 'patient', '最近有哪些诊疗记录？'],
  appointments: ['就诊安排', 'patient', '有哪些预约？'],
  messages: ['医患沟通', 'patient', '沟通前需要准备什么？'],
  education: ['健康科普', 'kb', '术后随访有哪些注意事项？', 'BI-RADS 是什么？'],
  notifications: ['消息通知', 'patient', '有哪些待办？'],
  account: ['个人中心', 'patient', '如何保护隐私？'],
  viewer: ['病理阅片', 'patient', '切片记录是否完整？'],
  ocr: ['报告提取', 'patient', '报告记录是否完整？']
}

function profile(role: string, tab?: string) {
  if (!tab || !canOpenTab(role, tab) || (role === 'patient' && ['stage2', 'stage3', 'patients'].includes(tab))) return
  const key = tab === 'stage2' ? 'treatment' : tab === 'stage3' ? 'followup' : tab
  return Object.prototype.hasOwnProperty.call(profiles, key) ? profiles[key] : undefined
}

export function workspaceLabel(role: string, tab?: string) {
  return profile(role, tab)?.[0]
}

export function initialMode({ role, patientId, workspaceTab }: Scope): QueryMode {
  return patientId ? profile(role, workspaceTab)?.[1] ?? 'patient' : 'kb'
}

const patientTabQuestions: Record<string, string[]> = {
  workspace: ['我的下一步是什么？', '我的随访安排', '最近有哪些记录？'],
  profile: ['我的健康档案有哪些记录？', '有哪些待医生确认的说明？'],
  screening: ['我的检查记录有哪些？', '我的下一步是什么？'],
  reports: ['我的检查与报告记录有哪些？', '最近有哪些记录？']
}

export function quickQuestions(role: string, mode: QueryMode = 'patient', workspaceTab?: string) {
  const hints = profile(role, workspaceTab)
  if (hints && (mode !== 'kb' || workspaceTab === 'education')) {
    if (role === 'patient' && workspaceTab && Object.prototype.hasOwnProperty.call(patientTabQuestions, workspaceTab)) {
      return patientTabQuestions[workspaceTab]
    }
    return hints.slice(2)
  }
  if (mode === 'kb') return kbQuickQuestions(role)
  switch (role) {
    case 'patient': return ['我的下一步是什么？', '我的随访安排', '最近有哪些记录？', '哪些情况需要尽快联系医生？']
    case 'screener': return ['核对当前病例资料完整性', '查看分诊与复核状态', '随访计划是否完整？', '最近记录时间线']
    case 'clinician':
    case 'admin': return ['综合梳理当前病例', '有哪些需要人工复核的冲突？', '随访计划是否完整？', '查看病理与分型依据']
    default: return []
  }
}

export function resolveNavigation(role: string, patientId: string, tab: string) {
  if (!patientId || !tabs.some(value => value === tab) || !canOpenTab(role, tab)) return null
  return patientBasePath(roleBase(role), patientId) + tab
}

export const citationTabs: Record<LegacyTool, Tab> = {
  get_patient_overview: 'profile', get_clinical_profile: 'profile', get_pathology_review: 'reports',
  get_triage_status: 'screening', get_followup_status: 'followup', get_care_timeline: 'timeline'
}
export const citationTab = (tool: Tool) => tool === 'search_knowledge_base' ? undefined : citationTabs[tool]
export const statusLabel = (mode?: AgentStatus['mode']) => mode === 'llm_enhanced' ? 'LLM 增强' : '离线规则'
export const scopeKey = ({ role, patientId, localDemo }: Scope) => JSON.stringify([role, patientId, localDemo])
export function beginRequest(sequence: { current: number }) {
  const id = ++sequence.current
  return () => isCurrent(sequence, id)
}

export function turnsForSnapshot<T extends Turn & { mode?: QueryMode }>(turns: T[], snapshot?: string | null) {
  return turns.filter(turn => turn.mode === 'kb' ||
    (snapshot && (turn.response ? turn.response.snapshot_id : turn.pendingSnapshot) === snapshot))
}

export function completeTurn<T extends Turn>(history: T[], pending: T, completed: T): T[] {
  return history.map(turn => turn === pending ? completed : turn)
}

export const isCurrent = (sequence: { current: number }, request: number) => sequence.current === request
export const demoMessage = '本地演示模式暂不支持证据助手'
export const patientMessage = '请先打开一位患者档案'
export const unavailable = '证据助手暂不可用，请稍后重试'

export const dragThreshold = 6
export const launcherMargin = 8

// 位移超过阈值才算拖动，否则视为点击
export const isDrag = (dx: number, dy: number) => Math.hypot(dx, dy) > dragThreshold

// 把悬浮入口限制在视口内，四周留安全边距
export function clampLauncher(left: number, top: number, width: number, height: number,
  viewportWidth: number, viewportHeight: number, margin = launcherMargin) {
  const maxLeft = Math.max(margin, viewportWidth - width - margin)
  const maxTop = Math.max(margin, viewportHeight - height - margin)
  return { left: Math.min(Math.max(margin, left), maxLeft), top: Math.min(Math.max(margin, top), maxTop) }
}

export const panelMinWidth = 360
export const panelMinHeight = 420
export type PanelBox = { left: number; top: number; width: number; height: number }
export type ResizeDir = 'n' | 's' | 'e' | 'w' | 'ne' | 'nw' | 'se' | 'sw'

// 视口不足以容纳常规最小尺寸时，优先保证整窗可见。
export function clampPanelBox(box: PanelBox, viewportWidth: number, viewportHeight: number,
  margin = launcherMargin): PanelBox {
  const maxWidth = Math.max(0, viewportWidth - margin * 2)
  const maxHeight = Math.max(0, viewportHeight - margin * 2)
  const width = Math.min(Math.max(panelMinWidth, box.width), maxWidth)
  const height = Math.min(Math.max(panelMinHeight, box.height), maxHeight)
  const left = Math.min(Math.max(margin, box.left), Math.max(margin, viewportWidth - width - margin))
  const top = Math.min(Math.max(margin, box.top), Math.max(margin, viewportHeight - height - margin))
  return { left, top, width, height }
}

// 八方向调整：拉左边/上边时固定右边/底边，到最小值后不再缩小
export function resizePanelBox(box: PanelBox, dir: ResizeDir, dx: number, dy: number,
  viewportWidth: number, viewportHeight: number, margin = launcherMargin): PanelBox {
  const maxWidth = Math.max(panelMinWidth, viewportWidth - margin * 2)
  const maxHeight = Math.max(panelMinHeight, viewportHeight - margin * 2)
  let { left, top, width, height } = box
  if (dir.includes('e')) {
    width = Math.min(Math.max(panelMinWidth, box.width + dx), maxWidth,
      Math.max(panelMinWidth, viewportWidth - margin - box.left))
  }
  if (dir.includes('w')) {
    const right = box.left + box.width
    width = Math.min(Math.max(panelMinWidth, box.width - dx), maxWidth,
      Math.max(panelMinWidth, right - margin))
    left = right - width
  }
  if (dir.includes('s')) {
    height = Math.min(Math.max(panelMinHeight, box.height + dy), maxHeight,
      Math.max(panelMinHeight, viewportHeight - margin - box.top))
  }
  if (dir.includes('n')) {
    const bottom = box.top + box.height
    height = Math.min(Math.max(panelMinHeight, box.height - dy), maxHeight,
      Math.max(panelMinHeight, bottom - margin))
    top = bottom - height
  }
  return clampPanelBox({ left, top, width, height }, viewportWidth, viewportHeight, margin)
}
