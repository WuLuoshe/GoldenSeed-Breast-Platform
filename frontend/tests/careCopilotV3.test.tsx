import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { CareCopilotView } from '../src/components/agent/CareCopilot'
import { MemoryPanel } from '../src/components/agent/MemoryPanel'
import { buildQuery, initialMode, quickQuestions, scopeKey, workspaceLabel } from '../src/components/agent/agentModel'
import { queryAgent } from '../src/services/agentApi'
import { deleteMemory, fetchMemoryItems, fetchMemoryStatus, reflectMemory, sendFeedback } from '../src/services/memoryApi'

const scope = { role: 'clinician', patientRole: false, patientId: 'p', localDemo: false }
const memory = { enabled: true, backend: 'local', readable_banks: ['public_education'],
  writable_banks: ['public_education', 'actor:clinician:private'] }
const mock = vi.fn()
beforeEach(() => {
  vi.stubGlobal('sessionStorage', { getItem: () => JSON.stringify({ access_token: 'token' }) })
  vi.stubGlobal('fetch', mock.mockReset().mockImplementation(async () => Response.json({})))
})
afterEach(() => { vi.unstubAllGlobals() })

it.each(['patient', 'combined', 'kb'] as const)('preserves legacy %s and forwards trimmed workspace', async mode => {
  const args = [mode, 'request-01', 'question', 'p', 'snapshot'] as const
  const legacy = buildQuery(...args)
  expect(legacy).not.toHaveProperty('workspace_tab')
  expect(buildQuery(...args, '  ')).toEqual(legacy)
  await queryAgent(buildQuery(...args, ' reports '))
  expect(JSON.parse(mock.mock.calls[0][1].body)).toEqual({ ...legacy, workspace_tab: 'reports' })
})
it('keeps scope stable and respects roles, aliases and KB defaults', () => {
  const reports = { ...scope, workspaceTab: 'reports' }
  expect(scopeKey(reports)).toBe(scopeKey(scope))
  expect(initialMode(reports)).toBe('combined')
  expect(initialMode({ ...reports, patientId: '' })).toBe('kb')
  expect(workspaceLabel('patient', 'viewer')).toBeUndefined()
  expect(workspaceLabel('screener', 'viewer')).toBe('病理阅片')
  expect(quickQuestions('clinician', 'patient', 'stage3')).toEqual(quickQuestions('clinician', 'patient', 'followup'))
  expect(quickQuestions('clinician', 'patient', 'followup')).toContain('下次复查如何安排？')
  expect(quickQuestions('patient', 'kb', 'education')).toContain('BI-RADS 是什么？')
  expect(quickQuestions('patient', 'kb', 'reports')).toEqual(quickQuestions('patient', 'kb'))
  expect(quickQuestions('patient', 'patient', 'reports').join('')).not.toContain('病理复核')
  expect(quickQuestions('patient', 'patient', 'screening').join('')).not.toContain('分诊')
  expect(quickQuestions('patient', 'patient', 'unknown')).toEqual(['我的下一步是什么？', '我的随访安排', '最近有哪些记录？', '哪些情况需要尽快联系医生？'])
})
function drawer(enabled?: boolean) {
  return renderToStaticMarkup(<CareCopilotView {...scope} workspaceTab="followup" open mobile busy={false}
    memory={enabled === undefined ? undefined : { ...memory, enabled }} draft="" retry="" error="" turns={[]}
    onToggle={vi.fn()} onDraft={vi.fn()} onSend={vi.fn()} onNavigate={vi.fn()}/>)
}
it('offers memory without KB only on explicit enablement', () => {
  expect(drawer()).not.toContain('tablist')
  expect(drawer(false)).not.toContain('个性偏好')
  expect(drawer(false)).not.toContain('人设与记忆')
  expect(drawer(true)).toMatch(/问答.*个性偏好.*随访管理视角/)
  expect(mock).not.toHaveBeenCalled()
})
it('isolates patient controls and restricts public writes to admins', () => {
  const panel = (role: string) => renderToStaticMarkup(<MemoryPanel role={role} status={memory}/>)
  expect(panel('patient')).toContain('公共科普 · 只读')
  expect(panel('patient')).not.toMatch(/select|整理经验|删除|textarea/)
  expect(panel('clinician')).not.toContain('public_education')
  expect(panel('admin')).toMatch(/public_education.*整理经验/)
})
it.each([403, 404])('preserves status %i and error code', async status => {
  mock.mockResolvedValueOnce(Response.json({ detail: { code: 'MEMORY_FORBIDDEN' } }, { status }))
  await expect(fetchMemoryStatus()).rejects.toMatchObject({ status, code: 'MEMORY_FORBIDDEN' })
})
it('sends only authenticated feedback metadata even with extra properties', async () => {
  const data = { signal: 'helpful', request_id: 'request-01', tools: ['get_patient_overview'], workspace_tab: 'reports', query_mode: 'combined' } as const
  await sendFeedback({ ...data, tools: [...data.tools], ...{ question: 'private', answer: 'private', note: 'private', patient_id: 'p' } })
  const [url, init] = mock.mock.calls[0]
  expect(url).toBe('/v1/agent/memory/feedback')
  expect(init.headers.Authorization).toBe('Bearer token')
  expect(JSON.parse(init.body)).toEqual({ ...data, confirm_no_phi: true })
})
it('encodes bank filters and confirms reflection without patient data', async () => {
  await fetchMemoryItems({ bank_id: 'actor:a', limit: 10, offset: 0 })
  await reflectMemory('actor:a')
  await deleteMemory('a/b')
  expect(mock.mock.calls[0][0]).toBe('/v1/agent/memory/items?bank_id=actor%3Aa&limit=10&offset=0')
  expect(JSON.parse(mock.mock.calls[1][1].body)).toEqual({ bank_id: 'actor:a', confirm_no_phi: true })
  expect(mock.mock.calls[2][0]).toBe('/v1/agent/memory/items/a%2Fb')
  expect(mock.mock.calls[2][1].method).toBe('DELETE')
})
