import { expect, it } from 'vitest'
import { beginRequest, completeTurn, turnsForSnapshot, type AgentResponse } from '../src/components/agent/agentModel'

it('ignores a late page and its completion after a new filter starts', async () => {
  const sequence = { current: 0 }
  const updates: string[] = []
  async function load(page: string) {
    const current = beginRequest(sequence)
    await Promise.resolve()
    if (current()) updates.push(page, 'done')
  }
  await Promise.all([load('old'), load('new')])
  expect(updates).toEqual(['new', 'done'])
})

it('drops pending and stale patient answers and prompts, preserving independent KB answers', () => {
  const response = (snapshot_id: string | null) => ({ snapshot_id, suggested_prompts: ['follow up'] } as AgentResponse)
  const kb = { question: 'kb', mode: 'kb' as const, response: response(null) }
  const fresh = { question: 'fresh', mode: 'patient' as const, response: response('new') }
  const history = [kb, fresh, { question: 'old', mode: 'combined' as const, response: response('old') }, { question: 'pending' }]
  expect(turnsForSnapshot(history, null)).toEqual([kb])
  expect(turnsForSnapshot(history, 'new')).toEqual([kb, fresh])
})

it('keeps the in-flight turn during a same-snapshot refresh without losing the preceding answer', () => {
  const answered = { question: 'first', response: { snapshot_id: 'a' } as AgentResponse }
  const pending = { question: 'second', mode: 'combined' as const, pendingSnapshot: 'a' }
  const history = [answered, pending]
  expect(turnsForSnapshot(history, 'a')).toEqual(history)
  expect(turnsForSnapshot(history, 'b')).toEqual([])
  expect(turnsForSnapshot(history, null)).toEqual([])
  const completed = { ...answered, question: 'second' }
  expect(completeTurn(turnsForSnapshot(history, 'a'), pending, completed)).toEqual([answered, completed])
  const retry = { ...pending }
  expect(completeTurn([answered, retry], pending, completed)).toEqual([answered, retry])
  expect(completeTurn(turnsForSnapshot(history, 'b'), pending, completed)).toEqual([])
})
