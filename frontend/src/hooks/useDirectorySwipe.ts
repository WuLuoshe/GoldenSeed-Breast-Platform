import { useEffect, useRef } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'

export type Directory = { path: string; href: string }
const INTERACTIVE = 'input,textarea,select,button,a,form,label,summary,[contenteditable]:not([contenteditable="false"]),[role="slider"],[role="combobox"],[role="listbox"],[role="grid"],[role="dialog"],[aria-modal="true"],dialog,[data-swipe-ignore],.dd-calendar,.dd-thread,.lesson-reader,.reading-reader'
const MODAL = 'dialog[open],[aria-modal="true"],[role="dialog"],.drawer[data-state="open"]'

// A separate outward gesture at a page boundary is required. Native scrolling
// is never cancelled, and any scrolling during the gesture invalidates it.
export function swipeDirection(dx: number, dy: number, elapsed: number) {
  return elapsed >= 60 && elapsed <= 700 && Math.abs(dy) >= 80 && Math.abs(dy) > Math.abs(dx) * 1.8
    ? dy < 0 ? 1 : -1 : 0
}

export function adjacentDirectory(items: Directory[], current: string, direction: number) {
  const index = items.findIndex(item => item.path === current)
  if (index < 0 || !direction) return undefined
  return items[index + direction]?.href
}

function nestedScroller(target: Element, main: HTMLElement) {
  for (let el: Element | null = target; el && el !== main; el = el.parentElement) {
    const style = getComputedStyle(el)
    if (/(auto|scroll)/.test(style.overflowY) && el.scrollHeight > el.clientHeight + 2) return true
  }
  return false
}

function pageEdges(main: HTMLElement) {
  // Include scrollable ancestors as well as the document for future layouts.
  const roots: Element[] = [document.scrollingElement || document.documentElement]
  for (let el: HTMLElement | null = main; el && el !== document.body; el = el.parentElement) {
    if (/(auto|scroll)/.test(getComputedStyle(el).overflowY) && el.scrollHeight > el.clientHeight + 2) roots.push(el)
  }
  return {
    top: roots.every(el => el.scrollTop <= 2),
    bottom: roots.every(el => el.scrollHeight - el.clientHeight - el.scrollTop <= 2)
  }
}

function editing(main: HTMLElement) {
  return Boolean(document.activeElement?.matches('input,textarea,select,[contenteditable]:not([contenteditable="false"])')) ||
    Array.from(main.querySelectorAll<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>('form input,form textarea,form select')).some(el => {
      if (el instanceof HTMLInputElement) {
        if (['hidden','submit','button'].includes(el.type)) return false
        if (['checkbox','radio'].includes(el.type)) return el.checked !== el.defaultChecked
        return el.value !== el.defaultValue
      }
      if (el instanceof HTMLTextAreaElement) return el.value !== el.defaultValue
      return Array.from(el.options).some(o => o.selected !== o.defaultSelected && (o.defaultSelected || el.value !== el.options[0]?.value))
    })
}

