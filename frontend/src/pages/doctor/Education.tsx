import { useRef, useState } from 'react'
import { BookOpen, BookmarkSimple, CalendarCheck, CaretRight, X, ClipboardText, FileText, Stethoscope, ChatsCircle } from '@phosphor-icons/react'
import { useWorkflow } from '../../layouts/PatientLayout'
import '../../styles/reading.css'

const followup = {
  label: '美国国家癌症研究所 · 治疗后随访',
  url: 'https://www.cancer.gov/about-cancer/coping/survivorship/follow-up-care'
}
const checklist = {
  title: '把问题带到诊室',
  intro: '先挑出最想问的两三个问题。就诊时，可以直接把这张清单给医生看。',
  points: [
    ['看懂结果', '这次检查回答了哪些问题？还有哪些地方需要进一步确认？'],
    ['确认下一步', '接下来需要做什么检查？在哪里做，什么时候看结果？'],
    ['回家后', '哪些身体变化需要尽快联系您？通过什么方式联系？'],
    ['离开前', '我想复述一遍刚才的安排，您能帮我确认有没有遗漏吗？']
  ],
  example: '我最担心的是＿＿。今天想先弄清楚＿＿，再确认下次复查时间。',
  source: followup
}

// Keep existing bookmark identifiers independent of the displayed titles.
const topics = [
  {
    key: '认识检查与医生诊断', title: '看诊前，先准备什么？', icon: Stethoscope,
    intro: '带上能说明变化的资料，让医生了解从第一次发现到今天的经过。',
    points: [
      ['记下变化', '在哪一侧、什么位置？什么时候发现的？是一直存在，还是时有时无？说不清具体日期时，可以用大概的时间。'],
      ['整理资料', '按时间排好以往的乳腺超声、钼靶或病理报告。有原始影像也可以带上，方便对照。'],
      ['列出用药', '写下正在使用的药物和补充剂，以及已知的过敏情况。记不清名称可以拍下包装。']
    ],
    example: '大约两周前，我在左侧乳房外侧摸到一个硬块。上次超声报告带来了，想请您帮我看看有没有变化。',
    source: { label: '梅奥诊所 · 乳腺囊肿就诊准备', url: 'https://www.mayoclinic.org/diseases-conditions/breast-cysts/diagnosis-treatment/drc-20370290' }
  },
  {
    key: '了解病理与 ER / PR / HER2 / Ki-67', title: '读懂病理报告里的缩写', icon: FileText,
    intro: '这四项描述的是送检组织中细胞的不同特征。医生会结合完整病理结果和其他检查解释它们。',
    points: [
      ['ER · 雌激素受体', '检测细胞中有没有能与雌激素结合的受体。ER 阳性表示检测到了这种受体。'],
      ['PR · 孕激素受体', '检测细胞中有没有孕激素受体。医生会结合 ER 和 PR 的结果，判断内分泌治疗是否可能有帮助。'],
      ['HER2 · 人表皮生长因子受体 2', '一种参与调节细胞生长的蛋白。检测结果能帮助医生评估针对 HER2 的药物是否适合。'],
      ['Ki-67 · 细胞增殖指标', '报告里的百分比表示受检肿瘤细胞中有多少显示这种增殖标志。这个数字不能直接当作个人复发概率。']
    ],
    example: '报告里哪些结果会影响我的治疗选择？哪些结果还需要进一步检查？',
    source: { label: '美国国家癌症研究所 · 乳腺癌生物标志物', url: 'https://www.cancer.gov/types/breast/diagnosis/breast-cancer-biomarker-tests' }
  },
  {
    key: '良性观察与复查沟通', title: '复查时，和医生聊什么？', icon: ChatsCircle,
    intro: '把上次的结论、这次的变化和接下来的安排连起来问。',
    points: [
      ['对照上一次', '请医生指出两份报告比较的是不是同一位置，以及哪些变化值得关注。'],
      ['说出新的感受', '描述新出现的不适、持续时间，以及对生活的影响。若有新发或加重的症状，请及时联系医疗团队。'],
      ['确认复查安排', '记下下次检查的项目、时间和地点。若要等结果，问清楚由谁告知、多久能收到。']
    ],
    example: '这次报告和上次的描述有些不同，您能帮我解释一下，复查安排需要调整吗？',
    source: followup
  },
  {
    key: '治疗期间的信息记录', title: '治疗期间，怎样记录身体变化？', icon: ClipboardText,
    intro: '每次记一条就好。用具体的时间和感受，帮助医生理解症状怎样影响了你。',
    points: [
      ['时间和位置', '记录开始时间、持续多久、身体哪个部位不舒服，当时正在做什么。'],
      ['感受和程度', '例如刺痛、胀痛或麻木。疼痛可以用 0 到 10 分表达，0 是不痛，10 是能想象的最剧烈疼痛。'],
      ['影响和缓解', '有没有影响睡眠或活动？做了什么之后好转或加重？如果用过药，记下药名、时间和效果。']
    ],
    example: '周一晚 8 点，右肩胀痛约 20 分钟，疼痛 4 分，抬手时更明显，休息后减轻。',
    source: { label: '美国国家癌症研究所 · 如何描述疼痛', url: 'https://www.cancer.gov/about-cancer/treatment/side-effects/pain' }
  },
  {
    key: '随访与康复的准备', title: '随访前，整理好这几件事', icon: CalendarCheck,
    intro: '随访也可以谈体力、睡眠、情绪和恢复日常生活时遇到的困难。',
    points: [
      ['核对计划', '确认随访日期、地点、要带的资料和需提前完成的检查，以医疗团队给你的安排为准。'],
      ['带上近况', '整理近期报告、用药清单、新出现或一直存在的不适。标出最影响日常生活的一项。'],
      ['带走下一步', '问清楚接下来由谁跟进、何时再联系，以及哪些变化需要提前就诊。']
    ],
    example: '最近走一小段路就比以前累，已经影响上班。我想了解接下来该怎样安排活动。',
    source: followup
  }
]

