import { useEffect, useRef, type ReactNode } from 'react'
import { useLocation } from 'react-router-dom'
import { useWorkflow } from '../../layouts/PatientLayout'
import { patientDisplayName } from '../../layouts/workflowConfig'

export function FeedbackAnchor({id, children}: {id:string; children:ReactNode}) {
  const { currentPatient, patientId } = useWorkflow()
  const { hash } = useLocation()
  const selected = hash === '#feedback-' + id
  const ref = useRef<HTMLElement>(null)
  useEffect(()=>{
    if (!selected) return
    const frame = requestAnimationFrame(()=>{
      ref.current?.focus({preventScroll:true})
      ref.current?.scrollIntoView({block:'start'})
    })
    return ()=>cancelAnimationFrame(frame)
  }, [selected, patientId])
  return <article ref={ref} tabIndex={-1} className={selected ? 'review-selected' : 'bw-event'}>
    {selected && <strong>当前反馈 · {patientDisplayName(currentPatient)} · 档案 {patientId.slice(0,8)}</strong>}
    {children}
  </article>
}
