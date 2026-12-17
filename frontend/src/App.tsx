import { Route, Routes, Navigate } from 'react-router-dom'
import { SessionProvider } from './services/SessionContext'
import Layout from './components/Layout'
import DoctorLayout from './layouts/DoctorLayout'
import PatientPortalLayout from './layouts/PatientPortalLayout'
import ImagingLayout from './layouts/ImagingLayout'
import PatientLayout from './layouts/PatientLayout'
import Home from './pages/Home'
import { CareDetail, Credits, DetailPage, NotFound } from './pages/Details'
import BreastLogin from './pages/BreastLogin'
import DoctorHub from './pages/doctor/DoctorHub'
import Workspace from './pages/doctor/Workspace'
import PatientList from './pages/doctor/PatientList'
import Profile from './pages/doctor/Profile'
import Screening from './pages/doctor/Screening'
import Reports from './pages/doctor/Reports'
import Treatment from './pages/doctor/Treatment'
import Stage2 from './pages/doctor/Stage2'
import Stage3 from './pages/doctor/Stage3'
import Viewer from './pages/doctor/Viewer'
import Ocr from './pages/doctor/Ocr'
import FollowupCheckin from './pages/patient/FollowupCheckin'
import Followup from './pages/doctor/Followup'
import Timeline from './pages/doctor/Timeline'
import Appointments from './pages/doctor/Appointments'
import Messages from './pages/doctor/Messages'
import Education from './pages/doctor/Education'
import Notifications from './pages/doctor/Notifications'
import Account from './pages/doctor/Account'
import './styles/auth-round2.css'
import './styles/patient-portal.css'
import './styles/care-workspace.css'
import './styles/record-views.css'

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

function patientRoutes() {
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

export default function App() {
  return (
    <SessionProvider>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Home />} />
          <Route path="platform" element={<DetailPage kind="platform" />} />
          <Route path="technology" element={<DetailPage kind="technology" />} />
          <Route path="research" element={<DetailPage kind="research" />} />
          <Route path="about" element={<DetailPage kind="about" />} />
          <Route path="care/:slug" element={<CareDetail />} />
          <Route path="credits" element={<Credits />} />
          <Route path="*" element={<NotFound />} />
        </Route>
        <Route path="login" element={<BreastLogin />} />
        <Route path="staff/login" element={<BreastLogin />} />
        <Route path="patient/login" element={<BreastLogin />} />
        <Route path="patient/register" element={<BreastLogin />} />
        <Route path="doctor" element={<DoctorLayout />}>
          <Route index element={<DoctorHub mode="workspace" />} />
          {(['workspace', 'patients', 'screening', 'treatment', 'followup', 'appointments', 'messages', 'notifications', 'account'] as const).map(mode => (
            <Route key={mode} path={mode} element={<DoctorHub mode={mode} />} />
          ))}
          {patientRoutes()}
          <Route path="*" element={<Navigate to="/doctor/workspace" replace />} />
        </Route>
        <Route path="patient" element={<PatientPortalLayout />}>
          <Route index element={<Workspace />} />
          <Route path="patients" element={<PatientList />} />
          <Route path="followup" element={<FollowupCheckin />} />
          {patientRoutes()}
          <Route path="workspace" element={<Workspace />} />
          <Route path="*" element={<Navigate to="/patient/workspace" replace />} />
        </Route>
        <Route path="imaging" element={<ImagingLayout />}>
          <Route index element={<Workspace />} />
          <Route path="patients" element={<PatientList />} />
          {patientRoutes()}
          <Route path="workspace" element={<Workspace />} />
          <Route path="*" element={<Navigate to="/imaging/workspace" replace />} />
        </Route>
        <Route path="staff" element={<Navigate to="/staff/login" replace />} />
      </Routes>
    </SessionProvider>
  )
}
