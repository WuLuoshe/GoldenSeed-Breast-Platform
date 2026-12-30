import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { MouseEvent as ReactMouseEvent, PointerEvent as ReactPointerEvent, Ref } from 'react'
import { ChatCircleText, Minus, PaperPlaneRight, X } from '@phosphor-icons/react'
import { useNavigate } from 'react-router-dom'
import { roleBase, roles } from '../../layouts/workflowConfig'
import { fetchAgentStatus, queryAgent, staleSnapshot } from '../../services/agentApi'
import {
  beginRequest, completeTurn, turnsForSnapshot, buildQuery, citationTab, clampLauncher, clampPanelBox, confidenceLabel, demoMessage, isCurrent, isDrag, launcherMargin,
  patientMessage, quickQuestions, reasoningStepLabel, resolveNavigation, resizePanelBox, scopeKey, statusLabel, unavailable,
  initialMode, workspaceLabel
} from './agentModel'
import type { PanelBox, ResizeDir } from './agentModel'
import type { AgentResponse, AgentStatus, QueryMode, Scope, Turn } from './agentModel'
import { PreferencesPanel } from './PreferencesPanel'
import { fetchMemoryStatus, sendFeedback } from '../../services/memoryApi'
import type { MemoryStatus } from '../../services/memoryApi'
import { KbPanel } from './KbPanel'
import { kbDisclaimer, safeHttpUrl, scopeLabels } from './kbModel'
import { CopilotMenu } from './CopilotMenu'
import type { MenuEntry } from './CopilotMenu'
import { isCopilotHidden, onCopilotVisibilityChange, setCopilotHidden } from './copilotPrefs'
import copilotIp from '../../assets/copilot-ip.png'
import '../../styles/care-copilot.css'

// IP 形象：透明背景，统一用于启动按钮、面板头部与欢迎区；加载失败时回退到气泡图标。
function IpMark({ size, className = '', alt = '' }: { size: number; className?: string; alt?: string }) {
  const [failed, setFailed] = useState(false)
  if (failed) {
    return <span className={'bc-copilot-ip-fallback ' + className} role={alt ? 'img' : undefined}
      aria-label={alt || undefined} aria-hidden={alt ? undefined : true}
      style={{ width: size, height: size }}><ChatCircleText size={Math.round(size * 0.55)}/></span>
  }
  return <img className={'bc-copilot-ip ' + className} src={copilotIp} alt={alt} width={size} height={size}
    draggable={false} decoding="async" onDragStart={event => event.preventDefault()}
    onError={() => setFailed(true)}/>
}

type ChatTurn = Turn & { workspaceTab?: string; mode?: QueryMode }
type Rating = 'pending' | 'sent' | 'failed'
export type PanelTab = 'chat' | 'kb' | 'memory'

// 悬浮入口拖动：window 级 pointer 监听 + 视口夹取；位移不超过阈值时仍视为点击
function launcherSize(element: HTMLButtonElement | null) {
  const size = window.innerWidth <= 700 ? 68 : 86
  return { width: element?.offsetWidth || size, height: element?.offsetHeight || size }
}

export function restoreLauncher(anchor: { x: number; y: number }, element: HTMLButtonElement | null) {
  const { width, height } = launcherSize(element)
  return clampLauncher(anchor.x * Math.max(1, window.innerWidth - width),
    anchor.y * Math.max(1, window.innerHeight - height), width, height,
    window.innerWidth, window.innerHeight, launcherMargin)
}

