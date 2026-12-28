import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, ArrowRight, Info, ArrowUpRight } from '@phosphor-icons/react'
import { careModules, detailContent, statusLegend, capabilityStatus } from '../data/content'
import CareArt from '../components/CareArt'
export function DetailPage({ kind }: { kind: string }) {
  const content = detailContent[kind]
  return <main className="detail-page container" id="main-content" tabIndex={-1}><Link className="text-link back-link" to="/"><ArrowLeft size={17}/>返回平台首页</Link><div className="detail-heading"><span className="status-badge">乳腺智护 · 科研原型</span><h1>{content.title}</h1><p>{content.intro}</p></div><div className="detail-sections">{content.sections.map((item, index) => <section key={item.title}><span className="detail-index">{String(index + 1).padStart(2, '0')}</span><div><h2>{item.title}</h2><p>{item.text}</p></div></section>)}</div>{kind === 'technology' && <section className="status-board" aria-labelledby="status-title"><h2 id="status-title">研发状态一览</h2><dl className="status-legend">{statusLegend.map(s => <div key={s.status}><dt><span className={'status-badge status-' + s.status}>{s.status}</span></dt><dd>{s.meaning}</dd></div>)}</dl><ul className="status-list">{capabilityStatus.map(c => <li key={c.title}><span className={'status-badge status-' + c.status}>{c.status}</span><div><strong>{c.title}</strong><p>{c.note}</p></div></li>)}</ul></section>}{kind === 'platform' && <div className="detail-module-links">{careModules.map(item => <Link to={'/care/' + item.slug} key={item.slug}><item.icon size={25}/><span>{item.title}</span><ArrowUpRight size={19}/></Link>)}</div>}<div className="detail-bottom"><p>了解产品之后，体验三个角色的演示入口。</p><Link className="button" to="/login">进入系统 <ArrowRight size={17}/></Link></div></main>
}
export function CareDetail() {
  const { slug } = useParams()
  const item = careModules.find(module => module.slug === slug)
  if (!item) return <NotFound/>
  return <main className="detail-page container" id="main-content" tabIndex={-1}><Link className="text-link back-link" to="/#care"><ArrowLeft size={17}/>返回核心业务</Link><div className="care-detail-hero"><div><span className="english-label">{item.english}</span><h1>{item.title}</h1><p className="detail-lead">{item.summary}</p><p>{item.description}</p><div className="tags">{item.tags.map(tag => <span key={tag}>{tag}</span>)}</div></div><figure><CareArt slug={item.slug} caption={item.imageLabel}/><figcaption>教育与示意素材，非真实病例、非 AI 结果。来源见“素材来源与授权”。</figcaption></figure></div><section className="detail-copy"><h2>围绕真实场景，保留专业判断</h2><p>{item.detail}</p></section><div className="notice"><Info size={21}/><div><strong>当前体验边界</strong><p>本阶段仅提供模块介绍与角色演示入口，完整业务工作台、医学模型与真实接口尚未接入。</p></div></div><div className="detail-bottom"><p>从对应角色入口，了解后续工作区的位置。</p><Link className="button" to={item.entry === 'patient' ? '/patient/login' : '/staff/login'}>前往演示入口 <ArrowRight size={17}/></Link></div></main>
}
export function Credits() {
 return <main className="detail-page container" id="main-content"><h1>素材与数据来源</h1><p>乳腺结构与流程图由项目原生绘制，用于教育示意。角色插画为虚构人物。</p><h2>数据与模型接入方向</h2><p>Camelyon16 / 17、BCNB、CBIS-DDSM、CMMD、REG2025、ACROBAT / IHC4BC 由各模块负责独立验证。当前公共页面不展示未经核实的模型准确率。</p><h2>字体与图标</h2><p>Noto Sans SC 使用 SIL OFL 1.1 许可，Phosphor Icons 使用 MIT 许可。</p><Link className="button" to="/">返回首页</Link></main>
}
export function NotFound() {
  return <main className="state-page container" id="main-content" tabIndex={-1}><span className="state-code">404</span><h1>这个页面还没有连接</h1><p>页面地址可能有误，返回首页继续了解乳腺智护。</p><Link to="/" className="button">返回首页 <ArrowRight size={17}/></Link></main>
}

