import { useEffect, useRef, useState } from 'react'

export type MenuEntry = { label: string; hint?: string; onSelect: () => void } | 'divider'

// 悬浮 IP 的右键菜单：浮层定位自动避让视口，点击外部或 Esc 关闭
export function CopilotMenu({ x, y, entries, onClose }: {
  x: number; y: number; entries: MenuEntry[]; onClose: () => void
}) {
  const ref = useRef<HTMLDivElement>(null)
  const [pos, setPos] = useState({ left: x, top: y })

  useEffect(() => {
    const box = ref.current?.getBoundingClientRect()
    if (!box) return
    const left = Math.max(8, Math.min(x, window.innerWidth - box.width - 8))
    const top = Math.max(8, Math.min(y, window.innerHeight - box.height - 8))
    setPos({ left, top })
  }, [x, y])

  useEffect(() => {
    function outside(event: PointerEvent) {
      if (!ref.current?.contains(event.target as Node)) onClose()
    }
    function escape(event: KeyboardEvent) {
      if (event.key !== 'Escape') return
      event.stopPropagation()
      onClose()
    }
    document.addEventListener('pointerdown', outside, true)
    document.addEventListener('keydown', escape, true)
    return () => {
      document.removeEventListener('pointerdown', outside, true)
      document.removeEventListener('keydown', escape, true)
    }
  }, [onClose])

  useEffect(() => { ref.current?.querySelector<HTMLButtonElement>('button')?.focus() }, [])

  return <div className="bc-copilot-menu" role="menu" aria-label="乳护智伴菜单" ref={ref}
    style={{ left: pos.left, top: pos.top }}>
    {entries.map((entry, index) => entry === 'divider'
      ? <span className="bc-copilot-menu-sep" role="separator" key={'sep' + index}/>
      : <button key={entry.label} type="button" role="menuitem"
          onClick={() => { onClose(); entry.onSelect() }}>
          <span className="bc-copilot-menu-label">{entry.label}</span>
          {entry.hint && <small className="bc-copilot-menu-hint">{entry.hint}</small>}
        </button>)}
  </div>
}
