import { lazy, Suspense } from 'react'
import { useNavigate } from 'react-router-dom'
import '../../styles/highlight-pages.css'
import { patientDisplayName } from '../../layouts/workflowConfig'
import { useWorkflow } from '../../layouts/PatientLayout'

const WsiWorkspace = lazy(() => import('../WsiWorkspace'))

export default function Viewer() {
  const { currentPatient, patientBase, session } = useWorkflow()
  const navigate = useNavigate()
  if (session.role === 'patient') return <p>切片标注由医务人员操作。</p>
  return (
    <>
      <div className="pt-welcome">
        <div>
          <span className="pt-eyebrow">PATHOLOGY VIEWER</span>
          <h1>病理阅片与标注</h1>
          <p>
            当前患者：{patientDisplayName(currentPatient)}。公开示例切片的人工标注将保存在当前档案中。
          </p>
        </div>
        <span className="pt-tag">人工标注</span>
      </div>
      <Suspense fallback={<p role="status">正在加载切片工作台…</p>}>
        <WsiWorkspace onExit={() => navigate(patientBase + 'profile')} />
      </Suspense>
    </>
  )
}