function useLauncherDrag(hidden: boolean, external?: Ref<HTMLButtonElement>) {
  const node = useRef<HTMLButtonElement>(null)
  const drag = useRef<{ id: number; x: number; y: number; left: number; top: number; moved: boolean } | null>(null)
  const preferredPosition = useRef<{ x: number; y: number } | null>(null)
  const skipUntil = useRef(0)
  const initialised = useRef(false)
  const [pos, setPos] = useState<{ left: number; top: number }>()
  const [moving, setMoving] = useState(false)

  function clamp(left: number, top: number) {
    const { width, height } = launcherSize(node.current)
    return clampLauncher(left, top, width, height,
      window.innerWidth, window.innerHeight, launcherMargin)
  }

  function remember(left: number, top: number) {
    const { width, height } = launcherSize(node.current)
    preferredPosition.current = {
      x: left / Math.max(1, window.innerWidth - width),
      y: top / Math.max(1, window.innerHeight - height)
    }
  }

  useEffect(() => {
    function onResize() {
      const anchor = preferredPosition.current
      if (!anchor) return
      const next = restoreLauncher(anchor, node.current)
      remember(next.left, next.top)
      setPos(next)
    }
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])

  useEffect(() => {
    if (hidden || !moving) return
    function move(event: PointerEvent) {
      const current = drag.current
      if (!current || current.id !== event.pointerId) return
      const dx = event.clientX - current.x
      const dy = event.clientY - current.y
      if (!current.moved && !isDrag(dx, dy)) return
      current.moved = true
      const next = clamp(current.left + dx, current.top + dy)
      remember(next.left, next.top)
      setPos(next)
    }
    const element = node.current
    function stop(event: Event) {
      const current = drag.current
      if (!current || ('pointerId' in event && current.id !== event.pointerId)) return
      if (element?.hasPointerCapture?.(current.id)) element.releasePointerCapture(current.id)
      drag.current = null
      setMoving(false)
      if (current?.moved) skipUntil.current = Date.now() + 400
    }
    element?.addEventListener('lostpointercapture', stop)
    window.addEventListener('blur', stop)
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', stop)
    window.addEventListener('pointercancel', stop)
    return () => {
      element?.removeEventListener('lostpointercapture', stop)
      window.removeEventListener('blur', stop)
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', stop)
      window.removeEventListener('pointercancel', stop)
      drag.current = null
      setMoving(false)
    }
  }, [moving, hidden])

  useLayoutEffect(() => {
    if (hidden || !node.current || !preferredPosition.current) return
    const next = restoreLauncher(preferredPosition.current, node.current)
    remember(next.left, next.top)
    setPos(next)
  }, [hidden])

  function attach(next: HTMLButtonElement | null) {
    node.current = next
    if (typeof external === 'function') external(next)
    else if (external) (external as { current: HTMLButtonElement | null }).current = next
  }

  useLayoutEffect(() => {
    const next = node.current
    // 首次挂载把 right/bottom 换算成 left/top，后续只维护 left/top
    if (next && !initialised.current) {
      const rect = next.getBoundingClientRect()
      if (rect.width && rect.height) {
        initialised.current = true
        remember(rect.left, rect.top)
        setPos({ left: rect.left, top: rect.top })
      }
    }
  })

  function onPointerDown(event: ReactPointerEvent<HTMLButtonElement>) {
    if (event.button !== 0) return
    if (drag.current) return
    const element = event.currentTarget
    try { element.setPointerCapture(event.pointerId) } catch { /* window 监听仍可处理 */ }
    const rect = element.getBoundingClientRect()
    drag.current = { id: event.pointerId, x: event.clientX, y: event.clientY, left: rect.left, top: rect.top, moved: false }
    setPos({ left: rect.left, top: rect.top })
    setMoving(true)
  }

  function onClick(event: ReactMouseEvent<HTMLButtonElement>, toggle: () => void) {
    if (Date.now() < skipUntil.current) {
      event.preventDefault()
      return
    }
    toggle()
  }

  return {
    attach, pos, moving,
    reset: () => { drag.current = null; preferredPosition.current = null; initialised.current = false; setMoving(false); setPos(undefined) },
    onPointerDown, onClick
  }
}

const PANEL_POS_KEY = 'breastcare.copilot.panel'

