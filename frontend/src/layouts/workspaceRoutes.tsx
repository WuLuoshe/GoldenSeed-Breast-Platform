import { Route, Routes, Navigate, Outlet } from 'react-router-dom'
import type { ComponentProps } from 'react'
import type { RoleOutletContext } from './WorkflowLayout'
import { doctorTabs } from './workflowConfig'
import DoctorHub from '../pages/doctor/DoctorHub'
import Workspace from '../pages/doctor/Workspace'
import FollowupCheckin from '../pages/patient/FollowupCheckin'
import PatientLayout from './PatientLayout'
import Profile from '../pages/doctor/Profile'
import Screening from '../pages/doctor/Screening'
import Reports from '../pages/doctor/Reports'
import Treatment from '../pages/doctor/Treatment'
import Stage2 from '../pages/doctor/Stage2'
import Stage3 from '../pages/doctor/Stage3'
import Viewer from '../pages/doctor/Viewer'
import Ocr from '../pages/doctor/Ocr'
import Followup from '../pages/doctor/Followup'
import Timeline from '../pages/doctor/Timeline'
import Appointments from '../pages/doctor/Appointments'
import Messages from '../pages/doctor/Messages'
import Education from '../pages/doctor/Education'
import Notifications from '../pages/doctor/Notifications'
import Account from '../pages/doctor/Account'
const patientPages = [
  { path: 'profile', Component: Profile },
  { path: 'screening', Component: Screening },
  { path: 'reports', Component: Reports },
  { path: 'treatment', Component: Treatment },
  { path: 'stage2', Component: Stage2 },
  { path: 'stage3', Component: Stage3 },
  { path: 'viewer', Component: Viewer },
  { path: 'ocr', Component: Ocr },
  { path: 'followup', Component: Followup },
  { path: 'timeline', Component: Timeline },
  { path: 'appointments', Component: Appointments },
  { path: 'messages', Component: Messages },
  { path: 'education', Component: Education },
  { path: 'notifications', Component: Notifications },
  { path: 'account', Component: Account }
]

export function patientRoutes() {
  return (
    <Route path="patient/:patientId" element={<PatientLayout />}>
      <Route index element={<Navigate to="profile" replace />} />
      {patientPages.map(({ path, Component }) => (
        <Route key={path} path={path} element={<Component />} />
      ))}
      <Route path="*" element={<Navigate to="profile" replace />} />
    </Route>
  )
}


export function WorkspaceFrame({ href, context, state }: { href:string; context:RoleOutletContext; state:unknown }) {
  return <Routes location={{ pathname:href, state }}>
    <Route element={<Outlet context={context} />}>
      {context.clinician ? doctorTabs.map(tab =>
        <Route key={tab.path} path={tab.path} element={<DoctorHub mode={tab.path as ComponentProps<typeof DoctorHub>['mode']} />} />
      ) : <>
        <Route path="workspace" element={<Workspace />} />
        <Route path="followup" element={<FollowupCheckin />} />
        {patientRoutes()}
      </>}
    </Route>
  </Routes>
}
