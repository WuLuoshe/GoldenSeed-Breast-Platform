import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, expect, it, vi } from 'vitest'
import { KbPanelView } from '../src/components/agent/KbPanel'
import type { KbDocument, KbInsights } from '../src/components/agent/kbModel'
import { fetchKbDocuments, fetchKbInsights, updateKbDocument, uploadKbFiles } from '../src/services/kbApi'

const doc: KbDocument = {
  id: 'a', title: '复诊', scope: 'public', tags: ['随访'], source_type: 'file', created_at: '2026-01-01',
  chunk_count: 1, char_count: 5, created_by_role: 'admin', can_delete: true
}
const insights: KbInsights = {
  total: 201, by_scope: {}, by_source: {}, top_tags: [{ tag: '内部标签', count: 2 }],
  missing_kb_total: 3, missing_kb_by_tab: []
}
const props = { docs: [doc], localDemo: false, role: 'admin' }

it('offers staff facets, insights, batch upload, pagination and permitted edits', () => {
  const html = renderToStaticMarkup(<KbPanelView {...props} insights={insights} total={201}
    docs={[doc, { ...doc, id: 'b', can_delete: false }]} initialSource="file" facets={{ tag: '内部标签' }}/>)
  expect(html).toMatch(/共 201 份文档.*待补盲区 3 次/)
  expect(html).toContain('全部来源')
  expect(html).toMatch(/aria-pressed="true">内部标签/)
  expect(html).toContain('multiple=')
  expect(html.match(/>编辑</g)).toHaveLength(1)
  expect(html).toContain('加载更多')
})

it('limits patient tags to public documents and hides staff data', () => {
  const html = renderToStaticMarkup(<KbPanelView {...props} role="patient" insights={insights}
    docs={[doc, { ...doc, id: 'b', scope: 'clinical_staff', tags: ['医护标签'] }]}/>)
  expect(html).toContain('>随访</button>')
  expect(html).not.toMatch(/盲区|内部标签|医护标签|编辑|加载更多/)
})

it('shows escaped document previews below search hits without list pagination', () => {
  const html = renderToStaticMarkup(<KbPanelView {...props} total={201}
    hits={[{ ...doc, doc_id: doc.id, chunk_id: 'c', snippet: '匹配', locator: '页', score: 1 }]}
    detail={{ ...doc, chunks: [{ chunk_id: 'd', locator: '段', ordinal: 1, preview: '<摘录>', char_count: 4 }] }}/>)
  expect(html).toMatch(/匹配.*查看所属文档.*&lt;摘录&gt;/)
  expect(html).not.toContain('加载更多')
})

function mockApi() {
  vi.stubGlobal('sessionStorage', { getItem: () => JSON.stringify({ access_token: 'token' }) })
  const request = vi.fn().mockImplementation(async () => Response.json(doc))
  vi.stubGlobal('fetch', request)
  return request
}
afterEach(() => { vi.unstubAllGlobals() })

it('appends filters after pagination and sends encoded PATCH and insights requests', async () => {
  const request = mockApi()
  await fetchKbDocuments({ scope: 'public', q: 'a b', limit: 100, offset: 200, tag: 'x&y', source_type: 'file' })
  const body = { title: '修改', tags: [], scope: 'public', content: '正文', confirm_no_phi: true } as const
  await updateKbDocument('a/b', { ...body, tags: [] })
  await fetchKbInsights()
  expect(request.mock.calls.map(([url, init]) => [url, init.method])).toEqual([
    ['/v1/kb/documents?scope=public&q=a+b&limit=100&offset=200&tag=x%26y&source_type=file', 'GET'],
    ['/v1/kb/documents/a%2Fb', 'PATCH'], ['/v1/kb/insights', 'GET']
  ])
  expect(JSON.parse(request.mock.calls[1][1].body)).toEqual(body)
})

it('continues sequential uploads after PHI rejection and summarizes partial success', async () => {
  const request = mockApi()
  vi.stubGlobal('FileReader', class {
    result = 'data:text/plain;base64,YQ=='
    onload = () => {}
    readAsDataURL() { this.onload() }
  })
  let pending = 0
  let peak = 0
  request.mockImplementation(async (_, init) => {
    peak = Math.max(peak, ++pending)
    await new Promise(resolve => setTimeout(resolve, 1))
    pending--
    return JSON.parse(init.body).filename === 'b.txt'
      ? Response.json({ detail: { code: 'KB_PHI_DETECTED' } }, { status: 422 }) : Response.json(doc)
  })
  const files = ['a.txt', 'b.txt', 'c.txt'].map(name => new File(['a'], name))
  expect(await uploadKbFiles(files, { scope: 'public', tags: [], confirm_no_phi: true })).toEqual({
    success: 2, notice: '成功 2 份，失败 1 份（b.txt：资料疑似包含个人隐私信息，请脱敏后再导入）'
  })
  expect(peak).toBe(1)
})

it('stops the batch when the account changes during file reading', async () => {
  const request = mockApi()
  vi.stubGlobal('FileReader', class {
    result = 'data:text/plain;base64,YQ=='
    onload = () => {}
    readAsDataURL() {
      vi.stubGlobal('sessionStorage', { getItem: () => JSON.stringify({ access_token: 'new' }) })
      this.onload()
    }
  })
  const result = await uploadKbFiles(['a.txt', 'b.txt'].map(name => new File(['a'], name)),
    { scope: 'public', tags: [], confirm_no_phi: true })
  expect(request).not.toHaveBeenCalled()
  expect(result.success).toBe(0)
  expect(result.notice).toContain('b.txt：未上传')
})

it('preserves a new login after an old 401 and retains non-JSON error status', async () => {
  const request = mockApi()
  const removeItem = vi.fn()
  request.mockImplementationOnce(async () => {
    vi.stubGlobal('sessionStorage', { getItem: () => JSON.stringify({ access_token: 'new' }), removeItem })
    return new Response('expired', { status: 401 })
  })
  await expect(fetchKbDocuments({})).rejects.toMatchObject({ status: 401 })
  expect(removeItem).not.toHaveBeenCalled()
  request.mockResolvedValueOnce(new Response('too large', { status: 413 }))
  await expect(fetchKbDocuments({})).rejects.toMatchObject({ status: 413 })
})
