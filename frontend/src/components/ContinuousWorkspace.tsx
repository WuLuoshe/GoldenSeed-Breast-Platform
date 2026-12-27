import HeadingLight from './workflow/HeadingLight'
import ImagingHeadingArt from './workflow/ImagingHeadingArt'
import StaffIllustration from './workflow/StaffIllustration'
import { PatientRecordContext, usePatientRecord } from '../hooks/usePatientRecord'
import { useEffect, useLayoutEffect, useRef } from 'react'
import { useLocation, useNavigate, useNavigationType } from 'react-router-dom'
import { DirectoryActivity } from '../hooks/useDirectoryActivation'
import { WorkspaceFrame } from '../layouts/workspaceRoutes'
import type { RoleOutletContext } from '../layouts/WorkflowLayout'
import type { WorkflowTab } from '../layouts/workflowConfig'
import '../styles/continuous-workspace.css'

type Item = WorkflowTab & { href:string }
export default function ContinuousWorkspace({items, context, paused}: {items:Item[]; context:RoleOutletContext; paused:boolean}) {
  const patientId = context.patientRole ? context.navPatientId : ''
  const record = usePatientRecord(patientId)
  const { reload } = record
  useEffect(() => {
    if (!patientId) return
    const refresh = () => { void reload() }
    window.addEventListener('focus', refresh)
    return () => window.removeEventListener('focus', refresh)
  }, [patientId, reload])
  const location = useLocation()
  const navigate = useNavigate()
  const navigationType = useNavigationType()
  const host = useRef<HTMLDivElement>(null)
  const imaging = context.session.role === 'screener'
  const selected = items.find(i=>i.href===location.pathname) || items[0]
  const states = useRef(new Map<string,unknown>())
  if (selected) states.current.set(selected.path,location.state)
  const mounted = useRef(false)
  const previousPath = useRef('')
  const currentPath = useRef(location.pathname)
  currentPath.current = location.pathname
  const navigating = useRef(false)
  const signature = items.map(i=>i.href).join('|')
  const itemsRef = useRef(items)
  itemsRef.current = items

  // StrictMode replays layout effects after cleanup. Re-arm initial alignment
  // so the resize observer survives the replay on a direct visit.
  useLayoutEffect(() => () => { mounted.current = false }, [])

  useLayoutEffect(()=>{
    const initial = !mounted.current
    mounted.current = true
    const samePage = previousPath.current === location.pathname
    previousPath.current = location.pathname
    // Search/filter state updates are not menu jumps.
    if (!initial && samePage) return
    // A scroll-driven URL update must never cause a positioning scroll.
    // Unlike a single mutable target, this marker survives rapid crossings.
    if (!initial && navigationType === 'REPLACE' && location.state?.continuousScroll) return
    const target = itemsRef.current.find(i=>i.href===location.pathname) || itemsRef.current[0]
    if (!target) return
    if (location.hash) {
      if (location.hash === '#progress') document.getElementById('progress')?.scrollIntoView()
      return
    }
    navigating.current = true
    const align = () => {
      const section = host.current?.querySelector<HTMLElement>('[data-directory="'+target.path+'"]')
      if (section) window.scrollTo({top:window.scrollY+section.getBoundingClientRect().top-112,behavior:'instant'})
    }
    align()
    const frame = requestAnimationFrame(align)
    // On a deep link the preceding imaging sections can grow as records arrive.
    // Keep the destination aligned only until the first user interaction.
    const observer = imaging && target.path !== 'workspace' && typeof ResizeObserver !== 'undefined'
      ? new ResizeObserver(align) : null
    if (observer && host.current) {
      for (const section of host.current.querySelectorAll<HTMLElement>('[data-directory]')) {
        if (section.dataset.directory === target.path) break
        observer.observe(section)
      }
    }
    const timer = window.setTimeout(()=>{align();navigating.current=false},180)
    const limit = observer ? window.setTimeout(()=>observer.disconnect(),3000) : undefined
    const stop = () => {
      cancelAnimationFrame(frame)
      clearTimeout(timer)
      clearTimeout(limit)
      observer?.disconnect()
      navigating.current=false
    }
    const events = ['wheel','touchstart','pointerdown','keydown'] as const
    events.forEach(type=>window.addEventListener(type,stop,{passive:true,once:true}))
    return ()=>{stop();events.forEach(type=>window.removeEventListener(type,stop))}
  },[location.pathname,location.hash,signature,navigationType,imaging])

  useEffect(()=>{
    let frame=0
    const sync = () => {
      cancelAnimationFrame(frame)
      frame=requestAnimationFrame(()=>{
        if (paused || navigating.current || document.querySelector('dialog[open],[aria-modal="true"]')) return
        const sections=Array.from(host.current?.querySelectorAll<HTMLElement>('[data-directory]') || [])
        const active=sections.filter(el=>el.getBoundingClientRect().top<=180).at(-1) || sections[0]
        const target=itemsRef.current.find(i=>i.path===active?.dataset.directory)
        // A chart click may have updated browser history before React commits.
        // Do not replace that navigation with a queued scroll event.
        if (window.location.pathname !== location.pathname) return
        if (target && target.href!==currentPath.current) {
          currentPath.current=target.href
          // Scrolling updates the current history entry. Explicit menu clicks
          // remain normal navigations, so Back still returns to the last visit.
          const saved = states.current.get(target.path)
          navigate(target.href,{replace:true,state:{...(saved && typeof saved === 'object' ? saved : {}),continuousScroll:true}})
        }
      })
    }
    window.addEventListener('scroll',sync,{passive:true})
    return ()=>{window.removeEventListener('scroll',sync);cancelAnimationFrame(frame)}
  },[location.pathname,navigate,paused])

  return <PatientRecordContext.Provider value={patientId ? { patientId, record } : null}>
    <div ref={host} className="continuous-workspace">
    {items.map((item,index)=><section key={item.path} className="continuous-section" data-directory={item.path} aria-labelledby={'directory-'+item.path}>
      <header className="continuous-heading">
        <HeadingLight />
        <span>{String(index+1).padStart(2,'0')}</span>
        <h2 id={'directory-'+item.path}>{item.label}</h2>
        {imaging || context.patientRole ? <ImagingHeadingArt scene={item.path} /> : context.clinician && <StaffIllustration symbol={item.icon} />}
      </header>
      {<DirectoryActivity value={selected?.path === item.path}><WorkspaceFrame href={item.href} context={context} state={states.current.get(item.path) ?? null}/></DirectoryActivity>}
    </section>)}
    </div>
  </PatientRecordContext.Provider>
}
