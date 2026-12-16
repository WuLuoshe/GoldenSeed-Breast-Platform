import { Panel, Empty } from '../../components/patient/PatientUi'
import { useWorkflow } from '../../layouts/PatientLayout'

export default function PatientTreatment() {
  const { events, eventCard, profile } = useWorkflow()
  const records = events.filter(item => item.kind === 'treatment').slice().reverse()
  return <>
    <Panel title="我的治疗与复查安排">
      <p>这里汇总医疗团队为您记录的安排。如有疑问，可通过“医患沟通”联系医疗团队。</p>
      <p>{profile.clinical_summary || '医疗团队尚未登记诊疗意见。'}</p>
    </Panel>
    <Panel title="医生记录与注意事项">
      {records.length ? records.map(eventCard) : <Empty title="暂无诊疗安排" detail="医生记录方案后会在这里展示，请以医疗团队的实际安排为准。" />}
    </Panel>
  </>
}
