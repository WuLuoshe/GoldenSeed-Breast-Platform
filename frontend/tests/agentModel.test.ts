import { expect, it } from 'vitest'
import { quickQuestions, resolveNavigation, scopeKey, isCurrent, statusLabel } from '../src/components/agent/agentModel'
import { agentError } from '../src/services/agentApi'

it('limits shortcuts by role', () => {
  expect(quickQuestions('patient').join()).not.toMatch(/病理|分型|冲突/)
  expect(quickQuestions('clinician')).toEqual(quickQuestions('admin'))
  expect(quickQuestions('screener')).not.toEqual(quickQuestions('admin'))
  expect(quickQuestions('patient')).toHaveLength(4)
})
it.each([
  ['clinician', 'profile', '/doctor/patient/p/profile'],
  ['patient', 'followup', '/patient/patient/p/followup'],
  ['screener', 'screening', '/imaging/patient/p/screening'],
  ['patient', 'viewer', null], ['screener', 'followup', null], ['admin', '../other', null]
])('resolves %s %s', (role, tab, expected) => expect(resolveNavigation(role, 'p', tab)).toBe(expected))
it('changes the React reset key and rejects late requests', () => {
  const scope = { role: 'admin', patientRole: false, patientId: 'p', localDemo: false }
  expect(scopeKey(scope)).not.toBe(scopeKey({ ...scope, patientId: 'q' }))
  expect(scopeKey(scope)).not.toBe(scopeKey({ ...scope, role: 'clinician' }))
  expect(isCurrent({ current: 2 }, 1)).toBe(false)
  expect(isCurrent({ current: 2 }, 2)).toBe(true)
})
it('labels modes and conflicts', () => {
  expect(statusLabel('deterministic')).toBe('离线规则')
  expect(statusLabel('llm_enhanced')).toBe('LLM 增强')
  expect(agentError({ status: 409, code: 'AGENT_SNAPSHOT_CHANGED' })).toBe('档案已更新，请刷新后重新提问')
})