// 悬浮窗位置与尺寸：统一 left/top/width/height；标题栏拖动移动，边缘与角落调整大小
function usePanelBox(enabled: boolean) {
  const node = useRef<HTMLElement>(null)
  const start = useRef<{ id: number; x: number; y: number; box: PanelBox; dir?: ResizeDir } | null>(null)
  const [box, setBox] = useState<PanelBox | undefined>(() => {
    try {
      const raw = sessionStorage.getItem(PANEL_POS_KEY)
      const value = raw ? JSON.parse(raw) as Partial<PanelBox> : null
      if (value && typeof value.left === 'number' && typeof value.top === 'number'
        && typeof value.width === 'number' && typeof value.height === 'number')
        return { left: value.left, top: value.top, width: value.width, height: value.height }
    } catch {
      /* 读取失败时使用默认位置 */
    }
    return undefined
  })
  const [mode, setMode] = useState<'move' | 'resize' | null>(null)

  useLayoutEffect(() => {
    if (!enabled) return
    const element = node.current
    if (!element) return
    const rect = element.getBoundingClientRect()
    if (!rect.width) return
    setBox(current => clampPanelBox(current ?? { left: rect.left, top: rect.top, width: rect.width, height: rect.height },
      window.innerWidth, window.innerHeight))
  }, [enabled])

  useEffect(() => {
    function onResize() {
      setBox(current => current ? clampPanelBox(current, window.innerWidth, window.innerHeight) : current)
    }
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])

  useEffect(() => {
    if (!enabled || !mode) return
    function move(event: PointerEvent) {
      const current = start.current
      if (!current || current.id !== event.pointerId) return
      const dx = event.clientX - current.x
      const dy = event.clientY - current.y
      if (mode === 'move') {
        if (!isDrag(dx, dy)) return
        setBox(clampPanelBox({ ...current.box, left: current.box.left + dx, top: current.box.top + dy },
          window.innerWidth, window.innerHeight))
        return
      }
      setBox(resizePanelBox(current.box, current.dir ?? 'se', dx, dy, window.innerWidth, window.innerHeight))
    }
    const element = node.current
    function stop(event: Event) {
      const current = start.current
      if (!current || ('pointerId' in event && current.id !== event.pointerId)) return
      if (element?.hasPointerCapture?.(current.id)) element.releasePointerCapture(current.id)
      start.current = null
      setMode(null)
      setBox(value => {
        if (value) {
          try { sessionStorage.setItem(PANEL_POS_KEY, JSON.stringify(value)) } catch { /* 忽略 */ }
        }
        return value
      })
    }
    element?.addEventListener('lostpointercapture', stop)
    window.addEventListener('blur', stop)
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', stop)
    window.addEventListener('pointercancel', stop)
    return () => {
      element?.removeEventListener('lostpointercapture', stop)
      window.removeEventListener('blur', stop)
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', stop)
      window.removeEventListener('pointercancel', stop)
      start.current = null
      setMode(null)
    }
  }, [mode, enabled])

  function attach(next: HTMLElement | null) {
    node.current = next
  }

  function onHeaderPointerDown(event: ReactPointerEvent<HTMLDivElement>) {
    if (event.button !== 0) return
    const target = event.target as HTMLElement
    if (target.closest('button, a, input, textarea, select, label, [role="tab"]')) return
    const element = node.current
    if (!element) return
    if (start.current) return
    try { element.setPointerCapture(event.pointerId) } catch { /* window 监听仍可处理 */ }
    const rect = element.getBoundingClientRect()
    start.current = { id: event.pointerId, x: event.clientX, y: event.clientY,
      box: { left: rect.left, top: rect.top, width: rect.width, height: rect.height } }
    setBox({ left: rect.left, top: rect.top, width: rect.width, height: rect.height })
    setMode('move')
  }

  function onResizeStart(event: ReactPointerEvent<HTMLElement>, dir: ResizeDir) {
    if (event.button !== 0) return
    event.preventDefault()
    event.stopPropagation()
    const element = node.current
    if (!element) return
    if (start.current) return
    try { element.setPointerCapture(event.pointerId) } catch { /* window 监听仍可处理 */ }
    const rect = element.getBoundingClientRect()
    start.current = { id: event.pointerId, x: event.clientX, y: event.clientY, dir,
      box: { left: rect.left, top: rect.top, width: rect.width, height: rect.height } }
    setBox({ left: rect.left, top: rect.top, width: rect.width, height: rect.height })
    setMode('resize')
  }

  function reset() {
    start.current = null
    setMode(null)
    setBox(undefined)
    try { sessionStorage.removeItem(PANEL_POS_KEY) } catch { /* 忽略 */ }
  }

  return { attach, box, moving: mode === 'move', resizing: mode === 'resize', onHeaderPointerDown, onResizeStart, reset }
}
type ViewProps = Scope & {
  mode?: QueryMode
  onMode?: (mode: QueryMode) => void
  onKbChanged?: () => void
  onRetryStatus?: () => void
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
  hidden?: boolean
  tab?: PanelTab
  tabSeq?: number
  resetSeq?: number
  onMenu?: (x: number, y: number) => void
  onMinimize?: () => void
}

