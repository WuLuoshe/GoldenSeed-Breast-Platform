import { HealthProgress } from '../../components/RecordStats'
import StaffIllustration from '../../components/workflow/StaffIllustration'
import PatientArt from '../../components/patient/PatientArt'
import { cancelledPlanIds, followupStatus } from '../../services/followupModel'
import { Link } from 'react-router-dom'
import {
  Alarm,
  ArrowRight,
  CalendarBlank,
  ChatsCircle,
  CheckCircle,
  Clock,
  FileText,
  UsersThree
} from '@phosphor-icons/react'
import '../../styles/highlight-pages.css'
import { Empty, Panel } from '../../components/patient/PatientUi'
import CareWave from '../../components/workflow/CareWave'
import { Heartbeat, Microscope, FolderOpen, FileMagnifyingGlass, ClockCounterClockwise } from '@phosphor-icons/react'
import EventCard from '../../components/workflow/EventCard'
import { patientCareStage } from '../../services/patientPresentation'
import { natureLabels, stageLabels } from '../../services/breastApi'
import { usePatientRecord } from '../../hooks/usePatientRecord'
import {
  canOpenTab,
  formatDate,
  patientBasePath
} from '../../layouts/workflowConfig'
import { useRoleWorkflow } from '../../layouts/WorkflowLayout'

const doctorKpis = [
  {
    label: '今日待诊患者',
    value: '12',
    note: '较昨日增加 2 人',
    tone: 'primary',
    Icon: UsersThree
  },
  {
    label: '随访超时预警',
    value: '3',
    note: '需要优先处理',
    tone: 'danger',
    Icon: Alarm
  },
  {
    label: '今日新检查报告',
    value: '8',
    note: '其中 5 份待复核',
    tone: 'success',
    Icon: FileText
  },
  {
    label: '待审批会诊',
    value: '2',
    note: 'MDT 协同任务',
    tone: 'warning',
    Icon: ChatsCircle
  }
]

const doctorTasks = [
  {
    title: '复查患者 A 的病理切片',
    detail: 'CAMELYON 转移灶标注 · 10:30 前',
    priority: '高优先级'
  },
  {
    title: '审核患者 B 的随访反馈',
    detail: '内分泌治疗打卡 · 今日完成',
    priority: '随访'
  },
  {
    title: '确认患者 C 的良恶性分流',
    detail: '病理与影像资料已归档',
    priority: '诊断'
  }
]

