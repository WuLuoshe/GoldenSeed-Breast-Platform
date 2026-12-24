import { useEffect, useState } from 'react'
import { Fingerprint, Heart, Sparkle } from '@phosphor-icons/react'
import { fetchPreferences, savePreferences, type Preferences, type MemoryStatus } from '../../services/memoryApi'
import { MemoryPanel } from './MemoryPanel'
import './preferences.css'

const tones = { default: '自然平和', warm: '温柔陪伴', direct: '简洁干练', teacher: '耐心讲解' }
const lengths = { short: '精简', normal: '适中', full: '详细' }
const habits = { plain: '用日常语言解释术语', steps: '不同事项分行说', evidence: '先说依据，再做概括', polite: '用「您」称呼我' }
const samples = {
  default: '我整理了记录中的随访安排。',
  warm: '别急，我们一起看看记录里的随访安排。',
  direct: '先看重点：随访安排。',
  teacher: '我们分两部分看随访安排，先看时间，再看事项。'
}
const defaults: Preferences = { tone: 'default', length: 'normal', habits: [] }

export function SpecialtyPanel({ role, status }: { role: string; status: MemoryStatus }) {
  const specialty = status.specialty
  if (!status.enabled || !specialty || specialty.role !== role) return null
  return <section className="bc-specialty">
    <strong>{specialty.title}</strong>
    <p>{specialty.description}</p>
    <details>
      <summary>内置专科记忆 · {specialty.practices.length} 条</summary>
      <small>供核对资料和准备追问使用，不保存个人病情，不替代医生判断。</small>
      {specialty.practices.map(item => <article key={item.title}>
        <b>{item.title}</b>
        <p>{item.guidance}</p>
        {item.source.startsWith('https://www.cancer.gov/') &&
          <a href={item.source} target="_blank" rel="noopener noreferrer">美国国家癌症研究所参考资料 ↗</a>}
      </article>)}
    </details>
  </section>
}

export function PreferencesPanel({ role, status }: { role: string; status: MemoryStatus }) {
  const [section, select] = useState<'tone' | 'habits'>('tone')
  const [draft, setDraft] = useState<Preferences>()
  const [busy, setBusy] = useState(false)
  const [message, notify] = useState('')
  const [revision, reload] = useState(0)
  useEffect(() => {
    let active = true
    fetchPreferences().then(value => { if (active) setDraft(value) })
      .catch(() => { if (active) notify('偏好读取失败') })
    return () => { active = false }
  }, [revision])
  if (!draft) return <div className="bc-copilot-messages">{message || '正在读取偏好…'}
    {message && <button onClick={() => { notify(''); reload(n => n + 1) }}>重试</button>}</div>
  function change(patch: Partial<Preferences>) {
    setDraft({ ...draft!, ...patch })
    notify('修改尚未保存')
  }
  async function save(value: Preferences) {
    setBusy(true)
    try {
      setDraft(await savePreferences(value))
      notify('已保存，下次大模型回答时生效')
    } catch { notify('保存失败，请重试') }
    finally { setBusy(false) }
  }
  return <div className="bc-copilot-messages bc-personal">
    <h3><Fingerprint size={22}/>我的智伴</h3>
    <SpecialtyPanel role={role} status={status}/>
    <p>偏好仅跟随当前账号。规则回答和拒答保持原样。</p>
    <div className="bc-pair">
      <button aria-pressed={section === 'tone'} onClick={() => select('tone')}>
        <b>人设</b><span>{tones[draft.tone]} · {lengths[draft.length]}</span><Heart weight="fill"/></button>
      <button aria-pressed={section === 'habits'} onClick={() => select('habits')}>
        <b>记忆</b><span>{draft.habits.length} 条沟通偏好</span><Sparkle weight="fill"/></button>
    </div>
    <fieldset disabled={busy}>
      {section === 'tone' ? <>
        <legend>说话风格</legend>
        <div className="bc-choices">{(Object.keys(tones) as Preferences['tone'][]).map(t =>
          <button key={t} aria-pressed={draft.tone === t} onClick={() => change({ tone: t })}>{tones[t]}</button>)}</div>
        <p className="bc-sample">语气示例 · {samples[draft.tone]}</p>
        <b>回答长度</b>
        <div className="bc-choices">{(Object.keys(lengths) as Preferences['length'][]).map(l =>
          <button key={l} aria-pressed={draft.length === l} onClick={() => change({ length: l })}>{lengths[l]}</button>)}</div>
      </> : <>
        <legend>希望智伴记住什么？</legend>
        {(Object.keys(habits) as Preferences['habits']).map(h =>
          <label key={h}><input type="checkbox" checked={draft.habits.includes(h)}
            onChange={e => change({ habits: e.target.checked ? [...draft.habits, h] : draft.habits.filter(x => x !== h) })}/>{habits[h]}</label>)}
        <small>取消勾选并保存即可忘记。这里不保存病情和对话原文。</small>
      </>}
      <div className="bc-actions">
        <button onClick={() => change(defaults)}>恢复默认</button>
        <button onClick={() => save(draft)}>保存偏好</button>
      </div>
      <span role="status">{message}</span>
    </fieldset>
    <details><summary>查看原有记忆库</summary><MemoryPanel role={role} status={status}/></details>
  </div>
}
