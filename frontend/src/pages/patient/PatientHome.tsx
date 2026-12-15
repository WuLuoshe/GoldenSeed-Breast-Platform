import { Link } from 'react-router-dom'
import {
  ArrowRight,
  Scan,
  CalendarCheck,
  Files,
  Heartbeat,
  ShieldCheck,
  ArrowUpRight,
  Clock
} from '@phosphor-icons/react'
import { Panel, Empty } from '../../components/patient/PatientUi'
import { dateTime, reportStatus } from '../../services/patientApi'
import { usePatient } from '../../services/PatientContext'

export default function PatientHome() {
  const { data, catalog } = usePatient()
  if (!data || !catalog) return null
  const diagnosed = data.clinical?.verified
  const latest = data.reports[0]
  const upcoming = data.appointments
    .filter(
      (item) => item.status === 'booked' && new Date(item.slot) > new Date()
    )
    .sort((a, b) => a.slot.localeCompare(b.slot))
  const tasks = data.tasks.filter((item) => !item.done)
  const links = [
    {
      to: 'screening',
      icon: Scan,
      title: 'AI 辅助筛查',
      subtitle: '上传照片，记录乳腺变化'
    },
    {
      to: 'reports',
      icon: Files,
      title: '我的报告',
      subtitle: '查看分析与审核进度'
    },
    {
      to: 'appointments',
      icon: CalendarCheck,
      title: '预约就诊',
      subtitle: '按需连接专业关怀'
    },
    {
      to: 'followup',
      icon: Heartbeat,
      title: '康复随访',
      subtitle: '记录每日恢复情况'
    }
  ]
  return (
    <div className="pt-stack">
      <div className="pt-welcome">
        <div>
          <span className="pt-eyebrow">YOUR HEALTH, CONNECTED</span>
          <h1>{data.profile?.name}，您好</h1>
          <p>关注每一次变化，让健康管理更从容。</p>
        </div>
        <span className="pt-tag pt-tag-teal">
          <ShieldCheck size={16} />
          {diagnosed
            ? '康复管理 · 虚构样例'
            : data.profile?.selfDiagnosed
              ? '自述确诊 · 待医生核实'
              : '日常健康管理'}
        </span>
      </div>
      <section className="pt-hero">
        <div>
          <span className="pt-eyebrow">
            {diagnosed
              ? 'RECOVERY & FOLLOW-UP'
              : 'EARLY ATTENTION, BETTER CARE'}
          </span>
          <h2>
            {diagnosed ? (
              <>
                把康复的每一步，
                <br />
                记录在这里。
              </>
            ) : (
              <>
                从关注乳腺开始，
                <br />
                把健康握在手中。
              </>
            )}
          </h2>
          <p>
            {diagnosed
              ? '查看随访安排，记录进食、上肢活动与疼痛变化，让复诊沟通更充分。'
              : '上传乳腺照片、完成症状自查，建立属于自己的连续健康记录。'}
          </p>
          <Link
            className="button"
            to={diagnosed ? '/patient/followup' : '/patient/screening'}
          >
            {diagnosed ? '查看随访任务' : '开始一次辅助筛查'}
            <ArrowRight size={18} />
          </Link>
          <small>AI 为辅助筛查 · 当前使用模拟分析服务</small>
        </div>
        <img src="/assets/login-patient.jpg" alt="乳腺健康关怀插画" />
      </section>
      <div className="pt-quick-grid">
        {links.map((item) => (
          <Link className="pt-quick" to={'/patient/' + item.to} key={item.to}>
            <span className="pt-icon-tile">
              <item.icon size={25} />
            </span>
            <div>
              <h3>{item.title}</h3>
              <p>{item.subtitle}</p>
            </div>
            <ArrowUpRight size={18} />
          </Link>
        ))}
      </div>
      <div className="pt-stats">
        <Panel>
          <span>筛查记录</span>
          <strong>
            {data.reports.length}
            <small>份</small>
          </strong>
          <Link to="/patient/reports">
            查看全部报告
            <ArrowRight size={14} />
          </Link>
        </Panel>
        <Panel>
          <span>待审核申请</span>
          <strong>
            {
              data.reports.filter((item) => item.status === 'review_pending')
                .length
            }
            <small>份</small>
          </strong>
          <p>AI 与医生意见独立展示</p>
        </Panel>
        <Panel>
          <span>近期预约</span>
          <strong>
            {upcoming.length}
            <small>次</small>
          </strong>
          <p>本地演示预约，未向医院挂号</p>
        </Panel>
        <Panel>
          <span>待完成随访</span>
          <strong>
            {tasks.length}
            <small>项</small>
          </strong>
          <Link to="/patient/followup">
            查看随访计划
            <ArrowRight size={14} />
          </Link>
        </Panel>
      </div>
      <div className="pt-columns">
        <div className="pt-stack">
          <Panel
            title="最近一次筛查"
            action={
              <Link to="/patient/reports">
                全部报告
                <ArrowRight size={15} />
              </Link>
            }
          >
            {latest ? (
              <div className="pt-report-preview">
                <span className="pt-tag">{reportStatus[latest.status]}</span>
                <h3>乳腺辅助筛查记录</h3>
                <p>{dateTime(latest.created)}</p>
                <p>
                  {latest.ai?.summary || '照片已保存，可继续模拟分析流程。'}
                </p>
                <Link
                  className="text-link"
                  to={'/patient/reports/' + latest.id}
                >
                  查看报告详情
                  <ArrowRight size={16} />
                </Link>
              </div>
            ) : (
              <Empty
                title="从第一份乳腺记录开始"
                detail="照片和症状将保存在您的个人报告中。"
                to="/patient/screening"
                label="开始筛查"
              />
            )}
          </Panel>
          <Panel
            title="为您推荐"
            action={
              <Link to="/patient/education">
                更多科普
                <ArrowRight size={15} />
              </Link>
            }
          >
            <div className="pt-article-list">
              {catalog.articles.slice(0, 3).map((article, index) => (
                <Link key={article.id} to={'/patient/education/' + article.id}>
                  <span className={'pt-article-icon tone-' + index}>
                    <BookIcon index={index} />
                  </span>
                  <div>
                    <span className="pt-eyebrow">{article.category}</span>
                    <h3>{article.title}</h3>
                    <p>{article.summary}</p>
                  </div>
                  <ArrowUpRight size={18} />
                </Link>
              ))}
            </div>
          </Panel>
        </div>
        <div className="pt-stack">
          <Panel title="就诊与复诊提醒">
            {upcoming.length ? (
              upcoming.slice(0, 3).map((item) => (
                <Link
                  key={item.id}
                  className="pt-appointment-mini"
                  to={'/patient/appointments/' + item.id}
                >
                  <CalendarCheck size={23} />
                  <div>
                    <strong>
                      {
                        catalog.doctors.find(
                          (doctor) => doctor.id === item.doctor
                        )?.department
                      }
                    </strong>
                    <p>{dateTime(item.slot)}</p>
                    <small>演示预约</small>
                  </div>
                </Link>
              ))
            ) : (
              <Empty
                title="暂无近期预约"
                detail="有就医需求时，可查看科室与医生。"
                to="/patient/appointments"
                label="查看预约"
              />
            )}
            {data.preferences.reminders &&
              tasks.map((task) => (
                <Link
                  className="pt-appointment-mini"
                  key={task.id}
                  to="/patient/followup"
                >
                  <Clock size={22} />
                  <div>
                    <strong>{task.title}</strong>
                    <p>{dateTime(task.due)}</p>
                  </div>
                </Link>
              ))}
          </Panel>
          <Panel title="健康档案">
            <p>
              {data.profile?.selfDiagnosed
                ? '已保存自述确诊资料，医生核实状态单独管理。'
                : '您的个人健康资料已保存，可随时更新症状与生活习惯。'}
            </p>
            <Link className="text-link" to="/patient/profile">
              管理我的档案
              <ArrowRight size={16} />
            </Link>
          </Panel>
        </div>
      </div>
    </div>
  )
}
function BookIcon({ index }: { index: number }) {
  const Icon = [ShieldCheck, Heartbeat, Scan][index]
  return <Icon size={25} />
}
