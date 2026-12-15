import { Outlet } from 'react-router-dom'
import { Header, Footer } from './Layout'
export default function AuthSiteLayout() {
  return <><a className="skip-link" href="#main-content">跳到主要内容</a><Header/><Outlet/><Footer/></>
}

