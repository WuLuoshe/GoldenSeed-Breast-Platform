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
import { Heartbeat, Microscope } from '@phosphor-icons/react'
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
  const plans = events.filter((item) => item.kind === 'followup_plan')
  const feedback = events.filter((item) => item.kind === 'feedback')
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
            <span className="pt-eyebrow">DOCTOR WORKSPACE · DAILY OVERVIEW</span>
            <h1>{greeting}，曾医生</h1>
            <p>这里是今天的诊疗概览，建议优先处理高风险随访与待复核报告。</p>
          </div>
          <div className="doctor-date-card">
            <CalendarBlank size={23} />
            <div>
              <span>今天</span>
              <strong>{today}</strong>
            </div>
          </div>
        </section>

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
                      <p>{item.detail.notes || '已更新患者统一档案'}</p>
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

        <section className="doctor-patient-snapshot">
          <div className="doctor-snapshot-heading">
            <div>
              <span className="pt-eyebrow">CURRENT PATIENT SNAPSHOT</span>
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
              <span><FileText aria-hidden="true" />已保存流程记录</span>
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
      <div className="pt-welcome">
        <div>
          <span className="pt-eyebrow">CONTINUITY OF CARE</span>
          <h1>{patientRole ? '您好，关注今天的健康' : '以同一份档案，连接诊疗与随访'}</h1>
          <p>{patientRole ? '一起关注近期安排，每一次记录都帮助医疗团队更了解您。' : '从检查评估到良恶性分流，再到后续管理，每一步都可追溯。'}</p>
        </div>
        <span className="pt-tag pt-tag-teal">
          {patientRole ? patientCareStage(profile) : natureLabels[profile.lesion_nature]}
        </span>
      </div>
      <section className="pt-hero">
        <CareWave />
        <div>
          <span className="pt-eyebrow">BREAST TUMOR CARE</span>
          <h2>
            {patientRole ? '每一步安排，都有迹可循。' : profile.lesion_nature === 'malignant'
              ? '诊疗有序，关怀持续。'
              : '关注变化，让健康管理更从容。'}
          </h2>
          <p>
            当前阶段 · {patientRole ? patientCareStage(profile) : stageLabels[profile.management_stage]}
            。患者反馈与医生复评独立留存，共享统一时间线。
          </p>
          <Link
            className="button"
            to={patientRole ? (plans.length ? '/patient/followup' : patientBase + 'reports') : patientBase + 'profile'}
          >
            {patientRole ? (plans.length ? '查看随访安排' : '查看检查报告') : '查看医学档案'}
            <ArrowRight size={18} />
          </Link>
        </div>
        <div className="care-symbol" aria-hidden="true">
          {patientRole ? <Heartbeat weight="duotone" /> : <Microscope weight="duotone" />}
        </div>
      </section>
      <div className="pt-stats">
        <Panel>
          <span><Heartbeat aria-hidden="true" />当前管理阶段</span>
          <h3>{patientRole ? patientCareStage(profile) : stageLabels[profile.management_stage]}</h3>
          <Link to={patientBase + 'profile'}>{patientRole ? '查看我的档案' : '查看临床字段'}</Link>
        </Panel>
        <Panel>
          <span><FileText aria-hidden="true" />已保存流程记录</span>
          <strong>{events.length}</strong>
          <Link to={patientBase + 'timeline'}>查看时间线</Link>
        </Panel>
        <Panel>
          <span><CalendarBlank aria-hidden="true" />随访计划</span>
          <strong>{plans.length}</strong>
          {patientRole && <Link to={patientBase + 'followup'}>查看安排</Link>}
        </Panel>
        <Panel>
          <span><ChatsCircle aria-hidden="true" />待复评反馈</span>
          <strong>
            {feedback.filter((item) => !reviewed.has(item.id)).length}
          </strong>
          {patientRole && <Link to={patientBase + 'followup'}>查看反馈</Link>}
        </Panel>
      </div>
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