export function suggestionAction(draft: string, question: string): 'fill' | 'noop' | 'confirm' {
  const current = draft.trim()
  if (!current) return 'fill'
  return current === question.trim() ? 'noop' : 'confirm'
}

function suggestions(r?: AgentResponse) {
  if (!r || r.mode === 'refusal' || r.guardrail.decision === 'refuse') return []
  return Array.isArray(r.suggested_prompts)
    ? [...new Set(r.suggested_prompts.filter(q => typeof q === 'string' && q.trim() && q.length <= 1000))].slice(0, 3)
    : []
}

function Answer({ response: r, view, rating, rate }: {
  response: AgentResponse; view: ViewProps; rating?: Rating; rate: (signal: 'helpful' | 'needs_review') => void
}) {
  const refused = r.mode === 'refusal' || r.guardrail.decision === 'refuse'
  const prompts = suggestions(r)
  const [pendingPrompt, setPendingPrompt] = useState('')
  const replaceRef = useRef<HTMLButtonElement>(null)
  const activePending = pendingPrompt && suggestionAction(view.draft, pendingPrompt) === 'confirm' ? pendingPrompt : ''
  useEffect(() => {
    if (!view.draft.trim() || view.busy) setPendingPrompt('')
  }, [view.draft, view.busy])
  useEffect(() => {
    if (activePending) replaceRef.current?.focus()
  }, [activePending])
  function focusInput() {
    if (view.input && typeof view.input !== 'function') view.input.current?.focus()
  }
  function pickSuggestion(q: string) {
    const action = suggestionAction(view.draft, q)
    if (action === 'fill') {
      setPendingPrompt('')
      view.onDraft(q)
      focusInput()
    } else if (action === 'noop') {
      setPendingPrompt('')
      focusInput()
    } else {
      setPendingPrompt(q)
    }
  }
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
    {refused && <strong>{r.guardrail.code === 'OUT_OF_SCOPE' ? '超出乳腺专科范围 · ' : ''}无法回答 · {r.guardrail.code}</strong>}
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
      {prompts.length > 0 && <div className="bc-copilot-suggestions" role="group" aria-label="猜你想问">
        <b>猜你想问</b>
        {prompts.map(q => <button type="button" key={q} disabled={view.busy} onClick={() => pickSuggestion(q)}>{q}</button>)}
        {activePending && <div className="bc-copilot-suggestion-confirm" role="group" aria-label="替换草稿确认">
          <span aria-live="polite">当前已有草稿，是否替换为该推荐问题？</span>
          <div className="bc-copilot-suggestion-actions">
            <button type="button" ref={replaceRef} disabled={view.busy} onClick={() => {
              view.onDraft(activePending)
              setPendingPrompt('')
              focusInput()
            }}>替换草稿</button>
            <button type="button" onClick={() => {
              setPendingPrompt('')
              focusInput()
            }}>保留原草稿</button>
          </div>
        </div>}
      </div>}
      {view.memory?.enabled === true && <div className="bc-feedback">
        <button disabled={rating === 'pending' || rating === 'sent'} onClick={() => rate('helpful')}>有帮助</button>
        <button disabled={rating === 'pending' || rating === 'sent'} onClick={() => rate('needs_review')}>需核对</button>
        <span role="status">{rating === 'sent' ? '已记录' : rating === 'failed' ? '未记录，可重试' : ''}</span>
      </div>}
    </>}
  </article>
}

