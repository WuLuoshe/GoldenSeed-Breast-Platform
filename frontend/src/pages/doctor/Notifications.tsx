import { Empty, Panel } from '../../components/patient/PatientUi'
import { useWorkflow } from '../../layouts/PatientLayout'

export default function Notifications() {
  const { plans, eventCard, events } = useWorkflow()
  return (
    <Panel title="消息与复诊提醒">
      {plans.map(eventCard)}
      {events
        .filter((item) =>
          ['task_complete', 'review', 'message'].includes(item.kind)
        )
        .slice()
        .reverse()
        .map(eventCard)}
      {!plans.length &&
        !events.some((item) =>
          ['task_complete', 'review', 'message'].includes(item.kind)
        ) && (
          <Empty
            title="暂无通知"
            detail="医生计划、复评及医患留言会显示在这里。"
          />
        )}
    </Panel>
  )
}
