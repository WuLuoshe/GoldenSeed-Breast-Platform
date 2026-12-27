import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { chartColor, chartColors } from './chartColors'
import { Segments } from './DistributionChart'
export { Segments } from './DistributionChart'
import { materials, planStats, planSummary } from '../services/workspaceStats'
import { followupPlansFromEvents } from '../services/followupModel'
import { patientCareStage } from '../services/patientPresentation'
import type { Workflow, WorkflowEvent } from '../services/breastApi'
import '../styles/record-stats.css'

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
  const navigate = useNavigate()
  const {items,filled,missing}=materials(data)
  const shades = chartColors(items.map(item=>item.key))
  const colorOf = (key:string) => shades[items.findIndex(item=>item.key===key)] ?? chartColor(key)
  const stage = data.profile.management_stage
  const position = ['stage1_assessment','stage2_benign','stage2_malignant','stage3_followup'].indexOf(stage)
  const current = position===2 ? 1 : position===3 ? 2 : position
  return <div className="rs-box">
    <section className="rs-group">
      <div className="rs-head"><strong>{home?'健康管理进度':'档案资料覆盖'}</strong><small>已记录 {filled}/{items.length} 类</small></div>
      <div className="rs-coverage">
        <div className="rs-donut">
          <svg viewBox="0 0 120 120" aria-hidden="true">
            {items.map((item,i)=><circle key={item.key} cx="60" cy="60" r="48" fill="none"
              stroke={item.count?colorOf(item.key):'#e6eff9'} strokeWidth="14" pathLength="100"
              strokeDasharray={(100/items.length-1)+' 100'} strokeDashoffset={-100*i/items.length}
              onClick={()=>navigate(base+'timeline',{state:{recordKind:item.key}})}>
              <title>{item.label} · {item.count} 条</title>
            </circle>)}
          </svg>
          <div><b>{filled}/{items.length}</b><small>已记录</small></div>
        </div>
        <div className="rs-keys">{items.map(({key,label,count})=>
          <Link key={key} to={base+'timeline'} state={{recordKind:key}}>
            <i style={{background:count?colorOf(key):'#e6eff9'}}/>{label} <b>{count} 条</b> ↗
          </Link>)}</div>
      </div>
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