export default function Education() {
  const { favorite, setFavorite, clinician } = useWorkflow()
  const [read,setRead] = useState<string[]>([])
  const [savedOnly, setSavedOnly] = useState(false)
  const [error, setError] = useState('')
  const reader = useRef<HTMLDialogElement>(null)
  const [lesson, setLesson] = useState<typeof checklist | typeof topics[number]>(checklist)
  function openLesson(item: typeof lesson) {
    setLesson(item)
    reader.current?.showModal()
    reader.current?.scrollTo(0, 0)
  }
  const saved = topics.filter(topic => favorite.includes(topic.key))

  function toggle(key: string) {
    const next = favorite.includes(key) ? favorite.filter(item => item !== key) : [...favorite, key]
    try {
      localStorage.setItem('breastcare.article-favorites', JSON.stringify(next))
      setFavorite(next)
      setError('')
    } catch {
      setError('未能保存收藏，请检查浏览器的存储设置。')
    }
  }

  return (
    <section className="reading">
      <header>
        <h2>{clinician ? '患者宣教资料参考' : '就诊与随访指南'}</h2>
        <div className="reading-filter">
          <button aria-pressed={!savedOnly} onClick={() => setSavedOnly(false)}>全部 {topics.length}</button>
          <button aria-pressed={savedOnly} onClick={() => setSavedOnly(true)}>收藏 {saved.length}</button>
        </div>
      </header>
      {!clinician && <div className="rs-box"><div className="rs-keys">
        <span>本页已读 <b>{read.length}/{topics.length}</b></span>
        <button type="button" onClick={()=>setSavedOnly(!savedOnly)} aria-pressed={savedOnly}>已收藏 {saved.length}</button>
        <button type="button" onClick={()=>openLesson(checklist)}>就诊提问清单 {checklist.points.length} 项 ↗</button>
      </div></div>}
      {error && <p role="alert">{error}</p>}
      <div className="reading-grid">
        <button type="button" className="guide-cover" onClick={() => openLesson(checklist)}>
          <BookOpen size={84} weight="duotone" aria-hidden="true" />
          <strong>把问题带到诊室</strong>
          <span>打开就诊提问清单 →</span>
        </button>
        <div className="reading-list">
          {savedOnly && !saved.length && <p>还没有收藏。点击主题右侧的书签，方便下次查看。</p>}
          {(savedOnly ? saved : topics).map(topic => {
            const { key, title, icon: Icon } = topic
            const active = favorite.includes(key)
            return (
              <article key={key}>
                <button className="lesson-open" onClick={() => openLesson(topic)}>
                  <Icon size={42} weight="duotone" aria-hidden="true" />
                  {title}
                  <CaretRight size={18} aria-hidden="true" />
                </button>
                <button aria-pressed={active} aria-label={(active ? '取消收藏' : '收藏') + title}
                  onClick={() => toggle(key)}>
                  <BookmarkSimple size={23} weight={active ? 'fill' : 'regular'} />
                </button>
              </article>
            )
          })}
        </div>
      </div>
      <dialog ref={reader} aria-labelledby="lesson-title" className="lesson-reader">
        <header>
          <h2 id="lesson-title">{lesson.title}</h2>
          <button aria-label="关闭阅读" onClick={() => reader.current?.close()}><X size={22} /></button>
        </header>
        <div className="lesson-body">
          <p>{lesson.intro}</p>
          {lesson.points.map(([heading, body]) => (
            <section key={heading}><h3>{heading}</h3><p>{body}</p></section>
          ))}
          <div className="lesson-example"><strong>可以这样说 · 示例</strong><p>{lesson.example}</p></div>
          <a href={lesson.source.url} target="_blank" rel="noopener noreferrer">参考资料 · {lesson.source.label} ↗</a>
          {!clinician && 'key' in lesson && <button type="button" className="lesson-back"
            aria-pressed={read.includes(lesson.key)}
            onClick={()=>setRead(prev=>prev.includes(lesson.key)?prev.filter(k=>k!==lesson.key):[...prev,lesson.key])}>
            {read.includes(lesson.key)?'已读 · 取消标记':'标为已读'}
          </button>}
          <button className="lesson-back" onClick={() => reader.current?.close()}>返回指南</button>
        </div>
      </dialog>
      <small>仅供就诊沟通参考，个人诊疗安排请与主管医生确认。</small>
    </section>
  )
}
