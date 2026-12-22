import { useEffect, useRef, useState } from 'react'
import type { Ref } from 'react'
import { ChatCircleText, PaperPlaneRight, X } from '@phosphor-icons/react'
import { useNavigate } from 'react-router-dom'
import { roles } from '../../layouts/workflowConfig'
import { fetchAgentStatus, queryAgent, staleSnapshot } from '../../services/agentApi'
import {
  buildQuery, citationTab, confidenceLabel, demoMessage, isCurrent, patientMessage, quickQuestions,
  reasoningStepLabel, resolveNavigation, scopeKey, statusLabel, unavailable, initialMode, workspaceLabel
} from './agentModel'
import type { AgentResponse, AgentStatus, QueryMode, Scope, Turn } from './agentModel'
import { MemoryPanel } from './MemoryPanel'
import { fetchMemoryStatus, sendFeedback } from '../../services/memoryApi'
import type { MemoryStatus } from '../../services/memoryApi'
import { KbPanel } from './KbPanel'
import { kbDisclaimer, safeHttpUrl, scopeLabels } from './kbModel'
import '../../styles/care-copilot.css'

type ChatTurn = Turn & { workspaceTab?: string; mode?: QueryMode }
type Rating = 'pending' | 'sent' | 'failed'
type ViewProps = Scope & {
  mode?: QueryMode
  onMode?: (mode: QueryMode) => void
  onKbChanged?: () => void
  open: boolean
  mobile: boolean
  busy: boolean
  status?: AgentStatus
  turns: ChatTurn[]
  memory?: MemoryStatus
  draft: string
  error: string
  retry: string
  onToggle: () => void
  onDraft: (value: string) => void
  onSend: (question: string) => void
  onNavigate: (path: string) => void
  launcher?: Ref<HTMLButtonElement>
  input?: Ref<HTMLTextAreaElement>
  close?: Ref<HTMLButtonElement>
  messages?: Ref<HTMLDivElement>
}

function Answer({ response: r, view, rating, rate }: {
  response: AgentResponse; view: ViewProps; rating?: Rating; rate: (signal: 'helpful' | 'needs_review') => void
}) {
  const refused = r.mode === 'refusal' || r.guardrail.decision === 'refuse'
  function link(key: string, tab: string | undefined, label: string, title?: string) {
    const path = tab && resolveNavigation(view.role, view.patientId, tab)
    return path
      ? <button key={key} title={title} onClick={() => view.onNavigate(path)}>{label}</button>
      : <span key={key} title={title}>{label}</span>
  }
  return <article className="bc-copilot-answer" data-review={refused || r.guardrail.manual_review_required}>
    <small data-llm={r.source === 'llm'}>{r.source === 'llm' ? 'LLM 润色' : '规则生成'}</small>
    {r.fallback_reason && <small>已回退规则生成</small>}
    {r.confidence != null && <span className="bc-copilot-confidence" data-confidence={r.confidence}
      title={r.confidence_reason || undefined} aria-label={[confidenceLabel(r.confidence), r.confidence_reason].filter(Boolean).join('，')}>
      {confidenceLabel(r.confidence)}
    </span>}
    {refused && <strong>无法回答 · {r.guardrail.code}</strong>}
    {r.guardrail.manual_review_required && <strong>需人工复核</strong>}
    <p>{r.answer}</p>
    {!!r.reasoning_trace?.length && <details className="bc-copilot-reasoning">
      <summary>推理步骤</summary>
      <ol>{r.reasoning_trace.map(s => <li key={s.step} data-status={s.status}>
        <b>{reasoningStepLabel(s.step)}</b><span>{s.summary}</span>
      </li>)}</ol>
    </details>}
    {!refused && <>
      {r.sections.length > 0 && <details>
        <summary>查看依据明细</summary>
        {r.sections.map((s, i) => <div key={i}>
          <b>{s.title}</b> {s.citation_ids.map(id => '[' + id + ']').join(' ')}
          <p>{s.body}</p>
        </div>)}
      </details>}
      <div className="bc-copilot-links">
        {r.citations.map(c => {
          const label = '[' + c.id + '] ' + c.label
          if (view.status?.kb_enabled !== true || c.source_type !== 'kb_chunk') {
            return link(c.id, citationTab(c.tool), label, [c.source_type, c.source_id, c.fields.join(', ')].join(' / '))
          }
          const url = safeHttpUrl(c.source_url)
          return <details key={c.id} className="bc-copilot-kb-cite">
            <summary>{label}</summary>
            <p>{c.excerpt}</p>
            <span>{c.kb_scope ? scopeLabels[c.kb_scope] : c.locator}</span> {url && <a href={url} target="_blank" rel="noopener noreferrer">查看来源</a>}
          </details>
        })}
        {r.navigation.map(n => link(n.tab, n.tab, n.label + ' →', n.reason || undefined))}
      </div>
      {view.memory?.enabled === true && <div className="bc-feedback">
        <button disabled={rating === 'pending' || rating === 'sent'} onClick={() => rate('helpful')}>有帮助</button>
        <button disabled={rating === 'pending' || rating === 'sent'} onClick={() => rate('needs_review')}>需核对</button>
        <span role="status">{rating === 'sent' ? '已记录' : rating === 'failed' ? '未记录，可重试' : ''}</span>
      </div>}
    </>}
  </article>
}

