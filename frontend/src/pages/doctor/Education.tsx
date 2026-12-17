import { useState } from 'react'
import { BookOpen, BookmarkSimple, CalendarCheck, CaretDown, ClipboardText, FileText, Stethoscope, ChatsCircle } from '@phosphor-icons/react'
import { useWorkflow } from '../../layouts/PatientLayout'
import '../../styles/reading.css'

// Keep the original title as the saved identifier for existing bookmarks.
const topics = [
  {
    key: '认识检查与医生诊断', title: '看诊前，先准备什么？', icon: Stethoscope,
    text: '检查资料、辅助提示与医生核实结论在档案中分别展示。请在复诊时向医生说明症状持续时间和变化。'
  },
  {
    key: '了解病理与 ER / PR / HER2 / Ki-67', title: '读懂病理报告里的缩写', icon: FileText,
    text: '本平台展示后端登记的受体、增殖指数和分子分型。字段的临床意义及治疗安排需由主管医生结合完整资料解读。'
  },
  {
    key: '良性观察与复查沟通', title: '复查时，和医生聊什么？', icon: ChatsCircle,
    text: '按已保存的医生计划准备资料，记录新的症状及上次检查信息。'
  },
  {
    key: '治疗期间的信息记录', title: '治疗期间，怎样记录身体变化？', icon: ClipboardText,
    text: '在诊疗记录中查看授权医生维护的计划。患者可记录自己的身体感受，向团队反馈问题。'
  },
  {
    key: '随访与康复的准备', title: '随访前，整理好这几件事', icon: CalendarCheck,
    text: '提前整理报告与问题，按随访计划记录症状、疼痛与活动变化。个人复查安排以主管团队为准。'
  },
]

export default function Education() {
  const { favorite, setFavorite } = useWorkflow()
  const [savedOnly, setSavedOnly] = useState(false)
  const [error, setError] = useState('')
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
        <h2>就诊与随访指南</h2>
        <div className="reading-filter">
          <button aria-pressed={!savedOnly} onClick={() => setSavedOnly(false)}>全部 {topics.length}</button>
          <button aria-pressed={savedOnly} onClick={() => setSavedOnly(true)}>收藏 {saved.length}</button>
        </div>
      </header>
      {error && <p role="alert">{error}</p>}
      <div className="reading-grid">
        <aside>
          <BookOpen size={84} weight="duotone" aria-hidden="true" />
          <h3>把问题带到诊室</h3>
          <p>从检查到随访，选一个你想了解的话题。</p>
        </aside>
        <div className="reading-list">
          {savedOnly && !saved.length && <p>还没有收藏。点击主题右侧的书签，方便下次查看。</p>}
          {(savedOnly ? saved : topics).map(({key, title, icon: Icon, text}) => {
            const active = favorite.includes(key)
            return (
              <article key={key}>
                <details>
                  <summary>
                    <Icon size={42} weight="duotone" aria-hidden="true" />
                    {title}
                    <CaretDown size={18} aria-hidden="true" />
                  </summary>
                  <div><strong>{key}</strong><p>{text}</p></div>
                </details>
                <button aria-pressed={active} aria-label={(active ? '取消收藏' : '收藏') + title}
                  onClick={() => toggle(key)}>
                  <BookmarkSimple size={23} weight={active ? 'fill' : 'regular'} />
                </button>
              </article>
            )
          })}
        </div>
      </div>
      <small>仅供就诊沟通参考，个人诊疗安排请与主管医生确认。</small>
    </section>
  )
}