export function useDirectorySwipe(enabled: boolean, items: Directory[], current: string) {
  const ref = useRef<HTMLElement>(null)
  const navigate = useNavigate()
  const location = useLocation()
  const signature = JSON.stringify(items)
  const lastSwitch = useRef(0)
  const lastWheel = useRef(0)
  useEffect(() => {
    const main = ref.current
    if (!enabled || !main) return
    const directories = JSON.parse(signature) as Directory[]
    let gesture: { x:number; y:number; time:number; top:boolean; bottom:boolean; scrolled:boolean; id:number } | undefined
    let lastScroll = 0
    let burst: { direction:number; total:number; eligible:boolean; time:number } | undefined
    const scroll = () => {
      lastScroll = performance.now()
      if (gesture) gesture.scrolled = true
      if (burst) burst.eligible = false
    }
    const cancel = () => { gesture = undefined }
    const start = (e: TouchEvent) => {
      cancel()
      const target = e.target instanceof Element ? e.target : null
      const now = performance.now()
      if (e.touches.length !== 1 || !target || target.closest(INTERACTIVE) || nestedScroller(target, main) ||
        document.querySelector(MODAL) || editing(main) || now - lastScroll < 220 || now - lastSwitch.current < 850 ||
        (window.visualViewport?.scale ?? 1) !== 1) return
      const t = e.touches[0]
      gesture = { x:t.clientX, y:t.clientY, time:now, ...pageEdges(main), scrolled:false, id:t.identifier }
    }
    const move = (e: TouchEvent) => { if (e.touches.length !== 1) cancel() }
    const end = (e: TouchEvent) => {
      const g = gesture
      cancel()
      const t = Array.from(e.changedTouches).find(t => t.identifier === g?.id)
      if (!g || !t || e.touches.length || g.scrolled || document.querySelector(MODAL) || editing(main)) return
      const direction = swipeDirection(t.clientX-g.x, t.clientY-g.y, performance.now()-g.time)
      const edges = pageEdges(main)
      if (direction === 1 && (!g.bottom || !edges.bottom) || direction === -1 && (!g.top || !edges.top)) return
      const href = adjacentDirectory(directories, current, direction)
      if (href) { lastSwitch.current = performance.now(); navigate(href) }
    }
    const wheel = (e: WheelEvent) => {
      const now = performance.now()
      const fresh = now - lastWheel.current > 320
      lastWheel.current = now
      const target = e.target instanceof Element ? e.target : null
      const direction = Math.sign(e.deltaY)
      const edges = pageEdges(main)
      const safe = Boolean(target && !target.closest(INTERACTIVE) && !nestedScroller(target, main) &&
        !document.querySelector(MODAL) && !editing(main) && !e.ctrlKey && !e.shiftKey &&
        Math.abs(e.deltaY) > Math.abs(e.deltaX) * 1.8 && now - lastSwitch.current > 850)
      // A burst that scrolled the page stays ineligible until the wheel stops.
      // Trackpad momentum after navigation also requires a fresh gesture.
      if (fresh) burst = {
        direction, total:0, time:now,
        eligible:safe && now-lastScroll > 220 && (direction > 0 ? edges.bottom : edges.top)
      }
      if (!burst || !safe || direction !== burst.direction) { if (burst) burst.eligible = false; return }
      if (!burst.eligible || now-burst.time > 800) return
      burst.total += Math.abs(e.deltaY) * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? main.clientHeight : 1)
      if (burst.total < 120 || !(direction > 0 ? edges.bottom : edges.top)) return
      burst.eligible = false
      const href = adjacentDirectory(directories, current, direction)
      if (href) { lastSwitch.current = now; navigate(href) }
    }
    main.addEventListener('touchstart', start, { passive:true })
    main.addEventListener('touchmove', move, { passive:true })
    main.addEventListener('touchend', end, { passive:true })
    main.addEventListener('touchcancel', cancel, { passive:true })
    // Inspect edges before the wheel's native default scroll is applied.
    // Do not preventDefault, so ordinary page/list scrolling remains native.
    main.addEventListener('wheel', wheel, { passive:false })
    document.addEventListener('scroll', scroll, true)
    return () => {
      main.removeEventListener('touchstart', start)
      main.removeEventListener('touchmove', move)
      main.removeEventListener('touchend', end)
      main.removeEventListener('touchcancel', cancel)
      main.removeEventListener('wheel', wheel)
      document.removeEventListener('scroll', scroll, true)
    }
  }, [enabled, signature, current, location.pathname, navigate])

  useEffect(() => {
    const main = ref.current
    if (!enabled || !main || location.hash) return
    const reset = () => {
      main.scrollTop = 0
      window.scrollTo({ top:0, left:0, behavior:'instant' })
      for (let el = main.parentElement; el && el !== document.body; el = el.parentElement) {
        if (/(auto|scroll)/.test(getComputedStyle(el).overflowY)) el.scrollTop = 0
      }
    }
    reset()
    // Native touch momentum and navigation scrollIntoView can finish after
    // React commits. Settle once more, unless the user starts a new action.
    const frame = requestAnimationFrame(reset)
    const timer = window.setTimeout(reset, 220)
    const stop = () => { cancelAnimationFrame(frame); clearTimeout(timer) }
    const actions = ['touchstart','wheel','pointerdown','keydown'] as const
    actions.forEach(type => window.addEventListener(type, stop, { passive:true, once:true }))
    const animation = matchMedia('(prefers-reduced-motion: reduce)').matches ? undefined :
      main.animate([{opacity:.85,transform:'translateY(5px)'},{opacity:1,transform:'translateY(0)'}], {duration:160,easing:'ease-out'})
    return () => {
      stop()
      actions.forEach(type => window.removeEventListener(type, stop))
      animation?.cancel()
    }
  }, [enabled, location.pathname, location.hash])
  return ref
}
