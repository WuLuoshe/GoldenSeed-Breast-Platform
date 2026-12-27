import { beginRequest } from './agentModel'
import { useEffect, useRef, useState } from 'react'
import {
  addKbFile, addKbNote, addKbUrl, deleteKbDocument, fetchKbDocument, fetchKbDocuments,
  fileBase64, fileError, searchKb, fetchKbInsights, updateKbDocument, uploadKbFiles, type KbPatch
} from '../../services/kbApi'
import { canManageKb, kbDate, kbDemo, kbDisclaimer, safeHttpUrl, scopeLabels, sourceLabels } from './kbModel'
import type { KbDocument, KbInsights, KbScope, KbSearchHit, KbSourceType } from './kbModel'

type Props = { role: string; localDemo: boolean; onChanged?: () => void }
type Filter = KbScope | ''
type Facets = { tag?: string; source_type?: KbSourceType }
type ViewProps = Props & {
  facets?: Facets; insights?: KbInsights; total?: number
  onFacets?: (facets: Facets) => void; onMore?: () => void
  onEdit?: (id: string, patch: KbPatch, close: () => void) => void
  onBatch?: (save: () => ReturnType<typeof uploadKbFiles>, scope: KbScope) => void
  docs: KbDocument[]; hits?: KbSearchHit[]; detail?: KbDocument; filter?: Filter
  busy?: boolean; error?: string; notice?: string; initialSource?: KbSourceType
  onList?: (scope: Filter) => void; onSearch?: (query: string) => void
  onPreview?: (id: string) => void; onDelete?: (id: string) => void
  onCreate?: (save: () => Promise<KbDocument>) => void
}
const options = Object.entries(scopeLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)

function parseTags(rawTags: string) {
  const tags = rawTags.split(/[,，]/).map(tag => tag.trim()).filter(Boolean)
  const warning = tags.length > 8 || tags.some(tag => tag.length > 24) ? '最多 8 个标签，每个不超过 24 字' : ''
  return { tags, warning }
}

function CreateForm({ busy, initialSource = 'note', onCreate, onBatch }: ViewProps) {
  const [source, setSource] = useState(initialSource)
  const [title, setTitle] = useState('')
  const [content, setContent] = useState('')
  const [files, setFiles] = useState<File[]>([])
  const upload = useRef<AbortController | null>(null)
  useEffect(() => () => upload.current?.abort(), [])
  useEffect(() => { if (!busy) upload.current = null }, [busy])
  const file = files[0]
  const [scope, setScope] = useState<KbScope>('clinical_staff')
  const [rawTags, setTags] = useState('')
  const [confirmed, setConfirmed] = useState(false)
  const { tags, warning: tagWarning } = parseTags(rawTags)
  const warning = tagWarning || files.map(fileError)
    .map((error, i) => error && files[i].name + '：' + error).filter(Boolean).join('、')
  const valid = confirmed && !warning && (source === 'note' ? title.trim() && content.trim()
    : source === 'file' ? file : safeHttpUrl(content.trim()))
  return <form className="bc-copilot-kb-form" onChange={e => {
    if (!(e.target instanceof HTMLInputElement && e.target.type === 'checkbox')) setConfirmed(false)
  }} onSubmit={e => {
    e.preventDefault()
    if (!valid || busy) return
    const base = { title: title.trim() || undefined, scope, tags, confirm_no_phi: true as const }
    if (source === 'file') {
      const controller = new AbortController()
      upload.current = controller
      if (onBatch) onBatch(() => uploadKbFiles(files, base, controller.signal), scope)
      else onCreate?.(async () => addKbFile({
        ...base, filename: file.name, content_base64: await fileBase64(file, controller.signal)
      }, controller.signal))
      return
    }
    onCreate?.(async () => {
      if (source === 'url') return addKbUrl({ ...base, url: content.trim() })
      return addKbNote({ ...base, title: title.trim(), content })
    })
  }}>
    <div className="bc-copilot-modes" role="tablist" aria-label="添加方式">
      {(Object.keys(sourceLabels) as KbSourceType[]).map(key =>
        <button type="button" key={key} role="tab" aria-selected={source === key} disabled={busy}
          onClick={() => {
            if (source === key) return
            setSource(key)
            setFiles([])
            setContent('')
            setConfirmed(false)
          }}>{sourceLabels[key]}</button>)}
    </div>
    <fieldset disabled={busy}>
      <label>标题{source !== 'note' && '（选填）'}<input required={source === 'note'} maxLength={120}
        value={title} onChange={e => setTitle(e.target.value)}/></label>
      {source === 'note' && <label>正文<textarea required rows={4} maxLength={100000} value={content}
        onChange={e => setContent(e.target.value)}/></label>}
      {source === 'file' && <label>文件（最多 2 MiB）<input required type="file" multiple accept=".pdf,.docx,.md,.txt"
        onChange={e => setFiles(Array.from(e.target.files || []))}/></label>}
      {source === 'url' && <label>网页地址<input required type="url" maxLength={2048} value={content}
        placeholder="https://" onChange={e => setContent(e.target.value)}/></label>}
      <label>保存到<select value={scope} onChange={e => setScope(e.target.value as KbScope)}>{options}</select></label>
      <label>标签（逗号分隔，最多 8 个）<input value={rawTags} onChange={e => setTags(e.target.value)}/></label>
      {warning && <div role="alert">{warning}</div>}
      <label><input type="checkbox" required name="confirm_no_phi" checked={confirmed}
        onChange={e => setConfirmed(e.target.checked)}/>我确认内容不含患者姓名、住院号、联系方式等个人信息</label>
      <button disabled={!valid || busy}>添加文档</button>
    </fieldset>
    {busy && upload.current && <button type="button" onClick={() => upload.current?.abort()}>取消上传</button>}
  </form>
}

