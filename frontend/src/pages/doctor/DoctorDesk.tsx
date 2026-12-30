import { Segments } from '../../components/RecordStats'
import { distribution } from '../../services/workspaceStats'
import { planStats } from '../../services/workspaceStats'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { CalendarBlank, ChatsCircle, ClipboardText, FolderOpen, Heartbeat, Microscope, Stethoscope, Users, CaretLeft, CaretRight } from '@phosphor-icons/react'
import { patientDisplayName, formatDate } from '../../layouts/workflowConfig'
import { natureLabels, stageLabels } from '../../services/breastApi'
import { doctorPending, doctorSchedule, doctorTasks } from '../../services/doctorWorklist'
import type { DoctorRecord } from '../../services/doctorWorklist'
import type { WorkflowEvent } from '../../services/breastApi'
import '../../styles/doctor-desk.css'

type Props = { rows: DoctorRecord[]; metric?:string }
const url = (id: string, path: string) => '/doctor/patient/' + id + '/' + path
const name = (r: DoctorRecord) => patientDisplayName(r.record.patient)
const shortId = (r: DoctorRecord) => name(r).includes(r.id.slice(0,8)) ? '' : ' · ' + r.id.slice(0,8)
const newest = (a: WorkflowEvent, b: WorkflowEvent) => Date.parse(b.created_at) - Date.parse(a.created_at)
const events = (r: DoctorRecord, kind: string) => r.record.events.filter(e => e.kind === kind).sort(newest)
const follow = (r: DoctorRecord) => url(r.id, r.record.profile.management_stage === 'stage3_followup' ? 'stage3' : 'followup')

function Identity({ row }: { row: DoctorRecord }) {
  const { patient } = row.record
  return <Link className="dd-name" to={url(row.id,'profile')}>{name(row)}
    <small>{patient.age} 岁 · {patient.sex === 'female' ? '女' : patient.sex === 'male' ? '男' : '未说明'}{shortId(row)}</small></Link>
}

function Directory({ rows }: Props) {
  const [sort,setSort] = useState('default')
  const ordered = [...rows]
  if (sort === 'name') ordered.sort((a,b) => name(a).localeCompare(name(b),'zh'))
  if (sort === 'age') ordered.sort((a,b) => b.record.patient.age - a.record.patient.age)
  return <section className="dd-sheet">
    <h2><Users/>患者名册 · {rows.length} 人<select aria-label="名册排序" value={sort} onChange={e=>setSort(e.target.value)}>
      <option value="default">默认顺序</option><option value="name">按姓名</option><option value="age">年龄从大到小</option>
    </select></h2>
    <div className="dd-directory dd-head"><span>患者 / 编号</span><span>诊断与阶段</span><span>主治 / 待办</span><span>档案工具</span></div>
    {ordered.map(r => <div className="dd-directory" key={r.id}>
      <Identity row={r}/><div>{natureLabels[r.record.profile.lesion_nature]}<small>{stageLabels[r.record.profile.management_stage]}</small></div>
      <div>{r.record.patient.attending_doctor || '未登记'}<small>待办 {doctorTasks([r]).length} 项</small>
        {r.record.profile.updated_at && <small>档案更新 {formatDate(r.record.profile.updated_at)}</small>}</div>
      <nav>{[['profile','临床档案'],['reports','检查资料'],['timeline','诊疗时间线'],['education','宣教资料参考']].map(([path,label]) =>
        <Link key={path} to={url(r.id,path)}>{label}</Link>)}</nav>
    </div>)}
  </section>
}

