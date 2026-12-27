import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import '@fontsource-variable/noto-sans-sc'
import './styles/tokens.css'
import './styles/global.css'
import './styles/pages.css'
import './styles/button-motion.css'
import App from './App'
import './styles/workspace-typography.css'
import './styles/doctor-panel-art.css'
import './styles/pain-picker.css'
import './styles/imaging-palette.css'
import './styles/report-editor.css'
import './styles/home-updates.css'
import './styles/home-about.css'
import './styles/heading-refresh.css'
import './styles/workspace-readable.css'
import './styles/calendar-glass.css'
import './styles/workspace-font-step.css'
import AppErrorBoundary from './components/AppErrorBoundary'
ReactDOM.createRoot(document.getElementById('root')!).render(<React.StrictMode><BrowserRouter><AppErrorBoundary><App /></AppErrorBoundary></BrowserRouter></React.StrictMode>)

if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {
      /* Service worker registration is optional */
    })
  })
}
