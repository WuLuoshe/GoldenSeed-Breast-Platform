import { patientRoutes } from './layouts/workspaceRoutes'
import { Route, Routes, Navigate } from 'react-router-dom'
import { SessionProvider } from './services/SessionContext'
import Layout from './components/Layout'
import DoctorLayout from './layouts/DoctorLayout'
import PatientPortalLayout from './layouts/PatientPortalLayout'
import ImagingLayout from './layouts/ImagingLayout'
import { lazy, Suspense } from 'react'
import { CareDetail, Credits, DetailPage, NotFound } from './pages/Details'
import BreastLogin from './pages/BreastLogin'
import DoctorHub from './pages/doctor/DoctorHub'
import Workspace from './pages/doctor/Workspace'
import PatientList from './pages/doctor/PatientList'
import FollowupCheckin from './pages/patient/FollowupCheckin'
import './styles/auth-round2.css'
import './styles/patient-portal.css'
import './styles/care-workspace.css'
import './styles/record-views.css'
import './styles/kpi-cards.css'

const Home = lazy(() => import('./pages/Home'))

export default function App() {
  return (
    <SessionProvider>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Suspense fallback={<p role="status">正在加载首页…</p>}><Home /></Suspense>} />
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