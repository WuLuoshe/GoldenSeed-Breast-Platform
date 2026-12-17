import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowClockwise, ArrowRight, CalendarCheck, ChatsCircle, FileText, Users, Stethoscope, Heartbeat } from '@phosphor-icons/react'
import { Panel, Empty } from '../../components/patient/PatientUi'
import { useRoleWorkflow } from '../../layouts/WorkflowLayout'
import { breastApi, natureLabels, stageLabels } from '../../services/breastApi'
import type { Workflow } from '../../services/breastApi'
import { doctorPending, doctorAppointments } from '../../services/doctorWorklist'
import type { DoctorRecord } from '../../services/doctorWorklist'
import { doctorTabs, patientDisplayName, formatDate, roles } from '../../layouts/workflowConfig'
import '../../styles/doctor-hub.css'

type Mode = 'workspace' | 'patients' | 'screening' | 'treatment' | 'followup' | 'appointments' | 'messages' | 'notifications' | 'account'
const descriptions: Record<Mode, string> = {
  workspace: '从患者反馈、留言与检查资料开始今天的工作。',
  patients: '先选择患者，再查看档案、报告与完整诊疗历程。',
  screening: '汇总检查资料，进入患者档案完成复核与诊断分流。',
  treatment: '选择患者维护方案，查看治疗记录与阶段建档。',
  followup: '按患者下达随访计划、查看反馈并完成复评。',
  appointments: '汇总未取消的就诊意向与随访安排。当前未接入医院挂号。',
  messages: '按患者查看留言与回复，进入对话后发送医生意见。',
  notifications: '待办来自尚未复评的反馈、最新患者留言及诊断待定档案。',
  account: '管理当前登录会话与个人工作入口。'
}
const targetFor = (mode: Mode, w: Workflow) => mode === 'workspace' || mode === 'patients' ? 'profile'
  : mode === 'treatment' && w.profile.management_stage.startsWith('stage2') ? 'stage2'
  : mode === 'followup' && w.profile.management_stage === 'stage3_followup' ? 'stage3'
  : mode === 'notifications' ? 'followup' : mode

