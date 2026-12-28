import { chartColor } from '../../components/chartColors'
import { Segments } from '../../components/DistributionChart'
import { doctorStats, distribution } from '../../services/workspaceStats'
import { useDirectoryActivation } from '../../hooks/useDirectoryActivation'
import { followupStatus } from '../../services/followupModel'
import { DoctorDesk } from './DoctorDesk'
import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { ArrowClockwise, ArrowRight, MagnifyingGlass, ChatsCircle, FileText, Stethoscope, Heartbeat } from '@phosphor-icons/react'
import { Panel, Empty } from '../../components/patient/PatientUi'
import { useRoleWorkflow } from '../../layouts/WorkflowLayout'
import { natureLabels, stageLabels } from '../../services/breastApi'
import { doctorPending, loadDoctorRecord } from '../../services/doctorWorklist'
import type { DoctorRecord } from '../../services/doctorWorklist'
import { doctorTabs, patientDisplayName, roles } from '../../layouts/workflowConfig'
import { CopilotVisibilitySwitch } from '../../components/agent/CopilotVisibility'
import '../../styles/doctor-hub.css'
import '../../styles/doctor-overview.css'

function StageChart({ rows, loading, active, choose }: { active:string; choose:(key:string)=>void; rows: DoctorRecord[]; loading: boolean }) {
  const groups = distribution(rows.map(row=>row.record.profile.management_stage),stageLabels,true)
    .map(item=>({...item,color:chartColor(item.key)})).filter(item=>item.count)
  let end = 0
  const slices = groups.map(({ count, color }) => {
    const start = end
    end += count / rows.length * 360
    return color + ' ' + start + 'deg ' + end + 'deg'
  })
  return <div className="desk-stages">
    <div className="desk-ring" style={{background: !loading && slices.length ? 'conic-gradient(' + slices.join(',') + ')' : '#d9e6f7'}}>
      {!loading && groups.length>0 && <svg className="rs-ring" viewBox="0 0 100 100" aria-hidden="true">
        {groups.map((group,i)=><circle key={group.key} cx="50" cy="50" r="45" fill="none"
          stroke="transparent" strokeWidth="10" pathLength="100"
          strokeDasharray={100*group.count/rows.length+' 100'}
          strokeDashoffset={-100*groups.slice(0,i).reduce((n,g)=>n+g.count,0)/rows.length}
          onClick={()=>choose(active===group.key?'':group.key)} />)}
      </svg>}
      <div><strong>{loading ? '—' : rows.length}</strong>已载入患者</div>
    </div>
    <div>
      <h3>诊疗阶段分布</h3>
      {loading ? '暂无可用统计' : !rows.length ? '暂无可用记录' : groups.map(group =>
        <button type="button" className="desk-legend" key={group.key} aria-pressed={active===group.key} onClick={()=>choose(active===group.key?'':group.key)}><i style={{background: group.color}} />{group.label}<b>{group.count} 位</b></button>)}
    </div>
  </div>
}