export default function Workspace() {
  const { patientRole, base, navPatientId, session } = useRoleWorkflow()
  const patientId = navPatientId
  const { data, loading, error } = usePatientRecord(patientId)
  const patientBase = patientId ? patientBasePath(base, patientId) : base
  const profile = data?.profile
  const events = data?.events || []
  // Clinical snapshots remain available in the health record and timeline.
  // The home feed focuses on day-to-day arrangements and patient interactions.
  const recentEvents = patientRole
    ? events.filter(item => !(item.kind === 'review' && item.title === '医生复核临床档案'))
    : events
  const { plans, next, open, past } = followupStatus(events)
  const latestMessage = events.filter(e => e.kind === 'message').sort((a,b)=>Date.parse(b.created_at)-Date.parse(a.created_at))[0]
  const canFollow = profile?.management_stage !== 'closed' && profile?.lesion_nature !== 'excluded'
  const showTasks = canFollow && open.length > 0
  const cancelled = cancelledPlanIds(events)
  const feedback = events.filter(item => item.kind === 'feedback' && !cancelled.has(item.detail.related_id))
  const reviewed = new Set(
    events
      .filter((item) => item.kind === 'task_complete')
      .map((item) => item.detail.related_id)
  )
  const doctorView = session.role === 'clinician' || session.role === 'admin'

  if (!patientId)
    return (
      <Panel>
        <Empty
          title="暂无可访问患者"
          detail="请确认后端演示病例已导入，并使用对应身份登录。"
        />
      </Panel>
    )

  if (loading && !data)
    return (
      <Panel>
        <p role="status">正在连接统一患者档案…</p>
      </Panel>
    )

  if (error || !data || !profile)
    return (
      <>
        {error && (
          <p role="alert" className="pt-error">
            {error}
          </p>
        )}
        <Panel>
          <Empty
            title="无法读取当前患者档案"
            detail="工作台总览会独立读取当前账号对应的患者，不依赖患者详情路由。"
          />
          {canOpenTab(session.role, 'patients') && (
            <Link className="button button-secondary" to={base + 'patients'}>前往患者列表</Link>
          )}
        </Panel>
      </>
    )

  if (doctorView) {
    const now = new Date()
    const hour = now.getHours()
    const greeting =
      hour < 6
        ? '凌晨好'
        : hour < 11
          ? '早上好'
          : hour < 14
            ? '中午好'
            : hour < 18
              ? '下午好'
              : '晚上好'
    const today = new Intl.DateTimeFormat('zh-CN', {
      year: 'numeric',
      month: 'long',
      day: 'numeric',
      weekday: 'long'
    }).format(now)
    const recentEvents = events.slice(-5).reverse()

    return (
      <div className="doctor-home-overview">
        <section className="doctor-greeting">
          <CareWave />
          <div>

            <h1>{greeting}，曾医生</h1>
            <div className="pt-actions">
              <Link className="button" to={base + 'patients'}>查看患者列表 <ArrowRight /></Link>
              <Link className="button button-secondary" to={patientBase + 'profile'}>当前患者档案</Link>
            </div>
          </div>
          <div className="doctor-date-card">
            <CalendarBlank size={23} />
            <div>
              <span>今天</span>
              <strong>{today}</strong>
            </div>
          </div>
        </section>

        <div className="doctor-home-columns">
          <Panel title="示例任务">
            <div className="doctor-task-list">
              {doctorTasks.map((task, index) => (
                <article className="doctor-task-item" key={task.title}>
                  <span className="doctor-task-check" aria-hidden="true">
                    {index === 0 ? <Clock size={18} /> : <CheckCircle size={18} />}
                  </span>
                  <div>
                    <h3>{task.title}</h3>
                    <p>{task.detail}</p>
                  </div>
                  <span className="doctor-task-priority">{task.priority}</span>
                </article>
              ))}
            </div>
            <Link className="doctor-section-link" to={base + 'patients'}>
              查看患者列表 <ArrowRight size={16} />
            </Link>
          </Panel>

          <Panel title="当前患者近期事件">
            {recentEvents.length ? (
              <div className="doctor-activity-timeline">
                {recentEvents.map((item) => (
                  <article className="doctor-activity-item" key={item.id}>
                    <span className="doctor-activity-dot" aria-hidden="true" />
                    <div>
                      <h3>{item.title}</h3>
                      <details><summary>查看记录</summary><p>{item.detail.notes || '已更新患者统一档案'}</p></details>
                      <time>{formatDate(item.created_at)}</time>
                    </div>
                  </article>
                ))}
              </div>
            ) : (
              <Empty
                title="暂无最近操作"
                detail="患者档案与随访记录更新后会显示在这里。"
              />
            )}
            <Link className="doctor-section-link" to={patientBase + 'timeline'}>
              查看完整时间线 <ArrowRight size={16} />
            </Link>
          </Panel>
        </div>

        <h2 className="pt-eyebrow">示例统计</h2>
        <section className="doctor-kpi-grid" aria-label="示例统计">
          {doctorKpis.map(({ label, value, note, tone, Icon }) => (
            <article className={`doctor-kpi-card is-${tone}`} key={label}>
              <div className="doctor-kpi-heading">
                <span>{label}</span>
                <span className="doctor-kpi-icon" aria-hidden="true">
                  <Icon size={23} weight="duotone" />
                </span>
              </div>
              <strong>{value}</strong>
              <p>{note}</p>
            </article>
          ))}
        </section>

        <section className="doctor-patient-snapshot">
          <div className="doctor-snapshot-heading">
            <div>

              <h2>当前患者档案快照</h2>
            </div>
            <Link className="button button-secondary" to={patientBase + 'profile'}>
              进入患者档案 <ArrowRight size={17} />
            </Link>
          </div>
          <div className="pt-stats">
            <Panel>
              <span><Heartbeat aria-hidden="true" />当前管理阶段</span>
              <h3>{patientRole ? patientCareStage(profile) : stageLabels[profile.management_stage]}</h3>
              <Link to={patientBase + 'profile'}>{patientRole ? '查看我的档案' : '查看临床字段'}</Link>
            </Panel>
            <Panel>
              <span><FileText aria-hidden="true" />{patientRole ? '历史记录' : '已保存流程记录'}</span>
              <strong>{events.length}</strong>
              <Link to={patientBase + 'timeline'}>查看时间线</Link>
            </Panel>
            <Panel>
              <span><CalendarBlank aria-hidden="true" />随访计划</span>
              <strong>{plans.length}</strong>
              <Link to={patientBase + 'followup'}>查看安排</Link>
            </Panel>
            <Panel>
              <span><ChatsCircle aria-hidden="true" />待复评反馈</span>
              <strong>
                {feedback.filter((item) => !reviewed.has(item.id)).length}
              </strong>
              <Link to={patientBase + 'followup'}>查看反馈</Link>
            </Panel>
          </div>
        </section>
      </div>
    )
  }

  return (
    <>
      {!patientRole && <Panel className="imaging-flow" title="资料处理流程"><p className="imaging-flow-steps" aria-label="接收资料、核对信息、阅片标注、处理报告、提交医生复核">{["接收资料", "核对信息", "阅片标注", "处理报告", "提交医生复核"].map((step,index) => <span key={step} className="imaging-flow-step">{index > 0 && <span aria-hidden="true" className="imaging-flow-arrow">→</span>}<span>{step}</span></span>)}</p><div className="pt-actions"><Link className="button button-secondary" to={patientBase+'reports'}><FolderOpen size={30} weight="regular" aria-hidden="true" />资料接收</Link><Link className="button button-secondary" to={patientBase+'viewer'}><Microscope size={30} weight="regular" aria-hidden="true" />阅片工作</Link><Link className="button button-secondary" to={patientBase+'ocr'}><FileMagnifyingGlass size={30} weight="regular" aria-hidden="true" />报告处理</Link><Link className="button button-secondary" to={patientBase+'timeline'}><ClockCounterClockwise size={30} weight="regular" aria-hidden="true" />处理记录</Link></div></Panel>}
      <section className="pt-hero care-start">
        <CareWave />
        <div>
          <span className="pt-tag pt-tag-teal">
            {patientRole ? patientCareStage(profile) : natureLabels[profile.lesion_nature]}
          </span>
          {!patientRole && <p>当前患者 · {data.patient.name || patientId.slice(0, 8)}</p>}
          <h1>{patientRole ? (showTasks ? '我的随访安排' : '我的检查与报告') : '影像工作概览'}</h1>
          {patientRole && canFollow && <p className="care-next">
            {next?.scheduledAt ? '下次随访 · ' + formatDate(next.scheduledAt) : open.length ? '暂无新的随访日期' : '暂无新随访安排'}
            {past.length > 0 && ' · ' + past.length + ' 项已到期未反馈'}
            {open.length > past.length && !next && ' · 有待定时间的计划'}
            {!!feedback.length && <Link to="/patient/followup#progress">查看反馈进度 →</Link>}
          </p>}
          <div className="pt-actions">
            {!patientRole && <Link className="button" to={patientBase + 'viewer'}><Microscope /> 打开阅片</Link>}
            <Link className={patientRole ? 'button' : 'button button-secondary'}
              to={patientRole ? (showTasks ? '/patient/followup' : patientBase + 'reports') : patientBase + 'profile'}>
              {patientRole ? (showTasks ? '查看随访安排' : '查看检查报告') : '查看医学档案'}
              <ArrowRight size={18} />
            </Link>
            <Link className="button button-secondary" to={patientBase + (patientRole ? 'messages' : 'ocr')}>
              {patientRole ? (latestMessage?.role === 'clinician' ? '查看医生回复' : '联系医疗团队') : '提取报告文字'}
            </Link>
          </div>
        </div>
        <div className="care-symbol" aria-hidden="true">
          {patientRole ? <PatientArt topic="workspace" /> : <StaffIllustration slides symbol={Microscope} />}
        </div>
      </section>
      <div className="pt-stats">
        <Panel className={patientRole ? 'kpi-card' : ''}>
          <span className={patientRole ? 'kpi-head' : ''}><Heartbeat aria-hidden="true" />当前管理阶段</span>
          <h3>{patientRole ? patientCareStage(profile) : stageLabels[profile.management_stage]}</h3>
          <Link to={patientBase + 'profile'}>{patientRole ? '查看我的档案' : '查看临床字段'}</Link>
        </Panel>
        <Panel className={patientRole ? 'kpi-card' : ''}>
          <span className={patientRole ? 'kpi-head' : ''}><FileText aria-hidden="true" />{patientRole ? '历史记录' : '已保存流程记录'}</span>
          <strong>{events.length}</strong>
          <Link to={patientBase + 'timeline'}>查看时间线</Link>
        </Panel>
        <Panel className={patientRole ? 'kpi-card' : ''}>
          <span className={patientRole ? 'kpi-head' : ''}><CalendarBlank aria-hidden="true" />随访计划</span>
          <strong>{plans.length}</strong>
          {patientRole && <Link to="/patient/followup">查看安排</Link>}
        </Panel>
        <Panel className={patientRole ? 'kpi-card' : ''}>
          <span className={patientRole ? 'kpi-head' : ''}><ChatsCircle aria-hidden="true" />待复评反馈</span>
          <strong>
            {feedback.filter((item) => !reviewed.has(item.id)).length}
          </strong>
          {patientRole && <Link to="/patient/followup#progress">查看反馈</Link>}
        </Panel>
      </div>
      {patientRole && <HealthProgress data={data} base={patientBase} home follow={canFollow} />}
      <Panel title="最近记录">
        {recentEvents.length ? (
          recentEvents
            .slice(-3)
            .reverse()
            .map((item) => (
              <EventCard
                key={item.id}
                event={item}
                patientId={patientId}
              />
            ))
        ) : (
          <Empty
            title="从第一次记录开始"
            detail="症状、报告、诊疗和随访记录保存后会显示在这里。"
          />
        )}
      </Panel>
    </>
  )
}
