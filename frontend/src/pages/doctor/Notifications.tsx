import { Link } from 'react-router-dom'
import { Bell, CaretRight } from '@phosphor-icons/react'
import { Empty, Panel } from '../../components/patient/PatientUi'
import { useWorkflow } from '../../layouts/PatientLayout'
import { canOpenTab, patientTabs, workflowTabs } from '../../layouts/workflowConfig'

const shortcuts = ['profile', 'timeline', 'messages']

export default function Notifications() {
  const { plans, eventCard, events, patientRole, patientBase, session } = useWorkflow()
  const notices = [...plans, ...events.filter(item =>
    ['task_complete', 'review', 'message'].includes(item.kind)
  ).reverse()]
  const links = (patientRole ? patientTabs : workflowTabs).filter(item =>
    shortcuts.includes(item.path) && canOpenTab(session.role, item.path)
  )
  return (
    <Panel title="消息与复诊提醒" icon={<Bell aria-hidden="true" />} action={<span>共 {notices.length} 条</span>}>
      {notices.map(eventCard)}
      {!notices.length && (
        <Empty title="暂无通知" detail="医生计划、复评及医患留言会显示在这里。" />
      )}
      <nav className="care-links" aria-label="相关功能">
        {links.map(({ path, label, icon: Icon }) => (
          <Link key={path} to={patientBase + path}>
            <Icon size={20} aria-hidden="true" />{label}<CaretRight aria-hidden="true" />
          </Link>
        ))}
      </nav>
    </Panel>
  )
}