export default function DoctorHub({ mode }: { mode: Mode }) {
  const { patients, refreshPatients, logout, session } = useRoleWorkflow()
  const [records, setRecords] = useState<DoctorRecord[]>([])
  const [failed, setFailed] = useState<string[]>([])
  const [loading, setLoading] = useState(false)
  const [revision, setRevision] = useState(0)
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('all')
  useEffect(() => { setQuery(''); setFilter('all') }, [mode])
  useEffect(() => {
    if (mode === 'account') return
    let current = true
    setLoading(true)
    setRecords([])
    setFailed([])
    void (async () => {
      const good: DoctorRecord[] = [], bad: string[] = []
      // Bound requests and discard old results after navigation or account changes.
      for (let offset = 0; offset < patients.length; offset += 4) {
        const batch = patients.slice(offset, offset + 4)
        const responses = await Promise.allSettled(batch.map(p => breastApi<Workflow>('/workflow/patients/' + p.id)))
        if (!current) return
        responses.forEach((response, i) => response.status === 'fulfilled'
          ? good.push({ id: batch[i].id, record: response.value }) : bad.push(batch[i].id))
      }
      if (current) { setRecords(good); setFailed(bad); setLoading(false) }
    })()
    return () => { current = false }
  }, [patients, revision, mode])
  const title = doctorTabs.find(t => t.path === mode)?.label || '医生工作台'
  const href = (id: string, page: string) => `/doctor/patient/${id}/${page}`
  const visible = records.filter(({ id, record: w }) => {
    const pending = doctorPending(w)
    const match = [patientDisplayName(w.patient), id, w.patient.age, natureLabels[w.profile.lesion_nature], w.patient.attending_doctor].join(' ').toLowerCase().includes(query.trim().toLowerCase())
    const status = filter === 'all' || filter === w.profile.lesion_nature ||
      filter === 'pending_feedback' && pending.feedback.length > 0 || filter === 'awaiting_reply' && Boolean(pending.awaitingReply)
    return match && status
  })
  const counts = {
    feedback: records.reduce((n, r) => n + doctorPending(r.record).feedback.length, 0),
    reply: records.filter(r => doctorPending(r.record).awaitingReply).length,
    pending: records.filter(r => r.record.profile.lesion_nature === 'pending').length,
    docs: records.reduce((n,r) => n + r.record.events.filter(e => e.kind === 'document').length, 0)
  }
  const greeting = <div className="doctor-hub-heading"><div><h1>{title}</h1><p>{descriptions[mode]}</p></div>
    {mode !== 'account' && <button className="button button-secondary" disabled={loading} onClick={async () => {
      if (await refreshPatients()) setRevision(n => n + 1)
    }}><ArrowClockwise />刷新工作列表</button>}</div>

  if (mode === 'account') return <>{greeting}<Panel title="登录与工作设置">
    <dl className="pt-details"><div><dt>当前身份</dt><dd>{roles[session.role]}</dd></div>
      <div><dt>工作范围</dt><dd>当前账号有权访问的患者档案</dd></div>
      <div><dt>会话状态</dt><dd>{session.localDemo ? '本地模拟演示' : '已登录'}</dd></div></dl>
    <div className="pt-actions"><Link className="button button-secondary" to="/doctor/patients">患者管理</Link>
      <button className="button" onClick={logout}>退出当前账号</button></div>
    <p className="pt-caption">密码与身份由现有认证服务管理，个人设置不提供修改医生诊断权限的操作。</p>
  </Panel></>

  return <>{greeting}
    {loading && <p role="status">正在汇总 {patients.length} 位患者的工作记录…</p>}
    {!!failed.length && <p role="alert" className="pt-error">{failed.length} 份档案读取失败，以下结果不完整。请刷新重试。失败档案 {failed.map(id => id.slice(0,8)).join('、')}</p>}
    {mode === 'workspace' && <div className="doctor-hub-kpis">
      {[['待复评反馈', counts.feedback, Heartbeat, 'followup'], ['待回复患者', counts.reply, ChatsCircle, 'messages'],
        ['诊断待明确', counts.pending, Stethoscope, 'screening'], ['已上传资料', counts.docs, FileText, 'patients']].map(([label, count, Icon, target]) => {
          const Symbol = Icon as typeof Heartbeat
          return <Link key={String(label)} to={'/doctor/' + target}><Symbol aria-hidden="true" /><span>{String(label)}</span><strong>{loading ? '—' : count as number}</strong></Link>
        })}
    </div>}
    <Panel title={mode === 'workspace' ? '患者工作列表' : title} icon={mode === 'patients' ? <Users /> : <CalendarCheck />} action={<span>{visible.length} 位患者</span>}>
      <div className="record-search">
        <label><input aria-label="搜索患者" type="search" placeholder="姓名、档案编号或主治医生" value={query} onChange={e => setQuery(e.target.value)} /></label>
        <select aria-label="筛选患者" value={filter} onChange={e => setFilter(e.target.value)}>
          <option value="all">全部患者</option><option value="pending">诊断待定</option><option value="benign">良性</option>
          <option value="malignant">恶性</option><option value="excluded">排除肿瘤</option>
          <option value="pending_feedback">待复评反馈</option><option value="awaiting_reply">待回复患者</option>
        </select>
        {(query || filter !== 'all') && <button className="pt-text-button" onClick={() => { setQuery(''); setFilter('all') }}>重置</button>}
      </div>
      <div className="doctor-hub-list">
        {visible.map(({ id, record: w }) => {
          const pending = doctorPending(w)
          const docs = w.events.filter(e => e.kind === 'document')
          const treatments = w.events.filter(e => e.kind === 'treatment')
          const plans = w.events.filter(e => e.kind === 'followup_plan')
          const messages = w.events.filter(e => e.kind === 'message').slice().sort((a,b) => Date.parse(b.created_at)-Date.parse(a.created_at))
          const reviews = w.events.filter(e => ['review', 'task_complete'].includes(e.kind))
          const appointments = doctorAppointments(w)
          const latest = messages[0]
          return <article className="doctor-hub-patient" key={id}>
            <header><div><Link to={href(id, 'profile')}><strong>{patientDisplayName(w.patient)}</strong></Link>
              <span>{w.patient.age} 岁 · {w.patient.sex === 'female' ? '女' : w.patient.sex === 'male' ? '男' : '性别未说明'} · {id.slice(0,8)}</span></div>
              <span className="pt-tag">{natureLabels[w.profile.lesion_nature]}</span></header>
            {(mode === 'patients' || mode === 'workspace' || mode === 'treatment') && <p>{stageLabels[w.profile.management_stage]} · 主治医生 {w.patient.attending_doctor || '未登记'}</p>}
            {mode === 'patients' && <nav aria-label={patientDisplayName(w.patient) + '档案工具'}>
              {[['profile','临床档案'], ['reports','检查资料'], ['timeline','诊疗时间线'], ['education','宣教资料参考']].map(([path, text]) => <Link key={path} to={href(id,path)}>{text}<ArrowRight size={14}/></Link>)}
            </nav>}
            {mode === 'screening' && <><p>检查登记 {w.timeline.encounters.length} · 上传资料 {docs.length} · 复核记录 {reviews.length}</p>
              <nav><Link to={href(id,'screening')}>诊断评估与分流</Link><Link to={href(id,'reports')}>核对资料</Link><Link to={href(id,'viewer')}>病理阅片</Link><Link to={href(id,'ocr')}>报告提取</Link></nav></>}
            {mode === 'treatment' && <><p>治疗记录 {treatments.length} 条</p><Link className="button button-secondary" to={href(id, targetFor(mode,w))}>维护方案与治疗记录<ArrowRight /></Link></>}
            {mode === 'followup' && <><p>随访计划 {plans.length} · 待复评反馈 {pending.feedback.length}</p><Link className="button button-secondary" to={href(id, targetFor(mode,w))}>制定计划 / 复评反馈<ArrowRight /></Link></>}
            {mode === 'messages' && <><p>{latest ? `${latest.role === 'patient' ? '患者留言' : '医疗团队回复'} · ${formatDate(latest.created_at)}` : '暂无沟通记录'}</p>
              {latest && <p className="doctor-message-preview">{latest.detail.notes}</p>}
              <Link className="button button-secondary" to={href(id, 'messages')}>{pending.awaitingReply ? '回复患者' : '进入患者对话'}<ArrowRight /></Link></>}
            {mode === 'appointments' && <><div className="doctor-schedules">
              {appointments.map(e => <p key={e.id}><span className="pt-tag">就诊意向</span> {e.detail.date ? formatDate(e.detail.date) : '未登记时间'} · {e.title}</p>)}
              {plans.map(e => <p key={e.id}><span className="pt-tag">随访安排</span> {e.detail.date ? formatDate(e.detail.date) : '未登记时间'} · {e.title}</p>)}
              {!appointments.length && !plans.length && <p>暂无就诊意向或随访安排</p>}
              </div><nav><Link to={href(id,'appointments')}>查看 / 登记就诊安排</Link><Link to={href(id,'followup')}>维护随访计划</Link></nav></>}
            {(mode === 'workspace' || mode === 'notifications') && <><nav>
              {!!pending.feedback.length && <Link to={href(id, targetFor('followup',w))}>待复评 {pending.feedback.length} 条反馈<ArrowRight /></Link>}
              {pending.awaitingReply && <Link to={href(id,'messages')}>患者留言待回复<ArrowRight /></Link>}
              {w.profile.lesion_nature === 'pending' && <Link to={href(id,'screening')}>诊断待明确<ArrowRight /></Link>}
              {!pending.feedback.length && !pending.awaitingReply && w.profile.lesion_nature !== 'pending' && <span>当前无上述待办</span>}
              </nav>{mode === 'notifications' && !!docs.length && <p><Link to={href(id,'reports')}>查看检查资料 · {docs.length} 份</Link></p>}{mode === 'notifications' && <Link className="doctor-history-link" to={href(id,'notifications')}>查看全部通知与记录 ({plans.length + reviews.length + messages.length})</Link>}</>}
          </article>
        })}
      </div>
      {!loading && !visible.length && <Empty title="暂无匹配患者" detail="可以调整搜索或筛选条件，或刷新患者列表。" />}
    </Panel>
  </>
}
