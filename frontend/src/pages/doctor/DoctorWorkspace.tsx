import { Navigate, useLocation } from 'react-router-dom'
import DoctorHome from '../../components/doctor/DoctorHome'
import ModulePlaceholder from '../../components/doctor/ModulePlaceholder'
import WorkspaceShell from '../../components/doctor/WorkspaceShell'
import { DOCTOR_PATIENTS_PATH, DOCTOR_SCREENING_PATH, doctorModuleFromSearch } from '../../data/doctorNavMeta'
import { roleNames } from '../../services/demoAdapter'
import '../../styles/doctor-workspace.css'

// 仅在 DemoPages.tsx 的 Workspace 通过全部校验（角色合法、已登录、角色匹配）后渲染。
// 本组件不做任何认证或权限判断，也不读写演示会话。
export default function DoctorWorkspace({ onExit }: { onExit: () => void }) {
  const { search } = useLocation()
  // 未知或缺失的 ?module= 值回退到工作台首页。
  const moduleId = doctorModuleFromSearch(search)

  // 患者中心在第三批已是真实路由：旧的 ?module=patients 链接（含首页入口）重定向过去。
  if (moduleId === 'patients') return <Navigate to={DOCTOR_PATIENTS_PATH} replace />
  // 检查与诊断评估在第四批开放为真实路由：旧的 ?module=screening 链接同样重定向。
  if (moduleId === 'screening') return <Navigate to={DOCTOR_SCREENING_PATH} replace />

  return (
    <WorkspaceShell activeKey={moduleId ?? 'home'} roleLabel={roleNames.doctor} onExit={onExit}>
      {moduleId ? <ModulePlaceholder moduleId={moduleId} /> : <DoctorHome />}
    </WorkspaceShell>
  )
}