export function CareCopilotView(v: ViewProps) {
  const [view, setView] = useState<PanelTab>(v.tab ?? 'chat')
  const [ratings, setRatings] = useState<Record<string, Rating>>({})
  const drag = useLauncherDrag(!!v.hidden, v.launcher)
  const panelBox = usePanelBox(!v.hidden && v.open && !v.mobile)
  useEffect(() => { if (v.tab) setView(v.tab) }, [v.tab, v.tabSeq])
  useEffect(() => { if (v.resetSeq) { drag.reset(); panelBox.reset() } }, [v.resetSeq])
  const label = workspaceLabel(v.role, v.workspaceTab)
  const memoryEnabled = v.memory?.enabled === true
  const kbEnabled = v.status?.kb_enabled === true
  const tabs = { chat: '问答', kb: '知识库', memory: '个性偏好' } as const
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
  const completion = !disabled && !v.draft && !v.error && !v.retry
    ? suggestions(v.turns.at(-1)?.response)[0] : undefined
  const review = v.status?.review_status
  return <>
    {!v.hidden && <button className="bc-copilot-launcher" ref={drag.attach} aria-label="打开乳护智伴" aria-expanded={v.open}
      aria-controls="bc-copilot" data-dragging={drag.moving || undefined}
      style={drag.pos ? { left: drag.pos.left, top: drag.pos.top, right: 'auto', bottom: 'auto' } : undefined}
      onPointerDown={drag.onPointerDown}
      onContextMenu={event => { event.preventDefault(); v.onMenu?.(event.clientX, event.clientY) }}
      onClick={event => drag.onClick(event, v.onToggle)}><IpMark size={68} className="bc-copilot-ip-launcher" alt="乳护智伴"/></button>}
    {!v.hidden && v.open && <>
      {v.mobile && <div className="bc-copilot-backdrop" onClick={v.onToggle}/>}
      <aside id="bc-copilot" className="bc-copilot-panel" role="dialog" ref={panelBox.attach}
        aria-label="乳护智伴证据助手" aria-modal={v.mobile}
        data-dragging={panelBox.moving || undefined}
        data-resizing={panelBox.resizing || undefined}
        style={!v.mobile && panelBox.box
          ? { left: panelBox.box.left, top: panelBox.box.top, width: panelBox.box.width, height: panelBox.box.height, right: 'auto', bottom: 'auto' }
          : undefined}>
        {!v.mobile && <>{(['n', 's', 'e', 'w', 'ne', 'nw', 'se', 'sw'] as const).map(dir =>
          <span key={dir} className={'bc-copilot-grip bc-copilot-grip-' + dir} aria-hidden="true"
            data-dir={dir} onPointerDown={event => panelBox.onResizeStart(event, dir)}/>)}</>}
        <div className="bc-copilot-head" onPointerDown={v.mobile ? undefined : panelBox.onHeaderPointerDown}>
          <IpMark size={32} className="bc-copilot-ip-head"/>
          <b>乳护智伴 · 证据助手</b>
          {v.status && <small data-llm={v.status.mode === 'llm_enhanced'}>{statusLabel(v.status.mode)}</small>}
          <div className="bc-copilot-head-actions">
            <button type="button" aria-label="收起乳护智伴" onClick={v.onMinimize ?? v.onToggle}><Minus size={18}/></button>
            <button type="button" ref={v.close} aria-label="关闭乳护智伴" onClick={v.onToggle}><X size={20}/></button>
          </div>
        </div>
        {(kbEnabled || memoryEnabled) && <div className="bc-copilot-tabs" role="tablist" aria-label="助手功能">
          {(Object.keys(tabs) as (keyof typeof tabs)[]).map(key =>
            (key === 'chat' || (key === 'kb' ? kbEnabled : memoryEnabled)) &&
            <button key={key} role="tab" className="bc-copilot-tab"
              aria-selected={active === key} onClick={() => setView(key)}>{tabs[key]}</button>)}
        </div>}
        {active === 'memory' && v.memory ? <PreferencesPanel role={v.role} status={v.memory}/> :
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
          {!v.localDemo && !v.status && v.error && !v.retry && v.onRetryStatus ? <>
            <p role="alert">{v.error}</p>
            <button disabled={v.busy} onClick={v.onRetryStatus}>重新加载助手</button>
          </> : reason || <>
            {!v.turns.length && !v.busy && !v.error && <div className="bc-copilot-welcome">
              <IpMark size={96} className="bc-copilot-ip-hero"/>
              <span>有依据的回答，才值得相信</span>
            </div>}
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
          <textarea ref={v.input} aria-label="向乳护智伴提问" placeholder={completion ? '按 Tab 填入第一条推荐问题' : mode === 'patient' ? '询问已保存的记录' : mode === 'combined' ? '联合档案与知识库提问' : '向知识库提问'} rows={2}
            disabled={disabled} maxLength={1000} value={v.draft} onChange={e => v.onDraft(e.target.value)}
            onKeyDown={e => {
              if (completion && e.key === 'Tab' && !e.shiftKey && !e.altKey && !e.ctrlKey && !e.metaKey &&
                !e.nativeEvent.isComposing && !e.currentTarget.value && !e.repeat) {
                e.preventDefault()
                v.onDraft(completion)
                return
              }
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
  const [activation, setActivation] = useState(0)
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
  const retryMode = useRef<QueryMode | undefined>(undefined)
  const { patientId, localDemo } = scope
  const [hidden, setHidden] = useState(isCopilotHidden)
  const [menu, setMenu] = useState<{ x: number; y: number }>()
  const [tab, setTab] = useState<{ value: PanelTab; seq: number }>({ value: 'chat', seq: 0 })
  const [resetSeq, setResetSeq] = useState(0)

  useEffect(() => onCopilotVisibilityChange(() => {
    const next = isCopilotHidden()
    setHidden(next)
    if (next) {
      setOpen(false)
      setMenu(undefined)
    }
  }), [])

  function openTab(value: PanelTab) {
    setTab(previous => ({ value, seq: previous.seq + 1 }))
    if (!status && !busy) setActivation(value => value + 1)
    setOpen(true)
  }

  const menuEntries: MenuEntry[] = [
    { label: open ? '关闭对话面板' : '打开对话面板', hint: '左键轻点', onSelect: () => {
      if (open) dismiss()
      else openTab('chat')
    } },
    'divider',
    { label: '问答 · 循证提问', onSelect: () => openTab('chat') },
    { label: '知识库', onSelect: () => openTab('kb') },
    { label: '个性偏好', onSelect: () => openTab('memory') },
    'divider',
    { label: '恢复默认位置', onSelect: () => { setResetSeq(n => n + 1); launcher.current?.focus() } },
    ...(scope.role === 'clinician' || scope.role === 'admin'
      ? [
          { label: '隐藏悬浮图标', hint: '设置可恢复', onSelect: () => setCopilotHidden(true) },
          'divider' as const,
          { label: '助手设置', hint: '个人设置', onSelect: () => navigate(roleBase(scope.role) + 'account') }
        ]
      : [])
  ]

  const [selected, setSelected] = useState<QueryMode>(() => initialMode(scope))
  const mode = status?.kb_enabled === true ? selected : 'patient'

  // Keep the drawer open during continuous navigation, but discard the old workspace context.
  useLayoutEffect(() => {
    sequence.current++
    retryMode.current = undefined
    setTurns([])
    setDraft('')
    setRetry('')
    setError('')
    setBusy(false)
    setSelected(initialMode(scope))
  }, [scope.workspaceTab])

  function dismiss() {
    setOpen(false)
    launcher.current?.focus()
  }

  useEffect(() => {
    const media = window.matchMedia('(max-width: 700px)')
    const resize = () => setMobile(media.matches)
    resize()
    media.addEventListener('change', resize)
    return () => media.removeEventListener('change', resize)
  }, [])

  useEffect(() => {
    if (!open) return
    function keydown(e: KeyboardEvent) {
      if (e.defaultPrevented || e.isComposing) return
      handleEscape(e.key, dismiss)
      if (!mobile || e.key !== 'Tab') return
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
    return () => document.removeEventListener('keydown', keydown)
  }, [open, mobile])

  const prevOpen = useRef(false)
  useEffect(() => {
    const opening = open && !prevOpen.current
    prevOpen.current = open
    if (!opening) return
    if (!input.current || input.current.disabled) close.current?.focus()
    else input.current?.focus()
  }, [open])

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

  const statusSequence = useRef(0)
  const latestStatus = useRef<AgentStatus | undefined>(undefined)
  async function refresh(id: number) {
    const current = beginRequest(statusSequence)
    const next = await fetchAgentStatus(patientId || undefined)
    if (current() && isCurrent(sequence, id)) {
      latestStatus.current = next
      setStatus(next)
      setTurns(previous => turnsForSnapshot(previous, next.snapshot_id))
    }
    return next
  }

  useEffect(() => {
    if (!activation || localDemo) return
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
  }, [activation, localDemo, patientId, scope.workspaceTab])

  async function send(value: string, overrideMode?: QueryMode) {
    const question = value.trim()
    const intendedMode = overrideMode ?? selected
    const initialKbOnly = (status?.kb_enabled === true ? intendedMode : 'patient') === 'kb'
    if (!question || busy || (!initialKbOnly && !patientId) || localDemo) return
    const id = ++sequence.current
    setBusy(true)
    setError('')
    setRetry('')
    let requestMode: QueryMode = intendedMode
    try {
      const current = status && (initialKbOnly || status.snapshot_id) ? status : await refresh(id)
      if (!isCurrent(sequence, id)) return
      requestMode = current.kb_enabled === true ? intendedMode : 'patient'
      const requestKbOnly = requestMode === 'kb'
      if (!current.enabled || (!requestKbOnly && !current.snapshot_id)) throw new Error(unavailable)
      const request_id = crypto.randomUUID()
      const pending: ChatTurn = { question, mode: requestMode, pendingSnapshot: current.snapshot_id }
      setTurns(previous => [...previous, pending])
      if (value === draft) setDraft('')
      const response = await queryAgent(buildQuery(requestMode, request_id, question, patientId, current.snapshot_id, scope.workspaceTab))
      if (!isCurrent(sequence, id)) return
      if (response.request_id !== request_id || (!requestKbOnly &&
        (response.patient_id !== current.patient_id || response.snapshot_id !== current.snapshot_id ||
          latestStatus.current?.snapshot_id !== current.snapshot_id))) throw new Error(unavailable)
      retryMode.current = undefined
      setTurns(previous => completeTurn(previous, pending, { question, response, mode: requestMode, workspaceTab: scope.workspaceTab?.trim() || undefined }))
    } catch (failure) {
      if (!isCurrent(sequence, id)) return
      const e = failure as Error & { status?: number; code?: string }
      setError(e.message)
      setTurns(previous => previous.at(-1)?.response ? previous : previous.slice(0, -1))
      setDraft(previous => previous || question)
      setRetry(question)
      retryMode.current = requestMode
      if (requestMode !== 'kb' && staleSnapshot(e)) {
        setTurns(previous => turnsForSnapshot(previous, null))
        setStatus(previous => previous && { ...previous, snapshot_id: null })
        try { await refresh(id) } catch {
          if (isCurrent(sequence, id)) setError(e.message + '。' + unavailable)
        }
      }
    } finally {
      if (isCurrent(sequence, id)) setBusy(false)
    }
  }

  return <>
    <CareCopilotView {...scope} {...{ open, mobile, busy, draft, turns, status, memory, error, retry, launcher, close, input, messages }}
    hidden={hidden} tab={tab.value} tabSeq={tab.seq} resetSeq={resetSeq} onMenu={(x, y) => setMenu({ x, y })}
    onMinimize={() => setOpen(false)}
    mode={mode} onMode={next => {
      if (next === mode) return
      retryMode.current = undefined
      setSelected(next)
      setDraft('')
      setTurns([])
      setError('')
      setRetry('')
    }}
    onKbChanged={() => { void refresh(sequence.current).catch(() => undefined) }}
    onRetryStatus={() => setActivation(value => value + 1)}
    onDraft={setDraft} onSend={value => send(value, value === retry ? retryMode.current : undefined)} onToggle={() => {
      if (open) return dismiss()
      if (!status && !busy) setActivation(value => value + 1)
      setOpen(true)
    }}
    onNavigate={path => { navigate(path); if (mobile) dismiss() }}/>
    {menu && <CopilotMenu x={menu.x} y={menu.y} entries={menuEntries} onEscape={() => launcher.current?.focus()} onClose={() => setMenu(undefined)}/>}
  </>
}
