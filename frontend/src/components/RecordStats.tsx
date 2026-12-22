import { useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import type { Group } from '../services/workspaceStats'
import { materials, planStats, planSummary } from '../services/workspaceStats'
import { followupPlansFromEvents } from '../services/followupModel'
import { patientCareStage } from '../services/patientPresentation'
import type { Workflow, WorkflowEvent } from '../services/breastApi'
import '../styles/record-stats.css'

const colors = ['#437bd3','#26958b','#9072c8','#de9241','#627994','#bb6888']
type Props = Group & { active?:string; choose:(key:string)=>void; empty?:string }
export function Segments({title,items,note,active,choose,unit='条',empty='暂无记录'}:Props) {
  const total = items.reduce((sum,i)=>sum+i.count,0)
  const mixedUnits = new Set(items.map(item => item.unit ?? unit)).size > 1
  const largest = Math.max(1, ...items.map(i=>i.count))
  const toggle = (key:string)=>choose(key===active?'':key)
  return <section className="rs-group" aria-label={title}>
    <div className="rs-head"><strong>{title}</strong>
      {note && <small>{note}</small>}
      {active && <button type="button" onClick={()=>choose('')}>清除筛选</button>}
    </div>
    {!total ? <small>{empty}</small> : <>
      {!mixedUnits && <div className="rs-track">
        {items.map(({key,label,count,unit:measure=unit},index)=>count>0 &&
          <button type="button" key={key} tabIndex={-1} aria-label={label+' '+count+measure}
            title={label+' · '+count+measure+' / '+total+unit+'（'+Math.round(100*count/total)+'%）'}
            style={{flex:count,background:colors[index%colors.length],opacity:active && active!==key ? .35:1}}
            onClick={()=>toggle(key)} />)}
      </div>}
      <div className={mixedUnits ? "rs-keys rs-bars" : "rs-keys"}>
        {items.map(({key,label,count,unit:measure=unit},index)=>
          <button type="button" key={key} onClick={()=>toggle(key)} aria-pressed={active===key} disabled={!count}>
            <i style={{background:colors[index%colors.length]}} />{label}{mixedUnits && <span className="rs-lane"><span style={{width:100*count/largest+'%',background:colors[index%colors.length]}}/></span>} <b>{count}{measure}</b>{title==='管理阶段' && count>0 && <small>{Math.round(count*100/total)}%</small>}
          </button>)}
      </div>
    </>}
  </section>
}

export function PlanChart({events,active,choose,personal=false}:{
  events:WorkflowEvent[]; active?:string; choose:(key:string)=>void; personal?:boolean
}) {
  const {states,feedback}=planStats(events)
  const {items,rate,submitted}=planSummary([...states.values()])
  return <Segments title="随访状态" active={active} choose={choose} unit="项" empty="暂无有效随访计划"
    items={items.map(i=>personal && i.key==='past'?{...i,label:'已到期未反馈'}:i)}
    note={(rate===null?'': '计划已反馈 '+submitted+'/'+states.size+'（'+rate+'%） · ')+'反馈记录 '+feedback+' 次'} />
}

export function HealthProgress({data,base,home=false,follow=false}:{
  data:Workflow; base:string; home?:boolean; follow?:boolean
}) {
  const {pathname}=useLocation()
  const {items,filled,missing}=materials(data)
  const stage = data.profile.management_stage
  const position = ['stage1_assessment','stage2_benign','stage2_malignant','stage3_followup'].indexOf(stage)
  const current = position===2 ? 1 : position===3 ? 2 : position
  return <div className="rs-box">
    <section className="rs-group">
      <div className="rs-head"><strong>{home?'健康管理进度':'档案资料覆盖'}</strong><small>已记录 {filled}/{items.length} 类</small></div>
      <progress value={filled} max={items.length} aria-label="已记录资料类别"/>
      <div className="rs-keys">{items.map(({key,label,count})=>
        <Link key={key} to={base+'timeline'} state={{recordKind:key}}>{label} <b>{count} 条</b> ↗</Link>)}</div>
      {pathname.endsWith('/reports') && <small>已归档资料按上传记录计，含图片与 PDF</small>}
      {!!missing.length && <small>尚无{missing.map(m=>m.label).join('、')}记录，可按实际情况补充</small>}
      {home && <Link className="rs-phase" to={base+'profile'}>
        {current<0 ? stage==='closed'?patientCareStage(data.profile):'阶段暂未登记' :
          ['检查与评估','诊疗与复查','随访与康复'].map((label,i)=>
            <span key={label} aria-current={current===i?'step':undefined}>{current===i?'● ':''}{label}</span>)}
      </Link>}
    </section>
    {home && follow && <PlanDetail events={data.events} personal/>}
  </div>
}

export function PlanDetail({events,personal=false}:{events:WorkflowEvent[]; personal?:boolean}) {
  const [status,set]=useState('')
  const {states}=planStats(events)
  return <div><PlanChart events={events} personal={personal} active={status} choose={set}/>
    {status && followupPlansFromEvents(events).filter(p=>states.get(p.id)===status).map(p=>
      <p key={p.id}>{p.title} · {p.scheduledAt || '日期待确认'}</p>)}
    {personal && <Link to="/patient/followup">查看随访与康复 →</Link>}</div>
}
