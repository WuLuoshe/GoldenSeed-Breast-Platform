import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import type { KeyboardEvent as ReactKeyboardEvent, ReactNode } from 'react'
import { useLocation } from 'react-router-dom'
import { X } from '@phosphor-icons/react'
import Brand from '../Brand'
import WorkspaceSidebar from './WorkspaceSidebar'
import WorkspaceTopbar from './WorkspaceTopbar'
import { DOCTOR_HOME_LABEL, doctorModuleLabel } from '../../data/doctorNavMeta'
import type { DoctorNavKey } from '../../data/doctorNavMeta'

// 布局模式（与 DESIGN.md 已有断点一致）：
// wide   ≥1151px  侧栏 248px，可手动收起为 72px（偏好保存在 sessionStorage）
// mid    951–1150 侧栏固定 72px 图标栏；展开时覆盖在内容上方，不推挤内容
// mobile ≤950px   无常驻侧栏，顶栏菜单按钮打开抽屉
type ShellMode = 'wide' | 'mid' | 'mobile'

const WIDE_QUERY = '(min-width: 1151px)'
const MOBILE_QUERY = '(max-width: 950px)'
const SIDEBAR_KEY = 'breastcare.demo.workspace.sidebar'

function useMediaQuery(query: string): boolean {
  return useSyncExternalStore(
    callback => {
      if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return () => {}
      const list = window.matchMedia(query)
      list.addEventListener('change', callback)
      return () => list.removeEventListener('change', callback)
    },
    () => (typeof window !== 'undefined' && typeof window.matchMedia === 'function' ? window.matchMedia(query).matches : false),
    () => false
  )
}

// 仅保存界面偏好（非敏感，不属于演示会话），读写均容错。
function readCollapsed(): boolean {
  try { return sessionStorage.getItem(SIDEBAR_KEY) === 'collapsed' } catch { return false }
}
function writeCollapsed(value: boolean): void {
  try { sessionStorage.setItem(SIDEBAR_KEY, value ? 'collapsed' : 'expanded') } catch { /* 忽略存储失败 */ }
}

const FOCUSABLE = 'a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])'

type Props = {
  activeKey: DoctorNavKey
  roleLabel: string
  onExit: () => void
  children: ReactNode
}

