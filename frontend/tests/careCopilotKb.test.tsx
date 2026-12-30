import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it, vi } from 'vitest'
import { CareCopilotView } from '../src/components/agent/CareCopilot'
import { KbPanelView } from '../src/components/agent/KbPanel'
import type { AgentResponse, AgentStatus } from '../src/components/agent/agentModel'
import type { KbDocument } from '../src/components/agent/kbModel'

function chat(kb_enabled?: boolean, response?: AgentResponse) {
  const status: AgentStatus = { kb_enabled, enabled: true, mode: 'deterministic', llm_configured: false,
    disclaimer: '', tools: [], patient_id: null, snapshot_id: null, review_status: null, is_initialized: null }
  return renderToStaticMarkup(<CareCopilotView role="clinician" patientRole={false} localDemo={false}
    patientId="" open mobile={false} busy={false} draft="" error="" retry="" status={status}
    onToggle={vi.fn()} onDraft={vi.fn()} onSend={vi.fn()} onNavigate={vi.fn()}
    turns={response ? [{ question: '随访', response }] : []}/>)
}
it.each([false, undefined])('keeps the legacy drawer for %s', enabled => {
  const html = chat(enabled)
  expect(html).not.toMatch(/知识库|tablist/)
  expect(html).toMatch(/<textarea[^>]*disabled/)
})
it('enables KB chat without a patient', () => {
  const html = chat(true)
  expect(html).toContain('role="tablist"')
  expect(html).toMatch(/aria-pressed="true"[^>]*>知识库/)
  expect(html).toMatch(/disabled=""[^>]*>档案.*disabled=""[^>]*>联合/)
  expect(html).not.toMatch(/<textarea[^>]*disabled|请先打开/)
  expect(html).toContain('化疗期间饮食')
})
const doc: KbDocument = { id: '1', scope: 'public', title: '随访', source_type: 'note', tags: [],
  chunk_count: 1, char_count: 10, created_at: '2026-01-01', created_by_role: 'admin', can_delete: true }
it('keeps patient previews read-only even for a deletable document', () => {
  const html = renderToStaticMarkup(<KbPanelView role="patient" localDemo={false}
    docs={[doc, { ...doc, id: '2', scope: 'clinical_staff', title: '内部' }]}
    detail={{ ...doc, chunks: [{ chunk_id: 'a', ordinal: 1, locator: '第一段', preview: '<img>', char_count: 5 }] }}/>)
  expect(html).toContain('公共科普库 · 只读')
  expect(html).toContain('搜索知识库')
  expect(html).toContain('&lt;img&gt;')
  expect(html).not.toMatch(/内部|删除|添加文档|<select|checkbox/)
})
it.each([['note', '<textarea'], ['file', '.pdf,.docx,.md,.txt'], ['url', 'type="url"']] as const)(
  'requires acknowledgement for staff %s', (initialSource, control) => {
    const html = renderToStaticMarkup(<KbPanelView role="screener" localDemo={false} initialSource={initialSource}
      docs={[doc, { ...doc, id: '2', can_delete: false }]}/>)
    for (const text of ['全部', '公共科普库', '医护专业库', '粘贴文本', '上传文件', '导入网页', control]) expect(html).toContain(text)
    expect(html).toMatch(/type="checkbox"[^>]*required/)
    expect(html).toContain('我确认内容不含患者姓名、住院号、联系方式等个人信息')
    expect(html).toMatch(/disabled="">添加文档/)
    expect(html.match(/>删除</g)).toHaveLength(1)
  })
it('escapes excerpts and links only safe sources', () => {
  const html = chat(true, {
    request_id: 'x', patient_id: null, snapshot_id: null, mode: 'kb', tools: ['search_knowledge_base'],
    source: 'deterministic', answer: '说明', sections: [], navigation: [], generated_at: '', disclaimer: '',
    guardrail: { decision: 'pass', redactions: [], manual_review_required: false },
    citations: ['https://example.org/docs', 'javascript:alert(1)', 'https://', 'data:text/html,test'].map((source_url, i) =>
      ({ id: String(i), label: '资料', tool: 'search_knowledge_base', source_type: 'kb_chunk', source_id: 'x',
        fields: [], excerpt: '<script>', locator: '第 1 页', source_url }))
  })
  expect(html).toContain('<details class="bc-copilot-kb-cite"><summary>[0] 资料')
  expect(html).toContain('&lt;script&gt;')
  expect(html).toContain('第 1 页')
  expect(html.match(/<a href=/g)).toHaveLength(1)
  expect(html).toContain('href="https://example.org/docs" target="_blank" rel="noopener noreferrer"')
  expect(html).not.toContain('javascript:')
})