type Mode = 'workspace' | 'patients' | 'screening' | 'treatment' | 'followup' | 'appointments' | 'messages' | 'notifications' | 'account'
const descriptions: Partial<Record<Mode, string>> = {
  workspace: '从患者反馈、留言与检查资料开始今天的工作。',
  account: '管理当前登录会话与个人工作入口。'
}
export default function DoctorHub({ mode }: { mode: Mode }) {
  const { patients, refreshPatients, logout, session } = useRoleWorkflow()
  const [loaded, setRecords] = useState<DoctorRecord[]>([])
  const [failed, setFailed] = useState<string[]>([])
  const [loading, setLoading] = useState(mode!=='account')
  const [showTasks,setShowTasks] = useState(false)
  const [revision, setRevision] = useState(0)
  useDirectoryActivation(() => setRevision(n=>n+1))
  const location = useLocation()
  const navigate = useNavigate()
  // Keep search terms out of URLs while supporting browser Back.
  const query: string = location.state?.query ?? ''
  const filter: string = location.state?.filter ?? 'all'
  const searchWith = (query: string, filter: string) =>
    navigate(location.pathname, { replace: true, state: { query, filter } })
  useEffect(() => {
    if (mode === 'account') return
    let current = true
    setLoading(true)
    // Retained sections must keep their height during background refresh.
    // Clearing rows here makes the next section jump under the viewport and
    // can oscillate the active route as each section refreshes on activation.
    setRecords(previous => previous.filter(row => patients.some(patient => patient.id === row.id)))
    setFailed([])
    void (async () => {
      const good: DoctorRecord[] = [], bad: string[] = []
      // Bound requests and discard old results after navigation or account changes.
      for (let offset = 0; offset < patients.length; offset += 4) {
        const batch = patients.slice(offset, offset + 4)
        const responses = await Promise.allSettled(batch.map(p => loadDoctorRecord(p.id)))
        if (!current) return
        responses.forEach((response, i) => response.status === 'fulfilled'
          ? good.push({ id: batch[i].id, record: response.value }) : bad.push(batch[i].id))
      }
      if (current) { setRecords(good); setFailed(bad); setLoading(false) }
    })()
    return () => { current = false }
  }, [patients, revision, mode])
  const allowed = new Set(patients.map(p=>p.id))
  const records = loaded.filter(r=>allowed.has(r.id))
  const title = doctorTabs.find(t => t.path === mode)?.label || '医生工作台'
  const href = (id: string, page: string) => `/doctor/patient/${id}/${page}`
  const searched = records.filter(({ id, record: w }) => {
    const pending = doctorPending(w)
    const match = [patientDisplayName(w.patient), id, w.patient.age, natureLabels[w.profile.lesion_nature], w.patient.attending_doctor].join(' ').toLowerCase().includes(query.trim().toLowerCase())
    const status = filter === 'all' || filter === w.profile.lesion_nature ||
      filter === 'docs' && w.events.some(e=>e.kind==='document') ||
      filter === 'past' && followupStatus(w.events).past.length > 0 ||
      filter === 'pending_feedback' && pending.feedback.length > 0 || filter === 'awaiting_reply' && Boolean(pending.awaitingReply)
    return match && status
  })
  const { groups, matches } = doctorStats(mode,searched)
  const metric = matches.has(location.state?.metric) ? location.state.metric as string : ''
  const stage = mode==='workspace' ? location.state?.stage || '' : ''
  const selectMetric = (metric:string,stage = '') =>
    navigate(location.pathname, {replace:true,state:{query, filter, metric, stage}})
  const visible = searched.filter(row=> (!metric || matches.get(metric)?.has(row.id)) &&
    (!stage || row.record.profile.management_stage === stage))
  const tasks = metric.startsWith('0:') || (!metric.startsWith('2:') && showTasks)
  const displayed = mode==='workspace' ? [groups[tasks?0:2], groups[1]] : groups
  const summary = groups.length > 0 && <div className="rs-box rs-dashboard">
    {displayed.map((group,index)=><Segments key={group.title}
      heading={mode==='workspace' && index===0 && <select className="rs-topic" aria-label="概览统计内容"
        value={tasks?'tasks':'records'} onChange={e=>{
          setShowTasks(e.target.value==='tasks')
          if (metric && !metric.startsWith('1:')) selectMetric('')
        }}>
        <option value="records">诊疗记录构成</option>
        <option value="tasks">待办与资料构成</option>
      </select>} {...group} note={searched.length?group.note:undefined}
      active={group.items.some(i=>i.key===metric)?metric:''} choose={key=>selectMetric(key)}
      empty={loading?'正在汇总…':!records.length && failed.length?'档案未加载，无法统计':!searched.length?'暂无匹配档案':'暂无对应记录'}/>)}
  </div>
  const noData = loading || (!records.length && failed.length>0)
  const counts = {
    feedback: records.reduce((n, r) => n + doctorPending(r.record).feedback.length, 0),
    reply: records.filter(r => doctorPending(r.record).awaitingReply).length,
    pending: records.filter(r => r.record.profile.lesion_nature === 'pending').length,
    docs: records.reduce((n,r) => n + r.record.events.filter(e => e.kind === 'document').length, 0)
  }
  const search = (
      <div className="record-search">
        <label><MagnifyingGlass /><input aria-label="搜索患者" type="search" placeholder="姓名、档案编号或主治医生" value={query} onChange={e => searchWith(e.target.value,filter)} /></label>
        <select aria-label="筛选患者" value={filter} onChange={e => searchWith(query,e.target.value)}>
          <option value="all">全部患者</option><option value="pending">诊断待定</option><option value="benign">良性</option>
          <option value="malignant">恶性</option><option value="excluded">排除肿瘤</option>
          <option value="past">到期未反馈</option><option value="docs">已上传资料</option>
          <option value="pending_feedback">待复评反馈</option><option value="awaiting_reply">待回复患者</option>
        </select>
        {(query || filter !== 'all') && <button className="pt-text-button" onClick={() => { searchWith('','all') }}>重置</button>}
      </div>
  )
  const overview = mode === 'workspace' || mode === 'account'
  const refreshButton = <button className="button button-secondary" disabled={loading} onClick={async () => {
      if (await refreshPatients()) setRevision(n => n + 1)
    }}><ArrowClockwise />{loading ? '正在刷新…' : '刷新工作列表'}</button>
  const greeting = <div className={overview ? 'doctor-hub-heading' : 'dd-tools'}>
    {overview ? <div><h1>{title}</h1><p>{descriptions[mode]}</p></div> : search}
    {mode !== 'account' && refreshButton}</div>

  if (mode === 'account') return <>{greeting}<Panel title="登录与工作设置">
    <dl className="pt-details"><div><dt>当前身份</dt><dd>{roles[session.role]}</dd></div>
      <div><dt>工作范围</dt><dd>当前账号有权访问的患者档案</dd></div>
      <div><dt>会话状态</dt><dd>{session.localDemo ? '本地模拟演示' : '已登录'}</dd></div></dl>
    <div className="pt-actions"><Link className="button button-secondary" to="/doctor/patients">患者管理</Link>
      <button className="button" onClick={logout}>退出当前账号</button></div>
    <p className="pt-caption">密码与身份由现有认证服务管理，个人设置不提供修改医生诊断权限的操作。</p>
    <CopilotVisibilitySwitch />
  </Panel></>

  return <>{mode === 'workspace' ? (
      <section className="desk-overview">
        <div><h2>诊疗工作概览</h2>
          <div className="desk-links">
            <Link className="button" to="/doctor/patients">患者管理 <ArrowRight /></Link>
            <Link className="button button-secondary" to="/doctor/notifications">消息与待办</Link>
            {refreshButton}
          </div>
        </div>
        <StageChart rows={searched} loading={noData} active={stage} choose={key=>selectMetric('',key)} />
      </section>
    ) : greeting}
    {loading && !records.length && <p role="status">正在汇总 {patients.length} 位患者的工作记录…</p>}
    {!!failed.length && <p role="alert" className="pt-error">{failed.length} 份档案读取失败，以下结果不完整。请刷新重试。失败档案 {failed.map(id => id.slice(0,8)).join('、')}</p>}
    {mode === 'workspace' && <div className="doctor-hub-kpis">
      {[['待复评反馈', counts.feedback, Heartbeat, 'followup', 'pending_feedback'], ['待回复患者', counts.reply, ChatsCircle, 'messages', 'awaiting_reply'],
        ['诊断待明确', counts.pending, Stethoscope, 'screening', 'pending'], ['已上传资料', counts.docs, FileText, 'patients', 'docs']].map(([label, count, Icon, target, preset]) => {
          const Symbol = Icon as typeof Heartbeat
          return <Link key={String(label)} to={'/doctor/' + target} state={{filter:preset}} className="kpi-card"><span className="kpi-head"><Symbol aria-hidden="true" /><span>{String(label)}</span></span><strong>{noData ? '—' : count as number}</strong></Link>
        })}
    </div>}
    {mode!=='notifications' && summary}
    {mode !== 'workspace' ? (visible.length ? <DoctorDesk key={mode} mode={mode} rows={visible} metric={metric.split(':')[1]} /> :
      !loading && <Empty title="暂无匹配患者" detail="请调整筛选条件或刷新工作列表。" />) :
    <Panel title="患者工作列表" action={<span>{visible.length} 位患者</span>}>
      {search}
      {stage && <button className="pt-text-button" onClick={()=>selectMetric('')}>{stageLabels[stage] || '其他阶段'} × 清除筛选</button>}
      <div className="doctor-hub-list">
        {visible.map(({ id, record: w }) => {
          const pending = doctorPending(w)
          return <article className="doctor-hub-patient" key={id}>
            <header><div><Link to={href(id, 'profile')}><strong>{patientDisplayName(w.patient)}</strong></Link>
              <span>{w.patient.age} 岁 · {w.patient.sex === 'female' ? '女' : w.patient.sex === 'male' ? '男' : '性别未说明'} · {id.slice(0,8)}</span></div>
              <span className="pt-tag">{natureLabels[w.profile.lesion_nature]}</span></header>
            <p>{stageLabels[w.profile.management_stage]} · 主治医生 {w.patient.attending_doctor || '未登记'}</p>
            <nav>
              {pending.feedback.map(item => <Link key={item.id} to={href(id, w.profile.management_stage === 'stage3_followup' ? 'stage3' : 'followup') + '#feedback-' + item.id}>
                待复评 · {new Date(item.created_at).toLocaleString('zh-CN')}<ArrowRight /></Link>)}
              {pending.awaitingReply && <Link to={href(id,'messages')}>患者留言待回复<ArrowRight /></Link>}
              {w.profile.lesion_nature === 'pending' && <Link to={href(id,'screening')}>诊断待明确<ArrowRight /></Link>}
              {!pending.feedback.length && !pending.awaitingReply && w.profile.lesion_nature !== 'pending' && <span>当前无上述待办</span>}
              </nav>
          </article>
        })}
      </div>
      {!loading && !visible.length && <Empty title="暂无匹配患者" detail="可以调整搜索或筛选条件，或刷新患者列表。" />}
    </Panel>}
  </>
}
