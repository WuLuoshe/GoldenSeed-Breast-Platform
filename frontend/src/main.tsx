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
import AppErrorBoundary from './components/AppErrorBoundary'
ReactDOM.createRoot(document.getElementById('root')!).render(<React.StrictMode><BrowserRouter><AppErrorBoundary><App /></AppErrorBoundary></BrowserRouter></React.StrictMode>)

