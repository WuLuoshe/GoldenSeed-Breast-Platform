import { useState, useRef, useEffect } from 'react'
import RolePreview from '../components/home/RolePreview'
import HomeBackdrop from '../components/home/HomeBackdrop'
import GreetingEffect from '../components/home/GreetingEffect'
import { Link } from 'react-router-dom'
import {
  ArrowDown,
  ArrowRight,
  CheckCircle,
  Database,
  Heartbeat,
  ShieldCheck,
  UsersThree
} from '@phosphor-icons/react'
import AnatomyHotspot, {
  anatomyHotspots
} from '../components/home/AnatomyHotspot'
import CareArt from '../components/CareArt'
import { careModules } from '../data/content'
import useScrollReveal from '../hooks/useScrollReveal'
import '../styles/home-longform.css'

const welcomeLines = [
  '你好呀，我是乳衡智枢小伙伴。在这里，我负责欢迎你，也陪你轻松逛逛。',
  '收到你的招呼啦，回你一个闪亮亮的回应！',
  '送你一份小小的关怀，记得接住哦。',
  '不着急，按自己的节奏慢慢逛。',
  '你一来，这里就多了一点好心情。',
  '从初次关注到持续关怀，每一步都值得被认真对待。',
  '又见面啦，我还在这个熟悉的位置。',
  '这次送你一朵小花，愿今天有件让你开心的小事。'
]
const journeyMeta = [
  {
    index: '01',
    eyebrow: 'SCREENING',
    title: '筛查与诊断',
    summary:
      '从乳腺影像与风险信号开始，建立可追溯的检查记录，让早期关注有迹可循。'
  },
  {
    index: '02',
    eyebrow: 'DIAGNOSIS',
    title: '良恶性分流',
    summary:
      '关联影像、病理报告与分子字段，在医生复核下进入不同的诊疗管理路径。'
  },
  {
    index: '03',
    eyebrow: 'FOLLOW-UP',
    title: '随访与康复',
    summary:
      '把随访计划、患者打卡与医生复评连成一条连续照护时间线，让关怀延伸至院外。'
  }
]

function JourneyRow({
  index,
  module
}: {
  index: number
  module: (typeof careModules)[number]
}) {
  const meta = journeyMeta[index]
  const illustration = module.slug === 'diagnosis'
    ? '光束穿过棱镜，分为两条路径'
    : module.slug === 'rehabilitation' ? '连续随访路径示意' : null
  const { ref, isVisible } = useScrollReveal<HTMLElement>()

  return (
    <article
      ref={ref}
      className={
        'journey-row' +
        (index % 2 === 1 ? ' is-reverse' : '') +
        (isVisible ? ' is-visible' : '')
      }
    >
      <div className="journey-media">
        {module.slug === 'screening' ? (
          <img className="journey-screening-image" src="/assets/screening-consultation-approved.png" alt="患者填写面向自己的筛查问卷，医生在旁协助核对健康信息" />
        ) : illustration ? (
          <div className={`journey-art journey-art--${module.slug}`}>
            <div className={"journey-approved-art " + (module.slug === "rehabilitation" ? "is-followup" : "is-diagnosis")} role="img" aria-label={module.slug === "rehabilitation" ? "随访日历、健康记录与康复护理" : "医生复核报告后安排观察随访或诊疗方案"} />
          </div>
        ) : (
          <CareArt slug={module.slug} caption={module.imageLabel} />
        )}
      </div>
      <div className="journey-copy">
        <span className="journey-index">
          {meta.index} · {meta.eyebrow}
        </span>
        <h3>{meta.title}</h3>
        <p>{meta.summary}</p>
        <ul className="journey-tags">
          {module.tags.map((tag) => (
            <li key={tag}>{tag}</li>
          ))}
        </ul>
        <Link className="text-link" to={'/care/' + module.slug}>
          了解这一阶段 <ArrowRight size={17} />
        </Link>
      </div>
    </article>
  )
}