function EditForm({ doc, busy, onEdit, cancel }: Pick<ViewProps, 'busy' | 'onEdit'> & {
  doc: KbDocument; cancel: () => void
}) {
  const [title, setTitle] = useState(doc.title)
  const [scope, setScope] = useState(doc.scope)
  const [rawTags, setTags] = useState(doc.tags.join('，'))
  const [confirmed, setConfirmed] = useState(false)
  const { tags, warning } = parseTags(rawTags)
  const valid = confirmed && !warning && title.trim()
  return <form className="bc-copilot-kb-form" onChange={e => {
    if (!(e.target instanceof HTMLInputElement && e.target.type === 'checkbox')) setConfirmed(false)
  }} onSubmit={e => {
    e.preventDefault()
    if (!valid || busy) return
    onEdit?.(doc.id, { title: title.trim(), scope, tags, confirm_no_phi: true }, cancel)
  }}>
    <fieldset disabled={busy}>
      <label>标题<input required maxLength={120} value={title} onChange={e => setTitle(e.target.value)}/></label>
      <label>保存到<select value={scope} onChange={e => setScope(e.target.value as KbScope)}>{options}</select></label>
      <label>标签（逗号分隔，最多 8 个）<input value={rawTags} onChange={e => setTags(e.target.value)}/></label>
      {warning && <div role="alert">{warning}</div>}
      <label><input type="checkbox" required name="confirm_no_phi" checked={confirmed}
        onChange={e => setConfirmed(e.target.checked)}/>我确认内容不含患者姓名、住院号、联系方式等个人信息</label>
      <div className="bc-copilot-links">
        <button disabled={!valid}>保存修改</button>
        <button type="button" onClick={cancel}>取消</button>
      </div>
    </fieldset>
  </form>
}