export function CareCopilotView(v: ViewProps) {
  const [view, setView] = useState<'chat' | 'kb' | 'memory'>('chat')
  const [ratings, setRatings] = useState<Record<string, Rating>>({})
  const label = workspaceLabel(v.role, v.workspaceTab)
  const memoryEnabled = v.memory?.enabled === true
  const kbEnabled = v.status?.kb_enabled === true
  const tabs = { chat: '问答', kb: '知识库', memory: '记忆' } as const
  const active = (view === 'kb' && !kbEnabled) || (view === 'memory' && !memoryEnabled) ? 'chat' : view
  async function rate(turn: ChatTurn, signal: 'helpful' | 'needs_review') {
    if (!turn.response) return
    const { request_id, tools } = turn.response
    const update = (value: Rating) => setRatings(previous => ({ ...previous, [request_id]: value }))
    update('pending')
    try {
      await sendFeedback({ signal, request_id, tools, workspace_tab: turn.workspaceTab, query_mode: turn.mode })
      update('sent')
    } catch {
      update('failed')
    }
  }
  const mode = kbEnabled ? v.mode ?? (v.patientId ? 'patient' : 'kb') : 'patient'
  const reason = v.localDemo ? demoMessage : !v.patientId && mode !== 'kb' ? patientMessage : v.status?.enabled === false ? unavailable : ''
  const disabled = Boolean(reason || v.busy)
  const review = v.status?.review_status
  return <>
    <button className="bc-copilot-launcher" ref={v.launcher} aria-expanded={v.open}
      aria-controls="bc-copilot" onClick={v.onToggle}><ChatCircleText size={21}/>乳护智伴</button>
    {v.open && <>
      {v.mobile && <div className="bc-copilot-backdrop" onClick={v.onToggle}/>}
      <aside id="bc-copilot" className="bc-copilot-panel" role="dialog"
        aria-label="乳护智伴证据助手" aria-modal={v.mobile}>
        <div className="bc-copilot-head">
          <b>乳护智伴 · 证据助手</b>
          {v.status && <small data-llm={v.status.mode === 'llm_enhanced'}>{statusLabel(v.status.mode)}</small>}
          <button ref={v.close} aria-label="关闭乳护智伴" onClick={v.onToggle}><X size={20}/></button>
        </div>
        {(kbEnabled || memoryEnabled) && <div className="bc-copilot-tabs" role="tablist" aria-label="助手功能">
          {(Object.keys(tabs) as (keyof typeof tabs)[]).map(key =>
            (key === 'chat' || (key === 'kb' ? kbEnabled : memoryEnabled)) &&
            <button key={key} role="tab" className="bc-copilot-tab"
              aria-selected={active === key} onClick={() => setView(key)}>{tabs[key]}</button>)}
        </div>}
        {active === 'memory' && v.memory ? <MemoryPanel role={v.role} status={v.memory}/> :
          active === 'kb' ? <KbPanel role={v.role} localDemo={v.localDemo} onChanged={v.onKbChanged}/> : <>
        {kbEnabled && <div className="bc-copilot-modes" role="group" aria-label="问答范围">
          {(['patient', 'kb', 'combined'] as const).map((value, i) => <button key={value}
            aria-pressed={mode === value} disabled={v.busy || (!v.patientId && value !== 'kb')}
            onClick={() => v.onMode?.(value)}>{['档案', '知识库', '联合'][i]}</button>)}
        </div>}
        <div className="bc-copilot-context">
          {label && <small>{mode === 'kb' && roles[v.role] + ' · '}{label}视角</small>}
          {mode === 'kb' ? '仅检索知识库，不读取患者档案' : <>{roles[v.role]} · {v.patientRole ? '本人档案' : v.patientId ? <span title={v.patientId}>档案 {v.patientId.slice(0, 8)}</span> : '未选择患者'}
          {review && (review === 'clinician_signed' ? ' · 已由医生复核' : ' · 待医生复核')}
          {!reason && (v.status?.snapshot_id ? ' · 已获取快照' : ' · 等待同步')}</>}
        </div>
        <div className="bc-copilot-messages" ref={v.messages} aria-live="polite" aria-busy={v.busy}>
          {reason || <>
            <div className="bc-copilot-links">
              {quickQuestions(v.role, mode, v.workspaceTab).map(q => <button key={q} disabled={disabled} onClick={() => v.onSend(q)}>{q}</button>)}
            </div>
            {v.turns.map((turn, i) => <div key={i}>
              <p className="bc-copilot-question">{turn.question}</p>
              {turn.response && <Answer response={turn.response} view={v} rating={ratings[turn.response.request_id]} rate={signal => rate(turn, signal)}/>}
            </div>)}
            {v.error && <p role="alert">{v.error}</p>}
            {v.retry && <button disabled={disabled} onClick={() => v.onSend(v.retry)}>重新提问</button>}
          </>}
        </div>
        <div className="bc-copilot-compose">
          {v.busy && <div role="status">{mode === 'patient' ? '正在核对已保存记录…' : '正在检索依据…'}</div>}
          <textarea ref={v.input} aria-label="向乳护智伴提问" placeholder={mode === 'patient' ? '询问已保存的记录' : mode === 'combined' ? '联合档案与知识库提问' : '向知识库提问'} rows={2}
            disabled={disabled} maxLength={1000} value={v.draft} onChange={e => v.onDraft(e.target.value)}
            onKeyDown={e => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault()
                v.onSend(v.draft)
              }
            }}/>
          <button disabled={disabled || !v.draft.trim()} onClick={() => v.onSend(v.draft)}>发送 <PaperPlaneRight/></button>
          <footer>{mode !== 'patient' ? kbDisclaimer : v.patientRole ? '仅整理您的已保存记录，不提供诊断或用药建议；如有不适请及时联系医生或就医。'
            : '仅整理已保存的科研演示记录，不提供诊断、处方或治疗建议；请以医生复核为准。'}</footer>
        </div>
        </>}
      </aside>
    </>}
  </>
}