export default function Home() {
  const [ipOpen, setIpOpen] = useState(false)
  const [welcomeIndex, setWelcomeIndex] = useState(0)
  const [greetingSequence, setGreetingSequence] = useState(0)
  const welcomeQueue = useRef<number[]>([])
  const lastWelcome = useRef(-1)
  const welcomeTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  useEffect(() => () => { if (welcomeTimer.current) clearTimeout(welcomeTimer.current) }, [])
  const journeyHead = useScrollReveal<HTMLDivElement>()
  const anatomyReveal = useScrollReveal<HTMLDivElement>()
  const rolesReveal = useScrollReveal<HTMLDivElement>()
  const aboutReveal = useScrollReveal<HTMLDivElement>()
  return (
    <main id="main-content" className="home-longform" tabIndex={-1}>
      <HomeBackdrop/>
      <section id="section-overview" className="home-act home-act-hero">
        <div className="home-hero-backdrop" aria-hidden="true" />
        <div className="home-hero-grid" aria-hidden="true" />
        <div className="home-hero-veil" aria-hidden="true" />
        <button
          type="button"
          className={
            'home-hero-ip' +
            (ipOpen ? ' is-open' : '')
          }
          aria-label="和乳衡智枢小伙伴打招呼"
          aria-expanded={ipOpen}
          onClick={() => {
            if (!welcomeQueue.current.length) {
              const next = Array.from({ length: welcomeLines.length }, (_, i) => i)
              // 首轮先介绍自己；每轮不重复，之后仍会再次自我介绍。
              if (lastWelcome.current === -1) next.shift()
              for (let i = next.length - 1; i > 0; i -= 1) {
                const j = Math.floor(Math.random() * (i + 1))
                ;[next[i], next[j]] = [next[j], next[i]]
              }
              if (lastWelcome.current === -1) next.unshift(0)
              else if (next[0] === lastWelcome.current) [next[0], next[1]] = [next[1], next[0]]
              welcomeQueue.current = next
            }
            const next = welcomeQueue.current.shift()!
            lastWelcome.current = next
            setWelcomeIndex(next)
            setGreetingSequence(value => value + 1)
            setIpOpen(true)
            if (welcomeTimer.current) clearTimeout(welcomeTimer.current)
            welcomeTimer.current = setTimeout(() => setIpOpen(false), 5000)
          }}
        >
          {greetingSequence > 0 && <GreetingEffect key={greetingSequence} variant={welcomeIndex} />}
          <span className="home-hero-ip-bubble" aria-live="polite">
            {welcomeLines[welcomeIndex]}
          </span>
          <img
            className="home-hero-ip-img"
            src="/first-screen-ip.png"
            alt=""
            aria-hidden="true"
            decoding="async"
          />
        </button>
        <div className="home-hero-content">
          <p className="home-hero-eyebrow">
            AI-POWERED BREAST ONCOLOGY CARE PLATFORM
          </p>
          <h1>
            乳腺肿瘤<span>全程管理</span>平台
          </h1>
          <p className="home-hero-lead">
            连接乳腺癌筛查、辅助诊疗与随访康复，以同一份可追溯的档案，
            探索医学专业知识与人工智能技术的深度融合。
          </p>
          <div className="home-hero-actions">
            <Link className="button home-hero-cta" to="/login">
              进入演示体验 <ArrowRight size={19} />
            </Link>
          </div>
          <ul className="home-hero-points">
            <li>公开数据集 Mock</li>
            <li>医生复核机制</li>
            <li>全周期连续档案</li>
          </ul>
        </div>
        <a
          className="home-scroll-cue"
          href="#section-journey"
          aria-label="向下查看核心流程"
        >
          <span>向下浏览</span>
          <ArrowDown size={19} />
        </a>
      </section>

      <div className="home-below">

      <section id="section-journey" className="home-act home-journey">
        <div className="home-shell">
          <header
            ref={journeyHead.ref}
            className={
              'home-act-head reveal' +
              (journeyHead.isVisible ? ' is-visible' : '')
            }
          >
            <span className="home-act-eyebrow">CARE JOURNEY · 全周期画卷</span>
            <h2>一条连续路径，连接每一次判断</h2>
            <p>
              三个方向并非固定流程，而是围绕真实事件组织的连续照护视角。
            </p>
          </header>

          <div className="journey-list">
            {careModules.map((module, index) => (
              <JourneyRow
                key={module.slug}
                index={index}
                module={module}
              />
            ))}
          </div>

          <div
            ref={anatomyReveal.ref}
            className={
              'anatomy-block reveal' +
              (anatomyReveal.isVisible ? ' is-visible' : '')
            }
          >
            <div className="anatomy-copy">
              <span className="home-act-eyebrow">ANATOMY · 结构可视化</span>
              <h3>从解剖结构，理解每一次判断</h3>
              <p>
                筛查、病理与随访都建立在清晰的解剖认知之上。悬浮或点击图中的 7
                个标记，查看乳腺组织结构与常见病变区域的说明。
              </p>
              <ul className="anatomy-legend" aria-label="可查看的解剖结构">
                {anatomyHotspots.map((item) => (
                  <li key={item.id}>
                    <span aria-hidden="true" /> {item.label}
                  </li>
                ))}
              </ul>
            </div>
            <AnatomyHotspot />
          </div>
        </div>
      </section>

      <section id="section-roles" className="home-act home-roles">
        <div className="home-shell">
          <header
            ref={rolesReveal.ref}
            className={
              'home-act-head reveal' +
              (rolesReveal.isVisible ? ' is-visible' : '')
            }
          >
            <span className="home-act-eyebrow">ONE RECORD · TWO PERSPECTIVES</span>
            <h2>同一份档案，两种工作视角</h2>
            <p>
              医生关注诊疗决策与随访风险，患者关注清晰的任务与反馈。两个入口共享统一数据，但呈现方式不同。
            </p>
          </header>

          <div className="role-grid">
            <article className="role-card">
              <div className="role-preview">
                <RolePreview />
              </div>
              <div className="role-card-body">
                <span className="role-eyebrow">CLINICIAN WORKSPACE</span>
                <h3>医生端 · 诊疗工作台</h3>
                <p>
                  待诊患者、随访预警、AI 阅片与病理 OCR
                  集中在同一工作区，保留医生复核与判断位置。
                </p>
                <ul className="role-points">
                  <li>
                    <CheckCircle size={17} weight="fill" /> 今日待诊与随访超时预警
                  </li>
                  <li>
                    <CheckCircle size={17} weight="fill" /> CAMELYON / BCNB 病理阅片与 AI 辅助
                  </li>
                  <li>
                    <CheckCircle size={17} weight="fill" /> 良恶性分流与随访计划
                  </li>
                </ul>
                <Link className="button button-secondary" to="/doctor/workspace">
                  进入医生工作台 <ArrowRight size={17} />
                </Link>
              </div>
            </article>

            <article className="role-card">
              <div className="role-preview">
                <RolePreview patient />
              </div>
              <div className="role-card-body">
                <span className="role-eyebrow">PATIENT PORTAL</span>
                <h3>患者端 · 随访空间</h3>
                <p>
                  用更清晰的任务卡呈现随访安排与打卡状态，反馈直接同步给主治医生。
                </p>
                <ul className="role-points">
                  <li>
                    <CheckCircle size={17} weight="fill" /> 大号待办式随访打卡
                  </li>
                  <li>
                    <CheckCircle size={17} weight="fill" /> 症状反馈直接发送主治医生
                  </li>
                  <li>
                    <CheckCircle size={17} weight="fill" /> 档案、科普与复评统一查看
                  </li>
                </ul>
                <Link className="button button-secondary" to="/patient/workspace">
                  进入患者端 <ArrowRight size={17} />
                </Link>
              </div>
            </article>
          </div>
        </div>
      </section>

      <section id="section-statement" className="home-act home-about home-about--editorial">
        <div className="home-shell about-grid">
          <header
            ref={aboutReveal.ref}
            className={
              'about-copy reveal' +
              (aboutReveal.isVisible ? ' is-visible' : '')
            }
          >
            <span className="home-act-eyebrow">ABOUT MAMMOAXIS</span>
            <h2>关于乳衡智枢平台</h2>
            <p>
              由医学、影像与人工智能工程背景的专业团队研发的全周期智能辅助系统，围绕筛查、诊断、治疗与随访构建连续、可追溯的管理路径。
            </p>
          </header>
          <div className="about-surface">
            <div className="about-pillars">
              <article className="about-pillar">
                <span className="about-pillar-icon"><Heartbeat size={26} weight="duotone" /></span>
                <div><h3>科研与临床背景</h3><p>以乳腺癌临床路径为设计依据，覆盖影像筛查、病理评估、多学科协作与术后随访等关键环节。</p></div>
              </article>
              <article className="about-pillar">
                <span className="about-pillar-icon"><ShieldCheck size={26} weight="duotone" /></span>
                <div><h3>数据隐私与合规声明</h3><p>演示环境仅使用公开数据集与虚构病例，不采集真实患者信息；AI 输出均需医生复核，不构成临床诊断或治疗建议。</p></div>
              </article>
              <article className="about-pillar">
                <span className="about-pillar-icon"><UsersThree size={26} weight="duotone" /></span>
                <div><h3>专业团队研发</h3><p>由医学、影像、产品与工程人员协作研发，前后端、AI 交互与患者体验采用统一的设计与质量标准。</p></div>
              </article>
            </div>
            <aside className="about-profile">
              <h3>全周期智能辅助系统</h3>
              <p>以统一患者档案连接筛查、诊疗与康复，让医生、影像人员与患者在同一套可信信息上协作。</p>
              <dl className="about-facts">
                <div><dt>覆盖范围</dt><dd>筛查 · 诊断 · 治疗 · 随访</dd></div>
                <div><dt>AI 使用原则</dt><dd>辅助提示 · 医生复核</dd></div>
                <div><dt>数据范围</dt><dd>公开数据集与虚构病例</dd></div>
              </dl>
              <Link className="text-link" to="/platform">了解平台能力 <ArrowRight size={19} /></Link>
            </aside>
            <section className="about-support" aria-labelledby="dataset-support-title">
              <span className="about-support-symbol" aria-hidden="true"><Database size={30} weight="duotone" /></span>
              <div className="about-support-copy">
                <h3 id="dataset-support-title">数据集支持与致谢</h3>
                <p className="about-support-company">元码基因科技（北京）股份有限公司</p>
                <p className="about-support-thanks">感谢贵公司为本项目提供数据集支持。</p>
              </div>
            </section>
          </div>
        </div>
      </section>
      </div>
    </main>
  )
}
