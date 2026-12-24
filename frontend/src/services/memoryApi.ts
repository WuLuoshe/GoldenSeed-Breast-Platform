import { breastApi, readBreastSession } from './breastApi'
import type { QueryMode } from '../components/agent/agentModel'

export type MemoryStatus = {
  enabled: boolean
  backend: string
  readable_banks: string[]
  writable_banks: string[]
  specialty?: {
    role: string
    title: string
    description: string
    practices: { title: string; guidance: string; source: string }[]
  } | null
}
export type MemoryItem = {
  id: string
  bank_id: string
  kind: 'experience' | 'observation' | 'mental_model'
  content: string
  tags: string[]
  version: number
  status: 'active' | 'superseded'
  supersedes_id: string | null
  provenance_ids: string[]
  created_at: string
  updated_at: string
}

async function call<T>(path: string, method = 'GET', body?: unknown) {
  const session = readBreastSession()
  if (session?.localDemo || session?.access_token?.startsWith('demo-fallback-')) throw new Error('本地演示未启用记忆')
  try {
    return await breastApi<T>('/agent/memory' + path, method, body)
  } catch (failure) {
    const { status, code } = (failure || {}) as { status?: number; code?: string }
    const message = code === 'MEMORY_PHI_REJECTED' ? '内容可能包含敏感信息，未保存' : '记忆服务暂不可用，请稍后重试'
    throw Object.assign(new Error(message), { status, code })
  }
}

export const fetchMemoryStatus = () => call<MemoryStatus>('/status')
type Filter = { bank_id?: string; kind?: MemoryItem['kind']; limit?: number; offset?: number }
export function fetchMemoryItems({ bank_id, kind, limit, offset }: Filter = {}) {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries({ bank_id, kind, limit, offset })) {
    if (value !== undefined) params.set(key, String(value))
  }
  return call<{ items: MemoryItem[]; total: number }>('/items' + (params.size ? '?' + params : ''))
}
export const recallMemory = ({ query, bank_ids, limit }: { query: string; bank_ids?: string[]; limit?: number }) =>
  call<unknown>('/recall', 'POST', { query, bank_ids, limit })
export const reflectMemory = (bank_id: string) =>
  call<{ scanned: number; created: number; updated: number }>('/reflect', 'POST', { bank_id, confirm_no_phi: true })
export const deleteMemory = (id: string) => call<{ deleted: true }>('/items/' + encodeURIComponent(id), 'DELETE')

type Feedback = {
  signal: 'helpful' | 'needs_review' | 'wrong_route' | 'too_technical' | 'missing_kb'
  workspace_tab?: string
  query_mode?: QueryMode
  tools?: string[]
  request_id?: string
}
export function sendFeedback({ signal, workspace_tab, query_mode, tools, request_id }: Feedback) {
  return call<unknown>('/feedback', 'POST', { signal, workspace_tab, query_mode, tools, request_id, confirm_no_phi: true })
}

export type Preferences = {
  tone: 'default' | 'warm' | 'direct' | 'teacher'
  length: 'normal' | 'short' | 'full'
  habits: ('plain' | 'steps' | 'evidence' | 'polite')[]
}
export const fetchPreferences = () => call<Preferences>('/preferences')
export const savePreferences = (data: Preferences) => call<Preferences>('/preferences', 'POST', data)
