import { useEffect, useLayoutEffect, useRef } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { DirectoryActivity } from '../hooks/useDirectoryActivation'
import { WorkspaceFrame } from '../layouts/workspaceRoutes'
import type { RoleOutletContext } from '../layouts/WorkflowLayout'
import type { WorkflowTab } from '../layouts/workflowConfig'
import '../styles/continuous-workspace.css'

type Item = WorkflowTab & { href:string }
export default function ContinuousWorkspace({items, context, paused}: {items:Item[]; context:RoleOutletContext; paused:boolean}) {
  const location = useLocation()
  const navigate = useNavigate()
  const host = useRef<HTMLDivElement>(null)
  const selected = items.find(i=>i.href===location.pathname) || items[0]
  const states = useRef(new Map<string,unknown>())
  if (selected) states.current.set(selected.path,location.state)
  const automatic = useRef('')
  const navigating = useRef(false)
  const signature = items.map(i=>i.href).join('|')
  const itemsRef = useRef(items)
  itemsRef.current = items

  useLayoutEffect(()=>{
    if (automatic.current === location.pathname) { automatic.current=''; return }
    const target = itemsRef.current.find(i=>i.href===location.pathname) || itemsRef.current[0]
    if (!target) return
    if (location.hash) return
    navigating.current = true
    const align = () => {
      const section = host.current?.querySelector<HTMLElement>('[data-directory="'+target.path+'"]')
      if (section) window.scrollTo({top:window.scrollY+section.getBoundingClientRect().top-112,behavior:'instant'})
    }
    align()
    const frame = requestAnimationFrame(align)
    const timer = window.setTimeout(()=>{align();navigating.current=false},180)
    return ()=>{cancelAnimationFrame(frame);clearTimeout(timer);navigating.current=false}
  },[location.pathname,location.hash,signature])

  useEffect(()=>{
    let frame=0
    const sync = () => {
      cancelAnimationFrame(frame)
      frame=requestAnimationFrame(()=>{
        if (paused || navigating.current || document.querySelector('dialog[open],[aria-modal="true"]')) return
        const sections=Array.from(host.current?.querySelectorAll<HTMLElement>('[data-directory]') || [])
        const active=sections.filter(el=>el.getBoundingClientRect().top<=180).at(-1) || sections[0]
        const target=itemsRef.current.find(i=>i.path===active?.dataset.directory)
        if (target && target.href!==location.pathname) {
          automatic.current=target.href
          // Scrolling updates the current history entry. Explicit menu clicks
          // remain normal navigations, so Back still returns to the last visit.
          navigate(target.href,{replace:true,state:states.current.get(target.path) ?? null})
        }
      })
    }
    window.addEventListener('scroll',sync,{passive:true})
    return ()=>{window.removeEventListener('scroll',sync);cancelAnimationFrame(frame)}
  },[location.pathname,navigate,paused])

  return <div ref={host} className="continuous-workspace">
    {items.map((item,index)=><section key={item.path} className="continuous-section" data-directory={item.path} aria-labelledby={'directory-'+item.path}>
      <header className="continuous-heading"><span>{String(index+1).padStart(2,'0')}</span><h2 id={'directory-'+item.path}>{item.label}</h2></header>
      {<DirectoryActivity value={selected?.path === item.path}><WorkspaceFrame href={item.href} context={context} state={states.current.get(item.path) ?? null}/></DirectoryActivity>}
    </section>)}
  </div>
}
