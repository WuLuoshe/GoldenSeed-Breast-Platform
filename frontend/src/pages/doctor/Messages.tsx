import { Empty, Panel } from '../../components/patient/PatientUi'
import { useWorkflow } from '../../layouts/PatientLayout'

export default function Messages() {
  const { eventForm, patientRole, events, eventCard } = useWorkflow()
  return (
    <>
      <Panel title={patientRole ? "医患沟通" : "回复当前患者"}>
        <p>留言进入当前统一患者档案，医生与患者可在各自账号下读取和回复。</p>
        {eventForm('message', patientRole ? '患者留言' : '医生回复')}
      </Panel>
      <Panel title="历史沟通记录">
        {events.filter((item) => item.kind === 'message').map(eventCard)}
        {!events.some((item) => item.kind === 'message') && (
          <Empty
            title="暂无留言"
            detail="保存后会显示发送者角色和时间，不会自动生成医生回复。"
          />
        )}
      </Panel>
    </>
  )
}
