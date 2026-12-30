import { breastApi, readBreastSession } from './breastApi'
import { demoMessage, patientMessage, unavailable } from '../components/agent/agentModel'
import type { AgentQuery, AgentResponse, AgentStatus } from '../components/agent/agentModel'

type Failure = { status?: number; code?: string }
export function staleSnapshot(error: Failure) {
  return error.status === 409 && ['AGENT_STALE_SNAPSHOT', 'AGENT_SNAPSHOT_CHANGED'].includes(error.code || '')
}

export function agentError(error: Failure) {
  if (staleSnapshot(error)) return '档案已更新，请刷新后重新提问'
  if (error.status === 401) return '登录已过期，请重新登录'
  if (error.status === 404) return '患者档案不存在或无权访问'
  if (error.code === 'AGENT_TOOL_FORBIDDEN') return '当前身份无法查看该内部评估'
  if (error.code === 'AGENT_SIMULATED_ONLY') return '证据助手仅支持仿真患者档案'
  if (error.status === 403) return '当前身份无权执行此操作'
  if (error.code === 'AGENT_PATIENT_REQUIRED') return patientMessage
  if (error.status === 422) return '请检查问题内容和长度'
  return unavailable
}

async function call<T>(path: string, body?: AgentQuery) {
  const session = readBreastSession()
  if (session?.localDemo || session?.access_token.startsWith('demo-fallback-')) throw new Error(demoMessage)
  try {
    return await breastApi<T>(path, body ? 'POST' : 'GET', body)
  } catch (failure) {
    const { status, code } = (failure || {}) as Failure
    throw Object.assign(new Error(agentError({ status, code })), { status, code })
  }
}

export function fetchAgentStatus(patientId?: string) {
  return call<AgentStatus>('/agent/status' + (patientId ? '?patient_id=' + encodeURIComponent(patientId) : ''))
}

export function queryAgent({ request_id, patient_id, question, expected_snapshot_id, query_mode, workspace_tab, intent = 'auto' }: AgentQuery) {
  return call<AgentResponse>('/agent/query', { request_id, patient_id, question, expected_snapshot_id, intent, ...(workspace_tab?.trim() ? { workspace_tab: workspace_tab.trim() } : {}), ...(query_mode === undefined ? {} : { query_mode }) })
}