export function handleEscape(key: string, close: () => void) {
  if (key === 'Escape') close()
}

export default function CareCopilot(scope: Scope) {
  return <ScopedCopilot key={scopeKey(scope)} {...scope}/>
}

function ScopedCopilot(scope: Scope) {
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [activated, setActivated] = useState(false)
  const [mobile, setMobile] = useState(false)
  const [busy, setBusy] = useState(false)
  const [draft, setDraft] = useState('')
  const [turns, setTurns] = useState<ChatTurn[]>([])
  const [memory, setMemory] = useState<MemoryStatus>()
  const [status, setStatus] = useState<AgentStatus>()
  const [error, setError] = useState('')
  const [retry, setRetry] = useState('')
  const launcher = useRef<HTMLButtonElement>(null)
  const close = useRef<HTMLButtonElement>(null)
  const input = useRef<HTMLTextAreaElement>(null)
  const messages = useRef<HTMLDivElement>(null)
  const sequence = useRef(0)
  const { patientId, localDemo } = scope

  const [selected, setSelected] = useState<QueryMode>(() => initialMode(scope))
  const mode = status?.kb_enabled === true ? selected : 'patient'

  function dismiss() {
    setOpen(false)
    launcher.current?.focus()
  }

  useEffect(() => {
    if (!open) return
    const media = window.matchMedia('(max-width: 700px)')
    const resize = () => setMobile(media.matches)
    resize()
    function keydown(e: KeyboardEvent) {
      if (e.isComposing) return
      handleEscape(e.key, dismiss)
      if (!media.matches || e.key !== 'Tab') return
      const controls = close.current?.closest('aside')?.querySelectorAll<HTMLElement>(
        'button:enabled, textarea:enabled, input:enabled, select:enabled, summary, a[href]')
      const visible = controls && Array.from(controls).filter(el => el.getClientRects().length)
      if (!visible?.length) return
      const first = visible[0], last = visible[visible.length - 1]
      if (document.activeElement === (e.shiftKey ? first : last)) {
        e.preventDefault()
        ;(e.shiftKey ? last : first).focus()
      }
    }
    document.addEventListener('keydown', keydown)
    media.addEventListener('change', resize)
    return () => {
      document.removeEventListener('keydown', keydown)
      media.removeEventListener('change', resize)
    }
  }, [open])

  useEffect(() => {
    if (!open) return
    if (!input.current || input.current.disabled) close.current?.focus()
    else input.current?.focus()
  }, [open, busy])

  useEffect(() => {
    if (messages.current) messages.current.scrollTop = messages.current.scrollHeight
  }, [open, turns, error])

  useEffect(() => {
    if (!open || localDemo) return
    let active = true
    setMemory(undefined)
    fetchMemoryStatus().then(next => {
      if (active && next.enabled === true) setMemory(next)
    }).catch(() => { if (active) setMemory(undefined) })
    return () => { active = false }
  }, [open, localDemo])

  async function refresh(id: number) {
    const next = await fetchAgentStatus(patientId || undefined)
    if (isCurrent(sequence, id)) setStatus(next)
    return next
  }

  useEffect(() => {
    if (!activated || localDemo) return
    const id = ++sequence.current
    setBusy(true)
    setError('')
    setStatus(undefined)
    refresh(id).catch(e => {
      if (isCurrent(sequence, id)) setError(e.message)
    }).finally(() => {
      if (isCurrent(sequence, id)) setBusy(false)
    })
    return () => { sequence.current++ }
  }, [activated, localDemo, patientId])

  async function send(value: string) {
    const question = value.trim()
    const kbOnly = mode === 'kb'
    if (!question || busy || (!kbOnly && !patientId) || localDemo) return
    const id = ++sequence.current
    setBusy(true)
    setError('')
    setRetry('')
    try {
      const current = status && (kbOnly || status.snapshot_id) ? status : await refresh(id)
      if (!isCurrent(sequence, id)) return
      if (!current.enabled || (!kbOnly && !current.snapshot_id)) throw new Error(unavailable)
      const request_id = crypto.randomUUID()
      setTurns(previous => [...previous, { question }])
      if (value === draft) setDraft('')
      const response = await queryAgent(buildQuery(mode, request_id, question, patientId, current.snapshot_id, scope.workspaceTab))
      if (!isCurrent(sequence, id)) return
      if (response.request_id !== request_id || (!kbOnly &&
        (response.patient_id !== current.patient_id || response.snapshot_id !== current.snapshot_id))) throw new Error(unavailable)
      setTurns(previous => [...previous.slice(0, -1), { question, response, mode, workspaceTab: scope.workspaceTab?.trim() || undefined }])
    } catch (failure) {
      if (!isCurrent(sequence, id)) return
      const e = failure as Error & { status?: number; code?: string }
      setError(e.message)
      setRetry(question)
      if (!kbOnly && staleSnapshot(e)) {
        setStatus(undefined)
        try { await refresh(id) } catch {
          if (isCurrent(sequence, id)) setError(e.message + '。' + unavailable)
        }
      }
    } finally {
      if (isCurrent(sequence, id)) setBusy(false)
    }
  }

  return <CareCopilotView {...scope} {...{ open, mobile, busy, draft, turns, status, memory, error, retry, launcher, close, input, messages }}
    mode={mode} onMode={next => {
      if (next === mode) return
      setSelected(next)
      setDraft('')
      setTurns([])
      setError('')
      setRetry('')
    }}
    onKbChanged={() => { void refresh(sequence.current).catch(() => undefined) }}
    onDraft={setDraft} onSend={send} onToggle={() => {
      if (open) return dismiss()
      setActivated(true)
      setOpen(true)
    }}
    onNavigate={path => { navigate(path); if (mobile) dismiss() }}/>
}
