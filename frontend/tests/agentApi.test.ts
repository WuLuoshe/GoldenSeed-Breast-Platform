import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { fetchAgentStatus, queryAgent } from '../src/services/agentApi'

const fetchMock = vi.fn()
const body = { request_id: 'request-01', question: '我的下一步是什么？', patient_id: 'p', expected_snapshot_id: 'a'.repeat(64), intent: 'auto' } as const
beforeEach(() => {
  vi.stubGlobal('sessionStorage', { getItem: () => JSON.stringify({ access_token: 'token' }) })
  vi.stubGlobal('fetch', fetchMock.mockReset())
})
afterEach(() => { vi.unstubAllGlobals() })

it('sends authenticated GET and strict JSON POST', async () => {
  fetchMock.mockResolvedValueOnce(Response.json({ enabled: true })).mockResolvedValueOnce(Response.json({ answer: 'ok' }))
  expect(await fetchAgentStatus('p')).toEqual({ enabled: true })
  expect(await queryAgent(Object.assign({}, body, { extra: true }))).toEqual({ answer: 'ok' })
  expect(fetchMock).toHaveBeenNthCalledWith(1, '/v1/agent/status?patient_id=p', expect.objectContaining({
    method: 'GET', headers: { Authorization: 'Bearer token' }
  }))
  expect(fetchMock).toHaveBeenNthCalledWith(2, '/v1/agent/query', expect.objectContaining({
    method: 'POST', headers: { Authorization: 'Bearer token', 'Content-Type': 'application/json' }
  }))
  expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual(body)
})
it.each([
  [409, 'AGENT_STALE_SNAPSHOT', '档案已更新，请刷新后重新提问'],
  [409, 'AGENT_SNAPSHOT_CHANGED', '档案已更新，请刷新后重新提问'],
  [403, 'AGENT_TOOL_FORBIDDEN', '当前身份无法查看该内部评估'],
  [404, 'NOT_FOUND', '患者档案不存在或无权访问'],
  [422, 'AGENT_PATIENT_REQUIRED', '请先打开一位患者档案'],
  [503, 'NOT_READY', '证据助手暂不可用，请稍后重试']
] as const)('maps %i %s', async (status, code, message) => {
  fetchMock.mockResolvedValue(Response.json({ detail: { code } }, { status }))
  await expect(queryAgent(body)).rejects.toMatchObject({ status, code, message })
})
it('maps network failures', async () => {
  fetchMock.mockRejectedValue(new TypeError('offline'))
  await expect(fetchAgentStatus()).rejects.toThrow('证据助手暂不可用，请稍后重试')
})
it.each([{ localDemo: true, access_token: 'token' }, { access_token: 'demo-fallback-test' }])('blocks demo sessions', async session => {
  vi.stubGlobal('sessionStorage', { getItem: () => JSON.stringify(session) })
  await expect(fetchAgentStatus()).rejects.toThrow('本地演示模式')
  await expect(queryAgent(body)).rejects.toThrow('本地演示模式')
  expect(fetchMock).not.toHaveBeenCalled()
})
