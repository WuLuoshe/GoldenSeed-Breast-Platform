import type { ComponentProps } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it, vi } from 'vitest'
import { CareCopilotView, handleEscape, suggestionAction } from '../src/components/agent/CareCopilot'
import type { AgentResponse } from '../src/components/agent/agentModel'

type Props = ComponentProps<typeof CareCopilotView>
function render(overrides: Partial<Props> = {}) {
  const props: Props = {
    role: 'patient', patientRole: true, patientId: 'p', localDemo: false, open: true, mobile: false,
    busy: false, draft: '', turns: [], error: '', retry: '',
    status: { enabled: true, mode: 'deterministic', llm_configured: false, disclaimer: '', tools: [],
      patient_id: 'p', snapshot_id: 'a'.repeat(64), review_status: 'pending_review', is_initialized: true },
    onDraft: vi.fn(), onSend: vi.fn(), onToggle: vi.fn(), onNavigate: vi.fn(), ...overrides
  }
  return renderToStaticMarkup(<CareCopilotView {...props}/>)
}
const response: AgentResponse = {
  request_id: 'request-01', patient_id: 'p', snapshot_id: 'a'.repeat(64), mode: 'single_tool',
  tools: ['get_followup_status'], source: 'deterministic', fallback_reason: 'timeout', answer: '已有记录',
  sections: [{ title: '计划明细', body: '记录正文', citation_ids: ['c1'] }],
  citations: [{ id: 'c1', label: '计划依据', source_type: 'followup_plan', source_id: 'id', fields: ['date'], tool: 'get_followup_status' }],
  navigation: [{ tab: 'followup', label: '查看随访计划' }],
  guardrail: { decision: 'pass', redactions: [], manual_review_required: false }, disclaimer: '', generated_at: ''
}
it('hiding the launcher also hides an open drawer', () => {
  const html = render({ open: true, hidden: true })
  expect(html).not.toContain('role="dialog"')
  expect(html).not.toContain('bc-copilot-launcher')
})

it('links launcher and drawer', () => {
  const html = render({ open: false })
  expect(html).toContain('aria-expanded="false"')
  expect(html).toContain('aria-controls="bc-copilot"')
  expect(html).not.toContain('role="dialog"')
})
it('launcher shows only the IP image with an accessible name', () => {
  const html = render({ open: false })
  expect(html).toContain('aria-label="打开乳护智伴"')
  expect(html).toMatch(/<img class="bc-copilot-ip bc-copilot-ip-launcher"[^>]*alt="乳护智伴"/)
  expect(html).not.toMatch(/bc-copilot-launcher[^>]*>乳护智伴/)
  expect(html).not.toContain('box-shadow: var(--shadow-md)')
})
it('disables native image dragging on the launcher icon', () => {
  const html = render({ open: false })
  expect(html).toMatch(/bc-copilot-ip-launcher"[^>]*draggable="false"/)
})
it('floating window header exposes minimize and close controls', () => {
  const html = render({ open: true })
  expect(html).toContain('class="bc-copilot-head-actions"')
  expect(html).toContain('aria-label="收起乳护智伴"')
  expect(html).toContain('aria-label="关闭乳护智伴"')
  expect(html).not.toContain('data-dragging="true"')
})
it('renders eight resize grips on desktop and none on mobile', () => {
  const desktop = render({ open: true })
  for (const dir of ['n', 's', 'e', 'w', 'ne', 'nw', 'se', 'sw'])
    expect(desktop).toContain(`bc-copilot-grip-${dir}"`)
  expect(desktop.match(/bc-copilot-grip bc-copilot-grip-/g)?.length).toBe(8)
  expect(render({ open: true, mobile: true })).not.toContain('bc-copilot-grip-')
})
it('shows scope, mode, limits, disclaimer and live loading state', () => {
  const html = render({ busy: true, mobile: true })
  for (const text of ['aria-expanded="true"', 'role="dialog"', 'aria-modal="true"', '乳护智伴 · 证据助手',
    '离线规则', '待医生复核', '我的下一步是什么？', '不提供诊断或用药建议', 'maxLength="1000"',
    'aria-live="polite"', 'aria-busy="true"', '正在核对已保存记录…']) expect(html).toContain(text)
})
it.each([['', false, '请先打开一位患者档案'], ['p', true, '本地演示模式暂不支持证据助手']] as const)(
  'disables unavailable contexts %s %s', (patientId, localDemo, copy) => {
    const html = render({ role: 'clinician', patientRole: false, patientId, localDemo, status: undefined })
    expect(html).toContain(copy)
    expect(html).toMatch(/<textarea[^>]*disabled/)
    expect(html).toContain('请以医生复核为准')
  })
it('shows a status retry when no patient is selected and loading the KB capability failed', () => {
  const html = render({ patientId: '', patientRole: false, role: 'clinician', status: undefined,
    error: '状态请求失败', onRetryStatus: vi.fn() })
  expect(html).toContain('状态请求失败')
  expect(html).toContain('重新加载助手')
  expect(html).not.toContain('请先打开一位患者档案')
})
it('shows evidence, links and fallback', () => {
  const html = render({ turns: [{ question: '安排', response }] })
  for (const text of ['已有记录', '查看依据明细', '记录正文', '[c1] 计划依据', '查看随访计划 →', '已回退规则生成']) expect(html).toContain(text)
})
it('suppresses evidence and links on refusal', () => {
  const html = render({ turns: [{ question: '问题', response: { ...response, mode: 'refusal',
    guardrail: { ...response.guardrail, decision: 'refuse', code: 'OUT_OF_SCOPE' } } }] })
  expect(html).toContain('超出乳腺专科范围')
  expect(html).toContain('OUT_OF_SCOPE')
  expect(html).not.toMatch(/计划依据|查看随访计划|记录正文/)
})
it('closes only on Escape', () => {
  const close = vi.fn()
  handleEscape('Enter', close)
  handleEscape('Escape', close)
  expect(close).toHaveBeenCalledTimes(1)
})
it('guards non-empty drafts when picking a suggested prompt', () => {
  expect(suggestionAction('', '下次复查前需要准备哪些资料？')).toBe('fill')
  expect(suggestionAction('   ', '下次复查前需要准备哪些资料？')).toBe('fill')
  expect(suggestionAction(' 下次复查前需要准备哪些资料？ ', '下次复查前需要准备哪些资料？')).toBe('noop')
  expect(suggestionAction('我自己写的草稿', '下次复查前需要准备哪些资料？')).toBe('confirm')
})
it('renders suggested prompt buttons without auto-sending', () => {
  const html = render({
    turns: [{ question: '问题', response: { ...response, suggested_prompts: ['下一问'] } }]
  })
  expect(html).toContain('猜你想问')
  expect(html).toContain('下一问')
  expect(html).not.toContain('bc-copilot-suggestion-confirm')
})