function Assessment({ rows }: Props) {
  const [id,select] = useState('')
  const queue = [...rows].sort((a,b)=> Number(b.record.profile.lesion_nature==='pending')-Number(a.record.profile.lesion_nature==='pending'))
  const r = queue.find(item=>item.id===id) || queue[0]
  const { profile, timeline } = r.record
  const docs = events(r,'document')
  return <div className="dd-split">
    <section className="dd-sheet"><h2><Stethoscope/>评估队列</h2>
      {queue.map(item => <button key={item.id} aria-pressed={item===r} onClick={()=>select(item.id)}>
        {name(item)}<small>{natureLabels[item.record.profile.lesion_nature]} · {item.record.timeline.encounters.length} 次检查</small>
      </button>)}
    </section>
    <section className="dd-sheet"><h2><Microscope/>检查复核</h2>
      <Identity row={r}/>
      <div className="dd-metrics">{[['检查登记',timeline.encounters.length],['上传资料',docs.length],['复核记录',r.record.events.filter(e=>['review','task_complete'].includes(e.kind)).length]].map(([label,n])=>
        <div key={label}>{label}<strong>{n}</strong></div>)}</div>
      <div className="dd-line"><b>BI-RADS</b>{profile.birads ?? '未登记'}</div>
      <div className="dd-line"><b>最近资料</b>{docs[0]?.detail.filename || docs[0]?.title || '暂无上传资料'}</div>
      <nav><Link to={url(r.id,'reports')}>核对资料</Link><Link to={url(r.id,'viewer')}>病理阅片</Link><Link to={url(r.id,'ocr')}>报告提取</Link></nav>
      <Link className="dd-primary" to={url(r.id,'screening')}>诊断评估与分流 →</Link>
    </section>
  </div>
}

function Treatment({ rows }: Props) {
  const groups = ['stage2_benign','stage2_malignant','other']
  return <div className="dd-board">{groups.map(stage=>{
    const items = rows.filter(r=> (groups.includes(r.record.profile.management_stage) ? r.record.profile.management_stage : 'other')===stage)
    return <section key={stage}><h2><Heartbeat/>{stageLabels[stage] || '其他阶段'} · {items.length}</h2>
      {!items.length && <p>当前阶段暂无患者</p>}
      {items.map(r=>{
        const history = events(r,'treatment')
        return <article className="dd-sheet" key={r.id}><Identity row={r}/>
          <small>{stage==='other' && stageLabels[r.record.profile.management_stage] + ' · '}主治医生 {r.record.patient.attending_doctor || '未登记'}</small>
          <div className="dd-line">治疗记录 · {history.length} 条</div>
          {history[0] && <details><summary>{history[0].title} · {formatDate(history[0].created_at)}</summary>{history[0].detail.notes}</details>}
          <Link to={url(r.id,stage==='other'?'treatment':'stage2')}>{stage==='other'?'查看治疗记录':'维护方案与治疗记录'} →</Link>
        </article>
      })}
    </section>
  })}</div>
}

function Followup({ rows, metric }: Props) {
  const feedback = rows.flatMap(r=>doctorPending(r.record).feedback.map(event=>({r,event}))).sort((a,b)=>newest(a.event,b.event))
  return <div className="dd-split dd-wide">
    <section className="dd-sheet"><h2><CalendarBlank/>随访计划</h2>
      {rows.map(r=>{
        const {states} = planStats(r.record.events)
        const plans = doctorSchedule(r.record).filter(e=>e.kind==='followup_plan' && (!metric || states.get(e.id)===metric))
        return <details key={r.id} open={rows.length<=3}><summary>{name(r)} · {plans.length} 项</summary>
          {plans.map(e=><div className="dd-line" key={e.id}>{e.detail.date ? formatDate(e.detail.date) : '未定日期'} · {e.title}</div>)}
          <nav><Link to={follow(r)}>制定计划 / 复评反馈</Link><Link to={url(r.id,'profile')}>查看档案</Link></nav>
        </details>
      })}
    </section>
    <section className="dd-sheet"><h2><Heartbeat/>待复评 · {feedback.length}</h2>
      {feedback.map(({r,event})=><article className="dd-note" key={event.id}><Identity row={r}/><small>{formatDate(event.created_at)}</small>
        <p>{event.detail.notes}</p><Link to={follow(r) + '#feedback-' + event.id}>处理反馈 →</Link></article>)}
      {!feedback.length && <p>当前没有待复评反馈</p>}
      <h3>最近复评</h3>
      {rows.flatMap(r=>events(r,'task_complete').map(event=>({r,event}))).sort((a,b)=>newest(a.event,b.event)).slice(0,5).map(({r,event})=>
        <div key={event.id} className="dd-line"><Link to={follow(r)}>{name(r)}</Link><small>{formatDate(event.created_at)}</small></div>)}
      {!rows.some(r=>events(r,'task_complete').length) && <small>暂无复评记录</small>}
    </section>
  </div>
}

