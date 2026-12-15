import { useEffect, useRef, useState } from 'react'
import type { RefObject } from 'react'
import { Link } from 'react-router-dom'
import { Bell, List, SignOut, UserCircle } from '@phosphor-icons/react'
import { doctorModulePath } from '../../data/doctorNavMeta'
import type { DoctorNavKey } from '../../data/doctorNavMeta'

type Props = {
  activeKey: DoctorNavKey
  activeLabel: string
  roleLabel: string
  onExit: () => void
  onOpenMenu: () => void
  menuOpen: boolean
  menuButtonRef: RefObject<HTMLButtonElement | null>
}

export default function WorkspaceTopbar({ activeKey, activeLabel, roleLabel, onExit, onOpenMenu, menuOpen, menuButtonRef }: Props) {
  const [accountOpen, setAccountOpen] = useState(false)
  const accountRef = useRef<HTMLDivElement>(null)
  const accountButtonRef = useRef<HTMLButtonElement>(null)

  // 窄屏的“账户”弹层：Esc 关闭并还原焦点，点击外部关闭。
  useEffect(() => {
    if (!accountOpen) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setAccountOpen(false)
        accountButtonRef.current?.focus()
      }
    }
    const onPointerDown = (event: PointerEvent) => {
      if (!accountRef.current?.contains(event.target as Node)) setAccountOpen(false)
    }
    document.addEventListener('keydown', onKeyDown)
    document.addEventListener('pointerdown', onPointerDown)
    return () => {
      document.removeEventListener('keydown', onKeyDown)
      document.removeEventListener('pointerdown', onPointerDown)
    }
  }, [accountOpen])

  return (
    <header className="dw-topbar">
      <div className="dw-topbar-start">
        <button
          type="button"
          ref={menuButtonRef}
          className="icon-button dw-menu-button"
          aria-label="打开导航菜单"
          aria-expanded={menuOpen}
          onClick={onOpenMenu}
        >
          <List size={22} aria-hidden="true" />
        </button>
        <span className="dw-location">{activeLabel}</span>
      </div>
      <div className="dw-topbar-end">
        <span className="dw-demo-badge dw-topbar-badge">演示数据</span>
        <Link
          className="icon-button dw-bell"
          to={doctorModulePath('messages')}
          aria-label="消息通知（规划中）"
          aria-current={activeKey === 'messages' ? 'page' : undefined}
        >
          <Bell size={22} aria-hidden="true" />
        </Link>
        <div className="dw-account-inline">
          <span className="dw-identity">{roleLabel} · 演示身份</span>
          <button type="button" className="text-button dw-exit" onClick={onExit}>
            <SignOut size={17} aria-hidden="true" />退出演示
          </button>
        </div>
        <div className="dw-account-menu" ref={accountRef}>
          <button
            type="button"
            ref={accountButtonRef}
            className="icon-button dw-account-button"
            aria-label="演示身份与退出"
            aria-expanded={accountOpen}
            aria-controls={accountOpen ? 'dw-account-popover' : undefined}
            onClick={() => setAccountOpen(open => !open)}
          >
            <UserCircle size={24} aria-hidden="true" />
          </button>
          {accountOpen && (
            <div className="dw-account-popover" id="dw-account-popover">
              <p className="dw-identity">{roleLabel} · 演示身份</p>
              <p className="dw-caption">当前角色由前端模拟状态提供，不代表真实身份认证。</p>
              <button type="button" className="text-button dw-exit" onClick={onExit}>
                <SignOut size={17} aria-hidden="true" />退出演示
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  )
}
