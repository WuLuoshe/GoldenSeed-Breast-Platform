import { useEffect, useState } from 'react'
import { Link, Outlet, useLocation } from 'react-router-dom'
import { ArrowRight, ArrowUp, List, X } from '@phosphor-icons/react'
import Brand from './Brand'
import { primaryNavigation } from '../data/content'
import { pickCurrentSectionId, sectionIds } from '../services/portalNavModel'
import type { SectionBox } from '../services/portalNavModel'
import '../styles/portal-round2.css'

const homeSectionIds = primaryNavigation.map((item) => item.id)

export function Header() {
  const { pathname, hash, key } = useLocation()
  const [open, setOpen] = useState(false)
  const [scrolled, setScrolled] = useState(false)
  const [active, setActive] = useState(homeSectionIds[0] ?? sectionIds[0] ?? '')
  useEffect(() => {
    const updateScrolled = () => setScrolled(window.scrollY > 12)
    updateScrolled()
    window.addEventListener('scroll', updateScrolled, { passive: true })
    return () => window.removeEventListener('scroll', updateScrolled)
  }, [])
  // key 一并作为依赖：再次点击当前所在的导航项时 URL 没变，但用户期待重新定位。
  useEffect(() => { setOpen(false) }, [pathname, hash, key])
  useEffect(() => {
    if (pathname !== '/') return
    // 高亮改为按滚动位置直接判定：IntersectionObserver 的阈值批次只在跨越阈值时回调，
    // 平滑滚动停稳后往往不再触发，导致高亮停在上一栏目（FE-01 实测缺陷）。
    // 几何信息只在挂载、窗口尺寸变化与内容高度变化时测量。滚动回调只读 scrollY，
    // 不在每一帧强制同步布局，否则平滑滚动会被拖慢甚至中途停顿（实测 1900px 走了 1.3 秒）。
    let geometry = { sections: [] as SectionBox[], documentHeight: 0, headerHeight: 0 }
    const measure = () => {
      const sections: SectionBox[] = []
      for (const id of homeSectionIds) {
        const el = document.getElementById(id)
        if (el) sections.push({ id, top: el.getBoundingClientRect().top + window.scrollY })
      }
      geometry = {
        sections,
        documentHeight: document.documentElement.scrollHeight,
        headerHeight: document.querySelector('.site-header')?.getBoundingClientRect().height ?? 0
      }
    }
    const update = () => {
      const next = pickCurrentSectionId(
        geometry.sections,
        {
          scrollY: window.scrollY,
          viewportHeight: window.innerHeight,
          documentHeight: geometry.documentHeight,
          headerHeight: geometry.headerHeight
        },
        homeSectionIds
      )
      if (next) setActive(previous => (previous === next ? previous : next))
    }
    // 几何已缓存，update 不读布局；浏览器本身就把 scroll 事件对齐到帧，
    // 因此不再自己排队 rAF——排队标志位一旦有一帧没被执行就会永久卡住高亮。
    const remeasure = () => { measure(); update() }
    measure()
    update()
    window.addEventListener('scroll', update, { passive: true })
    window.addEventListener('resize', remeasure)
    // 中文字体与三维模型都在挂载之后才就绪，会整体挪动区块位置；
    // 资源加载完成时重测一次，内容高度再变化则由 ResizeObserver 兜住。
    window.addEventListener('load', remeasure)
    const observer = new ResizeObserver(remeasure)
    observer.observe(document.body)
    return () => {
      window.removeEventListener('scroll', update)
      window.removeEventListener('resize', remeasure)
      window.removeEventListener('load', remeasure)
      observer.disconnect()
    }
  }, [pathname])
  return <header className={scrolled ? 'site-header is-scrolled' : 'site-header'}><div className="container header-inner"><Brand />
    <button className="icon-button menu-toggle" aria-label={open ? '关闭导航' : '打开导航'} aria-expanded={open} aria-controls="main-navigation" onClick={() => setOpen(!open)}>{open ? <X /> : <List />}</button>
    <nav id="main-navigation" className={open ? 'main-navigation is-open' : 'main-navigation'} aria-label="主导航">
      {primaryNavigation.map(item => {
        const sectionMatch = pathname === '/' && active === item.id
        return <Link key={item.id} className={sectionMatch ? 'nav-link active' : 'nav-link'}
          aria-current={sectionMatch ? 'location' : undefined}
          to={'/#' + item.id}>{item.label}</Link>
      })}
      <Link className="button button-small header-cta" to="/login">登录入口 <ArrowRight size={16} /></Link>
    </nav>
  </div></header>
}
export function Footer() {
  return <footer className="site-footer"><div className="container"><div className="footer-main"><div className="footer-brand"><Brand /><p><span className="footer-slogan">智护全程，关怀始终。</span><br />连接乳腺癌全周期健康管理。</p><span className="caption">专业团队研发 · 全周期智能辅助</span></div><div><h2>探索平台</h2><Link to="/platform">平台概览</Link><Link to="/technology">AI 技术</Link><Link to="/research">科研创新</Link></div><div><h2>与我们连接</h2><Link to="/about">团队与项目</Link><p>联系方式 · 待补充</p><Link to="/credits">素材来源与授权</Link></div><div className="footer-action"><h2>开启演示体验</h2><Link to="/login" className="button button-secondary">进入系统 <ArrowRight size={17}/></Link><button className="text-button" onClick={() => window.scrollTo({ top: 0, behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' })}>返回顶部 <ArrowUp size={16}/></button></div></div><div className="footer-bottom"><span>© {new Date().getFullYear()} MammoAxis · 乳衡智枢</span><span>仅供演示 · 不用于临床决策</span></div></div></footer>
}
export function PageEffects() {
  const { pathname, hash, key } = useLocation()
  useEffect(() => {
    const title: Record<string, string> = {
      '/': '平台首页', '/platform': '平台概览', '/technology': 'AI 技术', '/research': '科研创新', '/about': '关于我们', '/credits': '素材来源与授权',
      '/care/screening': '检查与诊断评估', '/care/diagnosis': '按病变性质管理', '/care/rehabilitation': '随访与康复'
    }
    document.title = (title[pathname.replace(/\/+$/, '') || '/'] || '页面未找到') + ' · MammoAxis · 乳衡智枢'
    if (hash) {
      let targetId = hash.slice(1)
      try {
        targetId = decodeURIComponent(targetId)
      } catch {
        // Keep raw fragment if percent-encoding is malformed.
      }
      const scrollToTarget = () => {
        const el = document.getElementById(targetId)
        if (!el) return false
        el.scrollIntoView()
        return true
      }
      if (!scrollToTarget()) {
        // Lazy routes (e.g. Home) may mount after PageEffects runs.
        const observer = new MutationObserver(() => {
          if (scrollToTarget()) observer.disconnect()
        })
        observer.observe(document.body, { childList: true, subtree: true })
        const timer = window.setTimeout(() => observer.disconnect(), 4000)
        return () => {
          observer.disconnect()
          window.clearTimeout(timer)
        }
      }
    } else {
      window.scrollTo(0, 0)
      requestAnimationFrame(() => document.querySelector<HTMLElement>('main')?.focus({ preventScroll: true }))
    }
    // key 让「重复点击同一导航项」也能重新定位：pathname 与 hash 都没变时，
    // 只有 history key 会变，少了它就点第二次没有任何反应。
  }, [pathname, hash, key])
  return null
}
export default function Layout() {
  return <div className="public-site"><a className="skip-link" href="#main-content">跳到主要内容</a><PageEffects/><Header/><Outlet/><Footer/></div>
}