export default function WorkspaceShell({ activeKey, roleLabel, onExit, children }: Props) {
  const location = useLocation()
  const wide = useMediaQuery(WIDE_QUERY)
  const mobile = useMediaQuery(MOBILE_QUERY)
  const mode: ShellMode = mobile ? 'mobile' : wide ? 'wide' : 'mid'

  const [wideCollapsed, setWideCollapsed] = useState(readCollapsed)
  const [railOverlay, setRailOverlay] = useState(false)
  const [drawerOpen, setDrawerOpen] = useState(false)

  const menuButtonRef = useRef<HTMLButtonElement>(null)
  const drawerRef = useRef<HTMLDivElement>(null)
  const drawerCloseRef = useRef<HTMLButtonElement>(null)

  const activeLabel = activeKey === 'home' ? DOCTOR_HOME_LABEL : doctorModuleLabel(activeKey)
  const railCollapsed = mode === 'wide' ? wideCollapsed : !railOverlay

  // 路由变化（含浏览器后退）后收起抽屉与覆盖层。
  useEffect(() => {
    setDrawerOpen(false)
    setRailOverlay(false)
  }, [location.pathname, location.search])

  // 视口模式变化时，丢弃不适用的临时状态。
  useEffect(() => {
    if (mode !== 'mobile') setDrawerOpen(false)
    if (mode === 'wide') setRailOverlay(false)
  }, [mode])

  // 抽屉打开：锁定背景滚动，焦点进入抽屉。
  useEffect(() => {
    if (!drawerOpen) return
    const previous = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const frame = requestAnimationFrame(() => drawerCloseRef.current?.focus())
    return () => {
      document.body.style.overflow = previous
      cancelAnimationFrame(frame)
    }
  }, [drawerOpen])

  // returnFocus：通过 Esc、遮罩或关闭按钮关闭时，焦点回到菜单按钮；
  // 导航关闭后将焦点移至主内容，同地址导航也需要执行。
  const closeDrawer = useCallback((returnFocus: boolean) => {
    setDrawerOpen(false)
    requestAnimationFrame(() => {
      if (returnFocus) menuButtonRef.current?.focus()
      else document.querySelector<HTMLElement>('main')?.focus({ preventScroll: true })
    })
  }, [])

  function toggleRail() {
    if (mode === 'wide') {
      const next = !wideCollapsed
      setWideCollapsed(next)
      writeCollapsed(next)
    } else {
      setRailOverlay(open => !open)
    }
  }

  function onRailKeyDown(event: ReactKeyboardEvent<HTMLDivElement>) {
    if (event.key === 'Escape' && mode === 'mid' && railOverlay) setRailOverlay(false)
  }

  function onDrawerKeyDown(event: ReactKeyboardEvent<HTMLDivElement>) {
    if (event.key === 'Escape') {
      event.stopPropagation()
      closeDrawer(true)
      return
    }
    if (event.key !== 'Tab' || !drawerRef.current) return
    const nodes = Array.from(drawerRef.current.querySelectorAll<HTMLElement>(FOCUSABLE))
    if (nodes.length === 0) return
    const first = nodes[0]
    const last = nodes[nodes.length - 1]
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault()
      last.focus()
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault()
      first.focus()
    }
  }

  const classes = ['dw-shell', `dw-mode-${mode}`]
  if (mode === 'wide' && wideCollapsed) classes.push('is-collapsed')
  if (mode === 'mid' && railOverlay) classes.push('is-overlay-open')

  return (
    <div className={classes.join(' ')}>
      <a className="skip-link" href="#workspace-content">跳到工作台内容</a>

      {mode !== 'mobile' && (
        <div className={railCollapsed ? 'dw-sidebar-col is-rail-collapsed' : 'dw-sidebar-col'} onKeyDown={onRailKeyDown}>
          <div className="dw-sidebar-panel">
            <div className="dw-brand-slot"><Brand compact /></div>
            <WorkspaceSidebar
              activeKey={activeKey}
              variant="rail"
              collapsed={railCollapsed}
              onToggleCollapsed={toggleRail}
              onNavigate={() => setRailOverlay(false)}
            />
          </div>
        </div>
      )}
      {mode === 'mid' && railOverlay && <div className="dw-scrim" onClick={() => setRailOverlay(false)} aria-hidden="true" />}

      <div className="dw-main-column" inert={drawerOpen}>
        <WorkspaceTopbar
          activeKey={activeKey}
          activeLabel={activeLabel}
          roleLabel={roleLabel}
          onExit={onExit}
          onOpenMenu={() => setDrawerOpen(true)}
          menuOpen={drawerOpen}
          menuButtonRef={menuButtonRef}
        />
        <main className="dw-main" id="main-content" tabIndex={-1}>
          <div className="dw-content" id="workspace-content">{children}</div>
        </main>
      </div>

      {mode === 'mobile' && drawerOpen && (
        <div className="dw-drawer-layer">
          <div className="dw-scrim" onClick={() => closeDrawer(true)} aria-hidden="true" />
          <div
            className="dw-drawer"
            role="dialog"
            aria-modal="true"
            aria-label="工作台导航"
            ref={drawerRef}
            onKeyDown={onDrawerKeyDown}
          >
            <div className="dw-drawer-head">
              <Brand compact />
              <button type="button" ref={drawerCloseRef} className="icon-button" aria-label="关闭导航菜单" onClick={() => closeDrawer(true)}>
                <X size={22} aria-hidden="true" />
              </button>
            </div>
            <WorkspaceSidebar activeKey={activeKey} variant="drawer" onNavigate={() => closeDrawer(false)} />
            <div className="dw-drawer-foot">
              <p className="dw-identity">{roleLabel} · 演示身份</p>
              <p className="dw-caption">当前角色由前端模拟状态提供，不代表真实身份认证。</p>
              <button type="button" className="text-button dw-exit" onClick={onExit}>退出演示</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
