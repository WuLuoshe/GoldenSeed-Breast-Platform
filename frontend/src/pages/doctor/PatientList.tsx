import { Link } from 'react-router-dom'
import { Empty, Panel } from '../../components/patient/PatientUi'
import {
  natureLabels,
  stageLabels
} from '../../services/breastApi'
import { sexLabels } from '../../layouts/workflowConfig'
import { useRoleWorkflow } from '../../layouts/WorkflowLayout'

export default function PatientList() {
  const { patients, base, patientRole } = useRoleWorkflow()
  return (
    <>
      <div className="pt-welcome">
        <div>
          <span className="pt-eyebrow">PATIENT CENTER</span>
          <h1>{patientRole ? '我的档案' : '患者列表'}</h1>
          <p>选择患者后进入其统一档案，后续页面切换会保留当前患者。</p>
        </div>
      </div>
      <Panel title={`可访问患者 · ${patients.length}`}>
        {patients.length ? (
          <div className="pt-stack">
            {patients.map((item) => (
              <article className="bw-event" key={item.id}>
                <div className="pt-between">
                  <h3>{item.name || `仿真患者 ${item.id.slice(0, 8)}`}</h3>
                  <span className="pt-tag">
                    {natureLabels[item.profile.lesion_nature]}
                  </span>
                </div>
                <p>
                  {sexLabels[item.sex] || '未说明'} · {item.age} 岁 ·{' '}
                  {stageLabels[item.profile.management_stage]} · 主治医生：
                  {item.attending_doctor || '未登记'}
                </p>
                <p>档案编号 {item.id}</p>
                <Link
                  className="button button-secondary"
                  to={`${base}patient/${item.id}/profile`}
                >
                  进入患者档案
                </Link>
              </article>
            ))}
          </div>
        ) : (
          <Empty
            title="暂无可访问患者"
            detail="请确认后端演示病例已导入，并使用对应身份登录。"
          />
        )}
      </Panel>
    </>
  )
}