function dayKey(date: Date) {
  return [date.getFullYear(),String(date.getMonth()+1).padStart(2,'0'),String(date.getDate()).padStart(2,'0')].join('-')
}

function Schedule({ rows, metric }: Props) {
  const [month,setMonth] = useState(()=>new Date())
  const [day,setDay] = useState('')
  const [id,select] = useState('')
  const patient = rows.find(r=>r.id===id) || rows[0]
  const year = month.getFullYear(), m = month.getMonth()
  const entries = rows.flatMap(r=>doctorSchedule(r.record).filter(e=>!metric || metric===e.kind).map(e=>{
    const date = e.detail.date && new Date(e.detail.date)
    return {r,e,key:date && Number.isFinite(date.getTime()) ? dayKey(date) : ''}
  })).sort((a,b)=> (a.e.detail.date || 'z').localeCompare(b.e.detail.date || 'z'))
  const loads = new Map<string, number>()
  for (const {key} of entries) {
    if (key) loads.set(key, (loads.get(key) ?? 0) + 1)
  }
  const monthKey = dayKey(new Date(year,m,1)).slice(0,7)
  const monthCount = entries.filter(e=>e.key.startsWith(monthKey)).length
  const agenda = entries.filter(x=> !day || x.key===day)
  function move(delta: number) {
    setMonth(new Date(year,m+delta,1))
    setDay('')
  }
  return <div className="dd-split dd-calendar">
    <section className="dd-sheet">
      <h2><button aria-label="上个月" onClick={()=>move(-1)}><CaretLeft/></button>{year} 年 {m+1} 月<button aria-label="下个月" onClick={()=>move(1)}><CaretRight/></button></h2>
      <div className="dd-days">
        {'一二三四五六日'.split('').map(x=><span key={x}>{x}</span>)}
        {Array.from({length:(new Date(year,m,1).getDay()+6)%7},(_,i)=><span key={i}/>)}
        {Array.from({length:new Date(year,m+1,0).getDate()},(_,i)=>{
          const key = dayKey(new Date(year,m,i+1))
          const count = loads.get(key) ?? 0
          const hint = key + ' · ' + count + ' 项安排'
          return <button key={key} title={hint} aria-label={hint} aria-current={key===dayKey(new Date())?'date':undefined} aria-pressed={day===key}
            data-load={Math.min(count,3)} onClick={()=>setDay(day===key?'':key)}><span className="calendar-day-number">{i+1}</span>{count>0 && <small>{count}项</small>}</button>
        })}
      </div>
      <small><span className="rs-heat-key">{monthCount ? '本月共 '+monthCount+' 项' : '本月暂无安排'} <i/> 1 项 <i/> 2 项 <i/> 3 项及以上</span></small>
    </section>
    <section className="dd-sheet"><h2><CalendarBlank/>{day || '全部日程'} · {agenda.length}{day && <button onClick={()=>setDay('')}>全部</button>}</h2>
      {agenda.map(({r,e,key})=><div className="dd-line" key={e.id}>
        <div>{key ? formatDate(e.detail.date!) : '未定日期'}<small>{name(r)} · {e.title}</small></div>
        <Link to={url(r.id,e.kind==='appointment'?'appointments':'followup')}>{e.kind==='appointment'?'就诊意向':'随访安排'}</Link>
      </div>)}
      {!agenda.length && <p>暂无就诊或随访安排</p>}
      <h3>新增与维护</h3>
      <select aria-label="选择登记患者" value={patient.id} onChange={e=>select(e.target.value)}>{rows.map(r=><option key={r.id} value={r.id}>{name(r)}{shortId(r)}</option>)}</select>
      <nav><Link to={url(patient.id,'appointments')}>查看 / 登记就诊安排</Link><Link to={url(patient.id,'followup')}>维护随访计划</Link></nav>
      <small>仅记录意向与安排，未接入医院挂号。</small>
    </section>
  </div>
}

