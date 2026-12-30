import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it, vi } from 'vitest'
import { CareCopilotView } from '../src/components/agent/CareCopilot'
import { confidenceLabel, reasoningStepLabel, type AgentResponse, type ReasoningStep } from '../src/components/agent/agentModel'

const base: AgentResponse = {
  request_id: 'x', patient_id: null, snapshot_id: null, mode: 'kb', tools: ['search_knowledge_base'],
  source: 'deterministic', answer: '说明', generated_at: '', disclaimer: '',
  guardrail: { decision: 'pass', redactions: [], manual_review_required: false },
  sections: [{ title: '资料明细', body: '内容', citation_ids: ['1'] }],
  citations: [{ id: '1', tool: 'search_knowledge_base', source_type: 'kb_chunk', source_id: 'x',
    label: '参考资料', fields: [], source_url: 'https://example.org/docs' }],
  navigation: [{ tab: 'profile', label: '打开档案' }]
}

function chat(fields: Partial<AgentResponse> = {}) {
  return renderToStaticMarkup(<CareCopilotView role="clinician" patientRole={false} localDemo={false}
    patientId="" open mobile={false} busy={false} draft="" error="" retry=""
    status={{ enabled: true, kb_enabled: true, mode: 'deterministic', llm_configured: false, disclaimer: '',
      tools: [], patient_id: null, snapshot_id: null, review_status: null, is_initialized: null }}
    onToggle={vi.fn()} onDraft={vi.fn()} onSend={vi.fn()} onNavigate={vi.fn()}
    turns={[{ question: '随访', response: { ...base, ...fields } }]}/>)
}

it('renders at most three distinct suggestions and suppresses them on refusal', () => {
  const suggested_prompts = ['追问甲', '', '追问甲', '追问乙', '追问丙', '追问丁']
  const html = chat({ suggested_prompts })
  expect(html).toContain('按 Tab 填入第一条推荐问题')
  expect(chat({ suggested_prompts, mode: 'refusal' })).not.toContain('按 Tab')
  expect(chat({ suggested_prompts: [] })).not.toContain('按 Tab')
  expect(html.match(/追问./g)).toEqual(['追问甲', '追问乙', '追问丙'])
  expect(chat({ suggested_prompts: null })).not.toContain('猜你想问')
  expect(chat({ suggested_prompts, mode: 'refusal' })).not.toContain('追问甲')
  expect(chat({ suggested_prompts, guardrail: { ...base.guardrail, decision: 'refuse' } })).not.toContain('追问甲')
})

const steps = ['analyze_query', 'plan_evidence', 'execute_and_crosscheck', 'synthesize', 'self_verify']
const labels = ['解析问题', '规划依据', '核对证据', '生成回答', '自查']

it('labels confidence levels and reasoning steps', () => {
  expect((['high', 'medium', 'low'] as const).map(confidenceLabel)).toEqual(['高置信度', '中置信度', '需核实'])
  expect(steps.map(reasoningStepLabel)).toEqual(labels)
})

it.each([['high', '高置信度'], ['medium', '中置信度'], ['low', '需核实']] as const)(
  'renders an accessible %s badge', (confidence, label) => {
    const html = chat({ confidence, confidence_reason: '核对结果' })
    expect(html).toContain(`class="bc-copilot-confidence" data-confidence="${confidence}" title="核对结果"`)
    expect(html).toContain(`aria-label="${label}，核对结果">${label}</span>`)
    expect(chat({ confidence })).toContain(`data-confidence="${confidence}" aria-label="${label}">${label}</span>`)
  })

it.each(['answer', 'mode', 'guardrail'])('renders a collapsed trace with evidence gated by %s', scenario => {
  const refused = scenario !== 'answer'
  const trace: ReasoningStep[] = steps.map((step, i) => ({
    step, summary: '摘要' + i,
    status: refused && (i === 1 || i === 2) ? 'skipped' : !refused && i === 4 ? 'fallback' : 'done'
  }))
  const html = chat({
    mode: scenario === 'mode' ? 'refusal' : 'kb',
    guardrail: { ...base.guardrail, decision: scenario === 'guardrail' ? 'refuse' : 'pass' },
    reasoning_trace: trace
  })
  const items = trace.map((s, i) =>
    `<li data-status="${s.status}"><b>${labels[i]}</b><span>${s.summary}</span></li>`).join('')
  expect(html).toContain(`<details class="bc-copilot-reasoning"><summary>推理步骤</summary><ol>${items}</ol></details>`)
  if (refused) {
    expect(html).toContain('无法回答')
    expect(html).not.toMatch(/资料明细|参考资料|打开档案|<a href=/)
  } else {
    expect(html).toContain('href="https://example.org/docs"')
  }
})

it('keeps legacy markup for omitted, null and empty metadata', () => {
  const legacy = chat()
  expect(legacy).toContain('<small data-llm="false">规则生成</small><p>说明</p><details><summary>查看依据明细</summary>')
  expect(legacy).not.toMatch(/bc-copilot-confidence|bc-copilot-reasoning|推理步骤/)
  expect(chat({ confidence: null, reasoning_trace: null })).toBe(legacy)
  expect(chat({ reasoning_trace: [], confidence_reason: '核对结果', router_source: 'legacy' })).toBe(legacy)
})
