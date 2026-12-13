import { DoctorPatientsFrame } from './DoctorPatientRoutes'
import ScreeningCenterPage from './ScreeningCenterPage'
import ScreeningNewPage from './ScreeningNewPage'
import ScreeningRecordPage from './ScreeningRecordPage'

// 检查与诊断评估三条路由的保护层：与患者中心共用 DoctorPatientsFrame，
// 仅把侧栏高亮切到 screening，不新建第二套外壳（任务书 P7）。
export function ScreeningCenterRoute() {
  return (
    <DoctorPatientsFrame activeKey="screening">
      <ScreeningCenterPage />
    </DoctorPatientsFrame>
  )
}

export function ScreeningNewRoute() {
  return (
    <DoctorPatientsFrame activeKey="screening">
      <ScreeningNewPage />
    </DoctorPatientsFrame>
  )
}

export function ScreeningRecordRoute() {
  return (
    <DoctorPatientsFrame activeKey="screening">
      <ScreeningRecordPage />
    </DoctorPatientsFrame>
  )
}
