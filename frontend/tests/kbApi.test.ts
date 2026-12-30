import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import * as api from '../src/services/kbApi'
import { fetchAgentStatus, queryAgent } from '../src/services/agentApi'
import { buildQuery } from '../src/components/agent/agentModel'

const fetchMock = vi.fn()
const base = { scope: 'public', tags: ['科普'], confirm_no_phi: true } as const
beforeEach(() => {
  vi.stubGlobal('sessionStorage', { getItem: () => JSON.stringify({ access_token: 'token' }) })
  vi.stubGlobal('fetch', fetchMock.mockReset().mockImplementation(async () => Response.json({ deleted: true })))
})
afterEach(() => { vi.unstubAllGlobals() })

it('lists, previews, searches and deletes via authenticated JSON', async () => {
  await api.fetchKbDocuments({ scope: 'public', q: 'a b', limit: 10, offset: 0 })
  await api.fetchKbDocument('a/b')
  await api.searchKb({ query: '随访', scopes: ['public'] })
  expect(await api.deleteKbDocument('a/b')).toEqual({ deleted: true })
  expect(fetchMock.mock.calls.map(([url, init]) => [url, init.method])).toEqual([
    ['/v1/kb/documents?scope=public&q=a+b&limit=10&offset=0', 'GET'], ['/v1/kb/documents/a%2Fb', 'GET'],
    ['/v1/kb/search', 'POST'], ['/v1/kb/documents/a%2Fb', 'DELETE']
  ])
  expect(JSON.parse(fetchMock.mock.calls[2][1].body)).toEqual({ query: '随访', scopes: ['public'] })
})
it('encodes FileReader output as JSON and posts all three source types', async () => {
  vi.stubGlobal('FileReader', class {
    result = 'data:text/plain;base64,YQ=='
    onload = () => {}
    readAsDataURL() { this.onload() }
  })
  const common = { ...base, tags: [...base.tags] }
  const content_base64 = await api.fileBase64(new File(['a'], 'a.txt'))
  await api.addKbFile({ ...common, filename: 'a.txt', content_base64 })
  await api.addKbNote({ ...common, title: '标题', content: '内容' })
  await api.addKbUrl({ ...common, url: 'https://example.org' })
  for (const [i, type] of ['file', 'note', 'url'].entries()) {
    const [url, init] = fetchMock.mock.calls[i]
    expect(url).toBe('/v1/kb/documents/' + type)
    expect(init).toMatchObject({ method: 'POST', headers: { Authorization: 'Bearer token', 'Content-Type': 'application/json' } })
    expect(JSON.parse(init.body)).toMatchObject(common)
  }
  expect(JSON.parse(fetchMock.mock.calls[0][1].body).content_base64).toBe('YQ==')
})
it('rejects invalid uploads before reading', async () => {
  await expect(api.fileBase64(new File(['a'], 'a.exe'))).rejects.toThrow('请选择')
  await expect(api.fileBase64(new File([new Uint8Array(2097153)], 'a.pdf'))).rejects.toThrow('2 MiB')
})
it.each([{ localDemo: true, access_token: 'token' }, { access_token: 'demo-fallback-x' }])('blocks demo sessions %j', async session => {
  vi.stubGlobal('sessionStorage', { getItem: () => JSON.stringify(session) })
  await expect(api.fetchKbDocuments()).rejects.toThrow('本地演示模式暂不支持知识库')
  expect(fetchMock).not.toHaveBeenCalled()
})
it.each([[415, 'KB_PDF_PARSER_MISSING', 'PDF 解析组件未安装'], [409, 'KB_DUPLICATE', '相同内容'],
  [403, 'UNKNOWN', '无权操作']] as const)('maps %i %s', async (status, code, message) => {
  fetchMock.mockResolvedValueOnce(Response.json({ detail: { code } }, { status }))
  await expect(api.fetchKbDocuments()).rejects.toThrow(message)
})
it('omits all record context in KB mode and binds both record modes to the snapshot', async () => {
  await fetchAgentStatus()
  expect(fetchMock.mock.calls[0][0]).toBe('/v1/agent/status')
  for (const mode of ['kb', 'patient', 'combined'] as const) {
    await queryAgent(buildQuery(mode, 'id', '问题', 'p', 'snapshot'))
  }
  const common = { request_id: 'id', question: '问题', intent: 'auto' }
  const bound = { ...common, patient_id: 'p', expected_snapshot_id: 'snapshot' }
  expect(fetchMock.mock.calls.slice(1).map(([, init]) => JSON.parse(init.body))).toEqual([
    { ...common, query_mode: 'kb' }, bound, { ...bound, query_mode: 'combined' }
  ])
  expect(() => buildQuery('combined', 'id', '问题', 'p', null)).toThrow()
})
