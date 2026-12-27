import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import { Segments } from '../../components/RecordStats'
import { timelineStats } from '../../services/workspaceStats'
import { CalendarCheck, ChartLineUp, Images, MagnifyingGlass } from '@phosphor-icons/react'
import { Empty, Panel } from '../../components/patient/PatientUi'
import { eventLabels } from '../../services/breastApi'
import { formatDate } from '../../layouts/workflowConfig'
import { useWorkflow } from '../../layouts/PatientLayout'

const kinds = { ...eventLabels, encounter: '检查登记', followup_plan: '随访安排' }

export default function Timeline() {
  const { session, clinician, patientRole, kindFilter, setKindFilter, query, setQuery, filteredEvents, eventCard, data } = useWorkflow()
  const {state}=useLocation()
  useEffect(()=>{
    if (!state?.continuousScroll && state?.recordKind && Object.hasOwn(kinds,state.recordKind)) {
      setKindFilter(state.recordKind)
      setQuery('')
    }
  },[state,setKindFilter,setQuery])
  const planIds = new Set(data.events.filter(e => e.kind === 'followup_plan').map(e => e.id))
  const archive = [
    ...data.timeline.encounters.map(item => ({
      key: 'visit-' + item.id, kind: 'encounter', date: item.captured_at,
      title: '检查登记', info: (item.status === 'registered' ? '已登记' : '已评估') + ' · ' + item.images.length + ' 份影像',
      location: item.location_code || '未注明部位', Icon: Images
    })),
    ...data.timeline.followups.filter(item => !planIds.has(item.id)).map(item => ({
      key: 'plan-' + item.id, kind: 'followup_plan', date: item.scheduled_at,
      title: '既有随访计划', info: item.status === 'completed' ? '已完成' : '待完成',
      location: '', Icon: CalendarCheck
    }))
  ]
  const matchingArchive = archive.filter(item =>
    [item.title, item.info, item.location, formatDate(item.date)].join(' ').includes(query.trim()))
  const metrics = timelineStats([...filteredEvents, ...matchingArchive].map(item=>item.kind))
  const accepts = (item:{kind:string}) => kindFilter==='all'||item.kind===kindFilter
  const rows = [
    ...filteredEvents.filter(accepts).map(event => ({ key: event.id, date: event.created_at, content: eventCard(event) })),
    ...matchingArchive.filter(accepts).map(({ key, date, title, info, location, Icon }) => ({
      key, date, content: (
        <article className="bw-event care-event" data-event-kind="encounter">
          <Icon className="care-event-icon" aria-hidden="true" />
          <div className="pt-between"><h3>{title}</h3><span className="pt-tag">{info}</span></div>
          <time>{formatDate(date)}</time>
          {location && <details><summary>检查部位</summary><p>{location}</p></details>}
        </article>
      )
    }))
  ].sort((a,b) => Date.parse(b.date) - Date.parse(a.date))
  const day = (date: string) => new Date(date).toLocaleDateString('zh-CN')
  return (
    <Panel title={patientRole ? "就医历程" : session.role === "screener" ? "处理记录" : "诊疗时间线"} icon={<ChartLineUp />} action={<span>共 {rows.length} 条</span>}>
      <div className="record-search">
        <select aria-label="记录类型" value={kindFilter} onChange={e => setKindFilter(e.target.value)}>
          <option value="all">全部类型</option>
          {kindFilter!=='all' && !Object.hasOwn(kinds,kindFilter) && <option value={kindFilter}>其他记录</option>}
          {Object.entries(kinds).map(([key,label]) => <option key={key} value={key}>{label}</option>)}
        </select>
        <label>
          <MagnifyingGlass aria-hidden="true" />
          <input type="search" aria-label="搜索时间线" value={query} onChange={e => setQuery(e.target.value)} placeholder="名称、时间或说明" />
        </label>
        {(query || kindFilter !== 'all') && <button className="pt-text-button" onClick={() => {
          setQuery('')
          setKindFilter('all')
        }}>重置</button>}
      </div>
      {(patientRole || clinician) && <div className="rs-box">
        <Segments title="记录分布" note={'搜索范围内共 '+(filteredEvents.length+matchingArchive.length)+' 条'}
          items={metrics} active={kindFilter==='all'?'':kindFilter} choose={key=>setKindFilter(key||'all')}/>
      </div>}
      <ol className="record-rail">
        {rows.map(({ key, date, content }, index) => (
          <li key={key}>
            {(!index || day(date) !== day(rows[index-1].date)) && <strong>{day(date)}</strong>}
            {content}
          </li>
        ))}
      </ol>
      {!rows.length && <Empty title="暂无匹配记录" detail="可调整筛选条件或稍后查看。" />}
    </Panel>
  )
}