function Conversations({ rows }: Props) {
  const [id,select] = useState('')
  const threads = rows.map(r=>({r,messages:events(r,'message')})).sort((a,b)=>
    (b.messages[0]?.created_at || '').localeCompare(a.messages[0]?.created_at || ''))
  const current = threads.find(x=>x.r.id===id) || threads[0]
  const { r,messages } = current
  return <div className="dd-split">
    <section className="dd-sheet"><h2><ChatsCircle/>患者会话 · {rows.length}</h2>
      {threads.map(item=><button aria-pressed={current===item} key={item.r.id} onClick={()=>select(item.r.id)}>
        {name(item.r)} {item.messages[0]?.role==='patient' && <b>待回复</b>}
        <small className="dd-preview">{item.messages[0]?.detail.notes || '暂无留言'}</small></button>)}
    </section>
    <section className="dd-sheet"><Identity row={r}/>
      <div className="dd-thread" key={r.id}>
        {messages.map(e=><div key={e.id} className={e.role==='patient'?'':'dd-team'}>
          <small>{e.role==='patient'?'患者':'医疗团队'} · {formatDate(e.created_at)}</small><p>{e.detail.notes}</p>
        </div>)}
        {!messages.length && <p>尚未开始对话，可进入会话发送第一条留言。</p>}
      </div>
      <Link className="dd-primary" to={url(r.id,'messages')}>{messages[0]?.role==='patient'?'回复患者':'进入患者对话'} →</Link>
    </section>
  </div>
}

function Inbox({ rows }: Props) {
  const [type,change] = useState('全部')
  const tasks = doctorTasks(rows)
  const visible = tasks.filter(t=>type==='全部'||type===t.type)
  const people = new Map(rows.map(r=>[r.id,r]))
  return <div className="dd-split dd-wide">
    <section className="dd-sheet"><h2><ClipboardText/>待处理事项</h2>
      <Segments title="待办构成" items={distribution(tasks.map(t=>t.type),{'反馈复评':'反馈复评','留言回复':'留言回复','诊断评估':'诊断评估'},true)}
        active={type==='全部'?'':type} choose={key=>change(key||'全部')} unit="项" empty="暂无待办事项"/>
      {visible.map(t=><div className="dd-line" key={t.id+(t.event?.id || t.type)}>
        <div><b>{t.type}</b> · {name(people.get(t.id)!)}<small>{t.event ? formatDate(t.event.created_at) : '诊断待明确'}</small>
          {t.event && <p>{t.event.detail.notes}</p>}</div>
        <Link to={url(t.id,t.path) + (t.event?.kind === 'feedback' ? '#feedback-' + t.event.id : '')}>去处理 →</Link>
      </div>)}
      {!visible.length && <p>当前筛选范围内暂无待办</p>}
    </section>
    <section className="dd-sheet"><h2><FolderOpen/>通知与资料存档</h2>
      {rows.map(r=><div className="dd-note" key={r.id}><Identity row={r}/><nav>
        <Link to={url(r.id,'notifications')}>全部通知与记录 ({r.record.events.filter(e=>['followup_plan','review','task_complete','message'].includes(e.kind)).length})</Link>
        <Link to={url(r.id,'reports')}>检查资料 ({events(r,'document').length})</Link></nav></div>)}
    </section>
  </div>
}

const desks = { patients:Directory, screening:Assessment, treatment:Treatment, followup:Followup, appointments:Schedule, messages:Conversations, notifications:Inbox }
export function DoctorDesk({mode, rows, metric}: Props & {mode: keyof typeof desks}) {
  const View = desks[mode]
  return <div className="dd"><View rows={rows} metric={metric}/></div>
}