export function KbPanelView(v: ViewProps) {
  const staff = canManageKb(v.role)
  const [query, setQuery] = useState('')
  const [pending, setPending] = useState('')
  const [editing, setEditing] = useState('')
  const [activeHit, setActiveHit] = useState<string>()
  if (v.localDemo) return <p>{kbDemo}</p>
  const docs = v.docs.filter(doc => staff || doc.scope === 'public')
  const hits = v.hits?.filter(hit => staff || hit.scope === 'public')
  const insights = staff ? v.insights : undefined
  const tags = new Set(insights?.top_tags?.length ? insights.top_tags.map(item => item.tag) : docs.flatMap(doc => doc.tags))
  if (v.facets?.tag) tags.add(v.facets.tag)
  const detail = staff || v.detail?.scope === 'public' ? v.detail : undefined
  const preview = detail?.chunks?.map(chunk =>
    <div key={chunk.chunk_id}><b>{chunk.locator}</b><p>{chunk.preview}</p></div>)
  function changeFacets(next: Facets) {
    setPending('')
    setEditing('')
    v.onFacets?.({ ...v.facets, ...next })
  }
  const sources = [['', '全部来源'], ...Object.entries(sourceLabels)]
  return <section className="bc-copilot-kb" aria-busy={v.busy}>
    {!staff && <b>公共科普库 · 只读</b>}
    <footer>{kbDisclaimer}</footer>
    {insights && <div className="bc-kb-insights">共 {insights.total} 份文档
      {insights.missing_kb_total > 0 && <> · 待补盲区 {insights.missing_kb_total} 次</>}
    </div>}
    <div className="bc-kb-filters">
      {staff && <select aria-label="知识库范围" value={v.filter || ''} disabled={v.busy}
        onChange={e => { setQuery(''); setPending(''); setEditing(''); v.onList?.(e.target.value as Filter) }}>
        <option value="">全部</option>{options}
      </select>}
      {!hits && staff && <select aria-label="文档来源" value={v.facets?.source_type || ''} disabled={v.busy}
        onChange={e => changeFacets({ source_type: e.target.value as KbSourceType || undefined })}>
        {sources.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select>}
    </div>
    {!hits && !staff && v.onFacets && <div className="bc-copilot-links">
      {sources.map(([key, label]) => <button key={key} disabled={v.busy}
        aria-pressed={(v.facets?.source_type || '') === key}
        onClick={() => changeFacets({ source_type: key as KbSourceType || undefined })}>{label}</button>)}
    </div>}
    {!hits && tags.size > 0 && <div className="bc-copilot-links">
      {[...tags].map(tag => <button key={tag} disabled={v.busy} aria-pressed={tag === v.facets?.tag}
        onClick={() => changeFacets({ tag: tag === v.facets?.tag ? undefined : tag })}>{tag}</button>)}
    </div>}
    <form className="bc-copilot-links" onSubmit={e => {
      e.preventDefault()
      setPending('')
      setEditing('')
      setActiveHit(undefined)
      if (!v.busy && query.trim()) v.onSearch?.(query.trim())
    }}>
      <input type="search" aria-label="搜索知识库" placeholder="搜索知识库" maxLength={500}
        value={query} onChange={e => setQuery(e.target.value)}/>
      <button disabled={v.busy || !query.trim()}>搜索</button>
      {hits && <button type="button" disabled={v.busy} onClick={() => {
        setQuery('')
        v.onList?.(v.filter || '')
      }}>返回列表</button>}
    </form>
    {staff && <details><summary>添加知识库文档</summary><CreateForm {...v}/></details>}
    {v.error && <div role="alert">{v.error}</div>}
    <div role="status">{v.busy ? '处理中…' : v.notice}</div>
    {hits ? hits.map(hit => <article key={hit.chunk_id} className="bc-copilot-kb-item">
      <b>{hit.title}</b> · {hit.locator}<p>{hit.snippet}</p>
      <button disabled={v.busy} aria-expanded={detail?.id === hit.doc_id && (!activeHit || activeHit === hit.chunk_id)}
        onClick={() => {
          if (detail?.id !== hit.doc_id || activeHit === hit.chunk_id) v.onPreview?.(hit.doc_id)
          setActiveHit(hit.chunk_id)
        }}>查看所属文档</button>
      {detail?.id === hit.doc_id && (!activeHit || activeHit === hit.chunk_id) && preview}
    </article>) : docs.map(doc => <article key={doc.id} className="bc-copilot-kb-item">
      <b>{doc.title}</b>
      <div><small className="bc-copilot-kb-badge" data-scope={doc.scope}>{scopeLabels[doc.scope]}</small>
        {sourceLabels[doc.source_type]} · {doc.chunk_count} 段 · {kbDate(doc.created_at)}</div>
      {doc.tags.length > 0 && <div>{doc.tags.join(' · ')}</div>}
      <div className="bc-copilot-links">
        <button disabled={v.busy} aria-expanded={detail?.id === doc.id}
          onClick={() => v.onPreview?.(doc.id)}>{detail?.id === doc.id ? '收起摘录' : '查看摘录'}</button>
        {staff && doc.can_delete && editing !== doc.id && pending !== doc.id &&
          <button disabled={v.busy} onClick={() => { setPending(''); setEditing(doc.id) }}>编辑</button>}
        {staff && doc.can_delete && (pending === doc.id ? <>
          <button disabled={v.busy} className="bc-kb-delete" onClick={() => {
            setPending('')
            v.onDelete?.(doc.id)
          }}>确认删除</button>
          <button onClick={() => setPending('')}>取消</button>
        </> : <button disabled={v.busy} className="bc-kb-delete" onClick={() => { setEditing(''); setPending(doc.id) }}>删除</button>)}
      </div>
      {staff && doc.can_delete && editing === doc.id &&
        <EditForm doc={doc} busy={v.busy} onEdit={v.onEdit} cancel={() => setEditing('')}/>}
      {detail?.id === doc.id && preview}
    </article>)}
    {!hits && docs.length < (v.total ?? 0) && <button disabled={v.busy} onClick={v.onMore}>加载更多</button>}
    {!v.busy && !v.error && !(hits ?? docs).length && (hits ? '未找到相关资料' : '暂无文档')}
  </section>
}

export function KbPanel(props: Props) {
  return <KbSession key={props.role + String(props.localDemo)} {...props}/>
}

function KbSession(props: Props) {
  const [facets, setFacets] = useState<Facets>({})
  const [total, setTotal] = useState(0)
  const nextOffset = useRef(0)
  const [insights, setInsights] = useState<KbInsights>()
  const [changes, setChanges] = useState(0)
  const [filter, setFilter] = useState<Filter>(canManageKb(props.role) ? '' : 'public')
  const [docs, setDocs] = useState<KbDocument[]>([])
  const [hits, setHits] = useState<KbSearchHit[]>()
  const [detail, setDetail] = useState<KbDocument>()
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [revision, setRevision] = useState(0)

  const sequence = useRef(0)
  async function run(action: (current: () => boolean) => Promise<void>) {
    const current = beginRequest(sequence)
    setBusy(true)
    setError('')
    setNotice('')
    try { await action(current) } catch (e) { if (current()) setError((e as Error).message) }
    finally { if (current()) setBusy(false) }
  }
  async function list(current: () => boolean, scope: Filter, next = facets, offset = 0) {
    if (!offset) {
      setFacets(next)
      setFilter(scope)
      setHits(undefined)
      setDetail(undefined)
      setDocs([])
      setTotal(0)
    }
    const page = await fetchKbDocuments({ scope: scope || undefined, limit: 100, offset, ...next })
    if (!current()) return
    nextOffset.current = offset + page.items.length
    setDocs(previous => [...new Map((offset ? previous.concat(page.items) : page.items).map(doc => [doc.id, doc])).values()])
    setTotal(page.items.length && nextOffset.current < page.total ? page.total : 0)
  }
  function changed() {
    props.onChanged?.()
    setChanges(value => value + 1)
  }
  useEffect(() => {
    if (props.localDemo || !canManageKb(props.role)) return
    let current = true
    void fetchKbInsights().catch(() => undefined).then(data => { if (current) setInsights(data) })
    return () => { current = false }
  }, [changes, props.role, props.localDemo])
  useEffect(() => {
    if (!props.localDemo) void run(current => list(current, filter))
    return () => { sequence.current++ }
  }, [props.localDemo])

  return <KbPanelView key={revision} {...props} {...{ docs, filter, hits, detail, busy, error, notice, facets, insights, total }}
    onFacets={next => run(current => list(current, filter, next))}
    onMore={() => run(current => list(current, filter, facets, nextOffset.current))}
    onEdit={(id, patch, close) => run(async current => {
      await updateKbDocument(id, patch)
      if (!current()) return
      close()
      changed()
      setNotice('文档已更新')
      await list(current, filter)
    })}
    onBatch={(save, scope) => run(async current => {
      const result = await save()
      if (!current()) return
      setNotice(result.notice)
      if (!result.success) return
      changed()
      setRevision(value => value + 1)
      await list(current, filter ? scope : filter, {})
    })}
    onList={scope => run(current => list(current, scope))}
    onSearch={query => run(async current => {
      setDetail(undefined)
      const result = await searchKb({ query, scopes: filter ? [filter] : undefined })
      if (current()) setHits(result.results)
    })}
    onPreview={id => run(async current => {
      const next = detail?.id === id ? undefined : await fetchKbDocument(id)
      if (current()) setDetail(next)
    })}
    onDelete={id => run(async current => {
      await deleteKbDocument(id)
      if (!current()) return
      changed()
      setNotice('文档已删除')
      await list(current, filter)
    })}
    onCreate={save => run(async current => {
      const doc = await save()
      if (!current()) return
      changed()
      setRevision(value => value + 1)
      setNotice('文档已添加')
      await list(current, filter && filter !== doc.scope ? doc.scope : filter, {})
    })}/>
}
