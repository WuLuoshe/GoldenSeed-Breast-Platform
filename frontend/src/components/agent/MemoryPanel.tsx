import { useEffect, useState } from 'react'
import { deleteMemory, fetchMemoryItems, reflectMemory } from '../../services/memoryApi'
import type { MemoryItem, MemoryStatus } from '../../services/memoryApi'

const labels = { mental_model: '经验总结', observation: '观察', experience: '经验' }
const pageSize = 10
const publicBank = 'public_education'

function bankLabel(bank: string) {
  if (bank === publicBank) return '公共科普'
  if (bank.startsWith('actor:')) return '个人经验'
  if (bank.startsWith('playbook:')) return '角色经验'
  return bank === 'shared_clinical_playbook' ? '临床共享经验' : bank
}

export function MemoryPanel({ role, status }: { role: string; status: MemoryStatus }) {
  const patient = role === 'patient'
  const banks = patient ? [publicBank] : status.writable_banks.filter(id => id !== publicBank || role === 'admin')
  const [selected, setSelected] = useState('')
  const bank = banks.includes(selected) ? selected : banks[0]
  if (!status.enabled || !bank) return <div className="bc-copilot-messages">暂无可用经验记录</div>
  return <div className="bc-copilot-messages bc-memory">
    {patient ? <b>公共科普 · 只读</b> : <label>经验记录 <select value={bank} onChange={e => setSelected(e.target.value)}>
      {banks.map(id => <option key={id} value={id}>{bankLabel(id)}</option>)}
    </select></label>}
    <Bank key={bank} bank={bank} patient={patient}/>
  </div>
}

function Bank({ bank, patient }: { bank: string; patient: boolean }) {
  const [offset, setOffset] = useState(0)
  const [revision, setRevision] = useState(0)
  const [page, setPage] = useState<{ items: MemoryItem[]; total: number }>()
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    setPage(undefined)
    setError('')
    fetchMemoryItems({ bank_id: bank, kind: patient ? 'mental_model' : undefined, limit: pageSize, offset })
      .then(result => {
        if (!active) return
        if (offset && !result.items.length) setOffset(Math.max(0, offset - pageSize))
        else setPage(result)
      }).catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [bank, patient, offset, revision])

  async function change(id?: string) {
    if (patient || busy || (id && !window.confirm('确认删除这条记录？'))) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      if (id) {
        await deleteMemory(id)
        setNotice('已删除')
      } else {
        const result = await reflectMemory(bank)
        setNotice(`已扫描 ${result.scanned} 条，新增 ${result.created} 条，更新 ${result.updated} 条`)
        setOffset(0)
      }
      setRevision(n => n + 1)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const items = page?.items.filter(item => item.bank_id === bank &&
    (!patient || (item.kind === 'mental_model' && item.status === 'active')))
  return <>
    {!patient && <button disabled={busy || !page} onClick={() => change()}>整理经验</button>}
    {notice && <p role="status">{notice}</p>}
    {error && <p role="alert">{error} <button onClick={() => setRevision(n => n + 1)}>重新加载</button></p>}
    {!page && !error && <p role="status">正在读取经验记录…</p>}
    {items?.length === 0 && <p>暂无经验记录</p>}
    {items?.map(item => <article key={item.id} className="bc-copilot-answer">
      <small>{labels[item.kind]} · 版本 {item.version}{item.status === 'superseded' && ' · 已替代'}</small>
      <p>{item.content}</p>
      {!patient && <button disabled={busy} onClick={() => change(item.id)}>删除</button>}
    </article>)}
    {page && <div className="bc-copilot-links">
      {offset > 0 && <button disabled={busy} onClick={() => setOffset(offset - pageSize)}>上一页</button>}
      {offset + pageSize < page.total && <button disabled={busy} onClick={() => setOffset(offset + pageSize)}>下一页</button>}
    </div>}
  </>
}
