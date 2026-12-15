import { useEffect, useRef, useState } from 'react'
import type { PointerEvent } from 'react'
import { createPortal } from 'react-dom'
import { useSearchParams } from 'react-router-dom'
import { Hand, Minus, Plus, RectangleDashed, SignOut } from '@phosphor-icons/react'
import OpenSeadragon from 'openseadragon'
import './wsi-workspace.css'
import { breastApi, checkWsiResponse, readBreastSession, wsiErrorMessage } from '../services/breastApi'
import { useWorkflow } from '../layouts/PatientLayout'

type Dataset = 'CAMELYON' | 'ACROBAT' | 'BCNB'
type Slide = { id: string, dataset: Dataset, name: string, extension: string }
type SlideInfo = { width: number, height: number, tile_size: number, overlap: number, max_level: number }
type Box = { x: number, y: number, width: number, height: number }
type Mark = Box & { id: string, can_delete?: boolean }

const sources: Record<Dataset, { tissue: string, link: string }> = {
  CAMELYON: { tissue: '乳腺癌相关淋巴结 H&E 切片', link: 'https://camelyon17.grand-challenge.org/Data/' },
  ACROBAT: { tissue: '乳腺手术标本 H&E / IHC 切片', link: 'https://researchdata.se/en/catalogue/dataset/2022-190-1' },
  BCNB: { tissue: '乳腺穿刺组织切片', link: 'https://bupt-ai-cz.github.io/BCNB/' },
}

const libraryUrl = '/v1/wsi/slides'

async function getJson<T>(url: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(url, { signal, headers: authHeaders() })
  await checkWsiResponse(response)
  return response.json()
}

function authHeaders() {
  return { Authorization: 'Bearer ' + readBreastSession()?.access_token }
}

export default function WsiWorkspace({ onExit }: { onExit: () => void }) {
  const { patientId } = useWorkflow()
  const [slides, setSlides] = useState<Slide[]>([])
  const [params, setParams] = useSearchParams()
  const [status, setStatus] = useState('正在获取切片目录…')
  const [attempt, setAttempt] = useState(0)
  const slide = slides.find(item => item.id === params.get('slide')) ?? slides[0]

  useEffect(() => {
    const controller = new AbortController()
    getJson<Slide[]>(libraryUrl, controller.signal).then(items => {
      if (controller.signal.aborted) return
      setSlides(items)
      setStatus(items.length ? '' : '切片库为空。配置公开切片目录后，刷新切片库。')
    }).catch(error => {
      if (!controller.signal.aborted) setStatus(wsiErrorMessage(error))
    })
    return () => controller.abort()
  }, [attempt])

  return <main className="wsi-page" id="main-content">
    <header className="wsi-header">
      <div><p>乳腺肿瘤全程管理平台</p><h1>病理切片工作台</h1></div>
      <button type="button" onClick={onExit}><SignOut size={17}/>返回档案</button>
    </header>
    <section className="wsi-library" aria-label="公开切片库">
      <label>公开切片
        <select value={slide?.id ?? ''} onChange={event => setParams({ slide: event.target.value }, { replace: true })} disabled={!slides.length}>
          {!slides.length && <option value="">暂无切片</option>}
          {slides.map(item => <option key={item.id} value={item.id}>{item.dataset} / {item.name}</option>)}
        </select>
      </label>
      <button type="button" onClick={() => { setStatus('正在获取切片目录…'); setAttempt(value => value + 1) }}>刷新切片库</button>
      {slide && <a href={sources[slide.dataset].link} target="_blank" rel="noreferrer">数据来源</a>}
    </section>
    {status && <p className="wsi-message" role="status">{status}</p>}
    {slide && <SlideViewer patientId={patientId} key={patientId + slide.id + '/' + attempt} slide={slide}/>}
  </main>
}

type Mode = 'low_fp' | 'quick' | 'expanded'
type Candidate = Box & { rank: number, score: number }
type AiResult = {
  width: number, height: number, coordinate_level: 0, heatmap_url: string,
  scored_tiles?: number, seconds?: number,
  quick: Candidate[], expanded: Candidate[], low_fp: Candidate[] | null
}
type AiJob = {
  job_id: string, status: 'queued' | 'running' | 'failed' | 'succeeded',
  progress?: { phase: string, scored_tiles: number, total_tiles: number | null } | null,
  result?: AiResult | null, error?: string | null
}

const phaseLabels: Record<string, string> = {
  queued: '排队中', preparing: '准备中', scoring: '分析图块', rendering: '生成热图', completed: '已完成'
}

function useSlideAi(path: string, info?: SlideInfo) {
  const [available, setAvailable] = useState<boolean>()
  const [healthStatus, setHealthStatus] = useState<'ok' | 'disabled' | 'unavailable'>()
  const [healthError, setHealthError] = useState('')
  const [healthCheck, setHealthCheck] = useState(0)
  const [attempt, setAttempt] = useState(0)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [result, setResult] = useState<AiResult>()
  const [mode, setMode] = useState<Mode>('low_fp')
  const [selected, select] = useState<Candidate>()
  const [showHeat, setShowHeat] = useState(false)
  const [opacity, setOpacity] = useState(0.45)
  const [heat, setHeat] = useState('')
  const [heatError, setHeatError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    getJson<{ available: boolean, status?: 'ok' | 'disabled' | 'unavailable' }>('/v1/wsi/ai/health', controller.signal)
      .then(data => {
        if (controller.signal.aborted) return
        setAvailable(data.available)
        setHealthStatus(data.status ?? (data.available ? 'ok' : 'unavailable'))
      })
      .catch(error => {
        const reason = wsiErrorMessage(error)
        if (controller.signal.aborted || !reason) return
        setHealthError(reason)
        setAvailable(false)
        setHealthStatus('unavailable')
      })
    return () => controller.abort()
  }, [healthCheck])

  function recheck() {
    setHealthError('')
    setAvailable(undefined)
    setHealthCheck(value => value + 1)
  }

  useEffect(() => {
    if (!attempt || !info) return
    const controller = new AbortController()
    const signal = controller.signal
    let timer: number | undefined
    async function request(jobId?: string) {
      try {
        const response = await fetch(jobId ? path + '/' + jobId : path, {
          method: jobId ? 'GET' : 'POST', signal, headers: authHeaders()
        })
        await checkWsiResponse(response)
        const job: AiJob = await response.json()
        if (signal.aborted) return
        if (job.status === 'queued' || job.status === 'running') {
          const p = job.progress
          const label = p ? (phaseLabels[p.phase] ?? p.phase) : job.status
          setMessage(p ? label + ' · ' + p.scored_tiles + ' / ' + (p.total_tiles ?? '待统计') : label)
          timer = window.setTimeout(() => request(job.job_id), 1500)
          return
        }
        const data = job.result
        if (job.status === 'failed') setMessage(job.error || 'AI 任务失败，请重试。')
        else if (!data || data.coordinate_level !== 0 || data.width !== info?.width || data.height !== info.height) {
          setMessage('结果坐标与当前切片不一致，已停止显示。')
        } else {
          setResult(data)
          setMessage('')
        }
      } catch (error) {
        if (signal.aborted) return
        setMessage(wsiErrorMessage(error))
      }
      setBusy(false)
    }
    void request()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [attempt, info, path])

  useEffect(() => {
    if (!result || !showHeat) return
    const controller = new AbortController()
    let objectUrl = ''
    setHeatError('')
    fetch(result.heatmap_url, { signal: controller.signal, headers: authHeaders() })
      .then(async response => {
        await checkWsiResponse(response)
        return response.blob()
      }).then(blob => {
        if (controller.signal.aborted) return
        objectUrl = URL.createObjectURL(blob)
        setHeat(objectUrl)
      }).catch(error => { if (!controller.signal.aborted) setHeatError(wsiErrorMessage(error)) })
    return () => {
      controller.abort()
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [result, showHeat])

  function run() {
    setBusy(true)
    setMessage('正在提交…')
    select(undefined)
    setResult(undefined)
    setMode('low_fp')
    setShowHeat(false)
    setHeat('')
    setAttempt(value => value + 1)
  }

  return { available, healthError, healthStatus, recheck, busy, message, run, result, mode, setMode, selected, select,
    showHeat, setShowHeat, heat, setHeat, heatError, opacity, setOpacity }
}

type PanelProps = {
  slide: Slide, ready: boolean, locked: boolean, ai: ReturnType<typeof useSlideAi>,
  locate: (box: Box) => void, adopt: (mark: Mark) => void
}

export function AiPanel({ slide, ready, locked, ai, locate, adopt }: PanelProps) {
  const supported = slide.dataset === 'CAMELYON' && slide.extension === '.tif'
  const candidates = ai.result?.[ai.mode]
  return <section className="wsi-ai" aria-label="AI 癌灶辅助提示">
    <h2>AI 癌灶辅助提示</h2>
    <p>GenBio-PathFM · CAMELYON 辅助提示，仅供参考，须由医生复核确认</p>
    {!supported ? <p>仅支持 CAMELYON 淋巴结 H&E .tif 切片。</p> :
      !ai.available && <p>
        {ai.available === false
          ? ai.healthError || (ai.healthStatus === 'disabled' ? 'AI 服务未启用，可继续人工阅片与框选。' : 'AI 服务暂不可用，可继续人工阅片与框选。')
          : '正在检查 AI 服务…'}
        {ai.available === false && ai.healthStatus !== 'disabled' && ai.recheck && (
          <button type="button" onClick={ai.recheck}>重新检查</button>
        )}
      </p>}
    <button type="button" disabled={!supported || !ready || !ai.available || ai.busy || locked} onClick={ai.run}>运行 AI 癌灶提示</button>
    {ai.message && <p role="status">{ai.message}</p>}
    {supported && ai.result && <>
      {ai.result.scored_tiles !== undefined && ai.result.seconds !== undefined && (
        <p>已分析 {ai.result.scored_tiles} 个图块（耗时 {ai.result.seconds} 秒）</p>
      )}
      <label>候选模式
        <select value={ai.mode} onChange={event => { ai.setMode(event.target.value as Mode); ai.select(undefined) }}>
          <option value="low_fp">低误报</option>
          <option value="quick">快速筛查</option>
          <option value="expanded">扩展候选</option>
        </select>
      </label>
      <label><input type="checkbox" checked={ai.showHeat} onChange={event => {
        ai.setHeat('')
        ai.setShowHeat(event.target.checked)
      }}/>叠加热力图</label>
      {ai.showHeat && <label>透明度<input type="range" min="0" max="100" value={Math.round((1 - ai.opacity) * 100)}
        onChange={event => ai.setOpacity(1 - Number(event.target.value) / 100)}/></label>}
      {ai.showHeat && ai.heatError && <p role="alert">热力图加载失败，{ai.heatError}</p>}
      {!candidates ? <p>未提供低误报校准结果，请切换候选模式。</p> :
        !candidates.length ? <p>暂无达到阈值的疑似区域</p> :
          <ol>{candidates.map(candidate => {
            const { rank, x, y, width, height, score } = candidate
            return <li key={rank}>
              <button type="button" disabled={locked} aria-pressed={ai.selected === candidate}
                onClick={() => { ai.select(candidate); locate(candidate) }}>定位 #{rank} · {x}, {y}<span>提示分 {score.toFixed(2)}</span></button>
              <button type="button" disabled={locked} onClick={() => adopt({ id: crypto.randomUUID(), x, y, width, height })}>采纳为人工标注</button>
            </li>
          })}</ol>}
    </>}
  </section>
}

function SlideViewer({ slide, patientId }: { slide: Slide, patientId: string }) {
  const { refreshPatient } = useWorkflow()
  const url = libraryUrl + '/' + slide.dataset + '/' + slide.id
  const patientSlide = '/wsi/patients/' + patientId + '/slides/' + slide.dataset + '/' + slide.id
  const marksPath = patientSlide + '/marks'
  const host = useRef<HTMLDivElement>(null)
  const viewer = useRef<OpenSeadragon.Viewer | null>(null)
  const drag = useRef<{ pointerId: number, start: OpenSeadragon.Point, clientX: number, clientY: number } | null>(null)
  const [info, setInfo] = useState<SlideInfo>()
  const ai = useSlideAi('/v1' + patientSlide + '/ai-jobs', info)
  const [overlay, setOverlay] = useState<HTMLDivElement>()
  const [marks, setMarks] = useState<Mark[]>([])
  const [draft, setDraft] = useState<Box>()
  const [drawing, setDrawing] = useState(false)
  const [active, setActive] = useState('')
  const [saving, setSaving] = useState(false)
  const [syncPending, setSyncPending] = useState(false)
  const [zoom, setZoom] = useState(1)
  const [status, setStatus] = useState('正在打开切片…')
  const [tileFailed, setTileFailed] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    const element = host.current
    if (!element) return
    Promise.all([
      getJson<SlideInfo>(url, controller.signal),
      getJson<Mark[]>('/v1' + marksPath, controller.signal)
    ]).then(([metadata, saved]) => {
      if (controller.signal.aborted) return
      setInfo(metadata)
      setMarks(saved)

      const instance = OpenSeadragon({
        loadTilesWithAjax: true, ajaxHeaders: authHeaders(),
        element, showNavigationControl: false, showNavigator: true,
        navigatorPosition: 'BOTTOM_RIGHT', navigatorSizeRatio: 0.18, navigatorMaintainSizeRatio: true,
        animationTime: 0.25, imageLoaderLimit: 6, maxZoomPixelRatio: 1,
        visibilityRatio: 0.65, constrainDuringPan: true,
      })
      viewer.current = instance
      const overlayElement = document.createElement('div')
      overlayElement.className = 'wsi-overlay'
      instance.addHandler('open', () => {
        const bounds = instance.world.getItemAt(0).getBounds()
        instance.addOverlay({ element: overlayElement, location: bounds, checkResize: false })
        setOverlay(overlayElement)
        setStatus(message => message === '正在打开切片…' ? '' : message)
      })
      instance.addHandler('viewport-change', () => {
        const viewport = instance.viewport
        setZoom(viewport.getZoom(true) / viewport.getHomeZoom())
      })
      instance.addHandler('open-failed', () => setStatus('无法打开切片。请刷新切片库重试。'))
      instance.addHandler('tile-load-failed', () => setTileFailed(true))
      const tileSource = new OpenSeadragon.TileSource({
        width: metadata.width, height: metadata.height, tileSize: metadata.tile_size,
        tileOverlap: metadata.overlap, maxLevel: metadata.max_level,
      })
      tileSource.getTileUrl = (level, column, row) => url + '/tiles/' + level + '/' + column + '_' + row + '.jpg'
      instance.open({ tileSource })
    }).catch(error => {
      if (!controller.signal.aborted) setStatus(wsiErrorMessage(error))
    })
    return () => {
      controller.abort()
      viewer.current?.destroy()
      viewer.current = null
    }
  }, [marksPath, url])

  function imagePoint(event: PointerEvent<HTMLDivElement>) {
    const instance = viewer.current!
    const area = event.currentTarget.getBoundingClientRect()
    const pixel = new OpenSeadragon.Point(event.clientX - area.left, event.clientY - area.top)
    const point = instance.world.getItemAt(0).viewportToImageCoordinates(instance.viewport.pointFromPixel(pixel, true), true)
    return new OpenSeadragon.Point(
      Math.max(0, Math.min(info!.width, Math.round(point.x))),
      Math.max(0, Math.min(info!.height, Math.round(point.y))),
    )
  }

  function moveBox(event: PointerEvent<HTMLDivElement>) {
    if (drag.current?.pointerId !== event.pointerId) return
    const { start } = drag.current
    const end = imagePoint(event)
    const box = { x: Math.min(start.x, end.x), y: Math.min(start.y, end.y),
      width: Math.abs(start.x - end.x), height: Math.abs(start.y - end.y) }
    setDraft(box)
    return box
  }

  function stopDrawing() {
    drag.current = null
    setDrawing(false)
    setDraft(undefined)
  }

  async function syncTimeline() {
    const synced = await refreshPatient().catch(() => false)
    setSyncPending(!synced)
    return synced
  }

  async function retrySync() {
    setSaving(true)
    if (await syncTimeline()) setStatus('当前患者的档案和诊疗时间线已更新。')
    setSaving(false)
  }

  async function save(newMark?: Mark, deletedId?: string) {
    setSaving(true)
    try {
      if (newMark) {
        const saved = await breastApi<Mark>(marksPath, 'POST', newMark)
        setMarks(current => [...current.filter(mark => mark.id !== saved.id), saved])
      } else if (deletedId) {
        await breastApi(marksPath + '/' + deletedId, 'DELETE')
        setMarks(current => current.filter(mark => mark.id !== deletedId))
      }
      if (newMark) {
        setActive(newMark.id)
        setDraft(undefined)
      } else {
        setActive(current => current === deletedId ? '' : current)
      }
      await syncTimeline()
      setStatus(newMark ? '标注已保存。' : '标注已删除。')
    } catch (error) {
      setStatus((newMark ? '标注保存失败，' : '标注删除失败，') + (error as Error).message)
    } finally {
      setSaving(false)
    }
  }

  function zoomBy(factor: number) {
    const viewport = viewer.current!.viewport
    viewport.zoomBy(factor)
    viewport.applyConstraints()
  }

  function locate(mark: Box) {
    const instance = viewer.current!
    const box = instance.world.getItemAt(0).imageToViewportRectangle(mark.x, mark.y, mark.width, mark.height)
    instance.viewport.fitBoundsWithConstraints(new OpenSeadragon.Rect(box.x - box.width / 4, box.y - box.height / 4, box.width * 1.5, box.height * 1.5))
  }

  return <div className="wsi-grid">
    <section className="wsi-reader" aria-label="切片阅览">
      <div className="wsi-reader-info">
        <strong>{slide.name}</strong><span>{sources[slide.dataset].tissue}</span>
      </div>
      <div className="wsi-toolbar" aria-label="切片工具">
        <div className="wsi-tool-group">
          <button type="button" disabled={!overlay} aria-pressed={!drawing} onClick={() => { if (drawing) stopDrawing() }}><Hand size={17}/>浏览</button>
          <button type="button" disabled={!overlay || Boolean(draft && !drawing)} aria-pressed={drawing} onClick={() => setDrawing(true)}><RectangleDashed size={18}/>框选</button>
        </div>
        <div className="wsi-tool-group">
          <button type="button" disabled={!overlay || drawing} aria-label="缩小" onClick={() => zoomBy(0.5)}><Minus size={17}/></button>
          <output aria-label="相对全览缩放" aria-live="off">{zoom.toFixed(1)}×</output>
          <button type="button" disabled={!overlay || drawing} aria-label="放大" onClick={() => zoomBy(2)}><Plus size={17}/></button>
          <button type="button" disabled={!overlay || drawing} onClick={() => viewer.current!.viewport.goHome()}>全览</button>
        </div>
      </div>
      <div className="wsi-stage">
        <div className="wsi-canvas" ref={host}/>
        {!overlay && <p className="wsi-stage-message" role="status">{status}</p>}
        {drawing && <div className="wsi-draw-area"
          onPointerDown={event => {
            if (!event.isPrimary || event.button !== 0 || drag.current) return
            event.currentTarget.setPointerCapture(event.pointerId)
            drag.current = { pointerId: event.pointerId, start: imagePoint(event), clientX: event.clientX, clientY: event.clientY }
          }}
          onPointerMove={moveBox}
          onPointerUp={event => {
            const current = drag.current
            if (!current || current.pointerId !== event.pointerId) return
            const box = moveBox(event)
            drag.current = null
            if (!box?.width || !box.height || Math.min(Math.abs(event.clientX - current.clientX), Math.abs(event.clientY - current.clientY)) < 4) {
              setDraft(undefined)
              return
            }
            setDrawing(false)
          }}
          onLostPointerCapture={event => {
            if (drag.current?.pointerId !== event.pointerId) return
            drag.current = null
            setDraft(undefined)
          }}
        />}
      </div>
      <div className="wsi-reader-footer">
        {drawing ? '在组织区域拖动鼠标或手指框选。' : '滚轮缩放，拖动平移，点右下角缩略图定位。'}
        {info && <span>{info.width.toLocaleString()} × {info.height.toLocaleString()} px</span>}
      </div>
      {tileFailed && <p role="status" className="wsi-message">部分图像加载失败。可刷新切片库重试。</p>}
    </section>
    <div className="wsi-sidebar">
    <aside className="wsi-marks" aria-label="人工标注">
      <h2>人工标注 <span>{marks.length}</span></h2>
      <p>标注保存在当前患者档案中，并关联当前切片。</p>
      {!marks.length && <p className="wsi-empty">选择「框选」后，在切片上拖出矩形。</p>}
      {marks.length > 0 && <ul>{marks.map(mark => <li key={mark.id}>
        <button type="button" disabled={!overlay || drawing} aria-pressed={active === mark.id} onClick={() => { ai.select(undefined); setActive(mark.id); locate(mark) }}>定位框选<span>{mark.x}, {mark.y} px</span></button>
        {mark.can_delete === true && <button type="button" disabled={saving} aria-label={'删除框选 ' + mark.x + ', ' + mark.y} onClick={() => save(undefined, mark.id)}>删除</button>}
      </li>)}</ul>}
      {(drawing || draft) && <div className="wsi-draft">
        <button type="button" onClick={stopDrawing}>取消框选</button>
        <button className="wsi-save" type="button" disabled={drawing || !draft || saving} onClick={() => save({ ...draft!, id: crypto.randomUUID() })}>保存框选</button>
      </div>}
      {overlay && <p className="wsi-mark-status" role="status">{status}</p>}
      {syncPending && <div role="alert">
        档案和诊疗时间线同步失败，请重新刷新，无需重复提交标注。
        <button type="button" disabled={saving} onClick={retrySync}>重新刷新</button>
      </div>}
    </aside>
    <AiPanel slide={slide} ready={!!overlay} locked={!overlay || drawing || !!draft || saving} ai={ai}
      locate={box => { setActive(''); locate(box) }} adopt={mark => save(mark)}/>
    </div>
    {overlay && info && createPortal(
      <svg width="100%" height="100%" viewBox={'0 0 ' + info.width + ' ' + info.height} preserveAspectRatio="none" aria-hidden="true">
        {ai.showHeat && ai.heat && <image href={ai.heat} x={0} y={0} width={info.width} height={info.height}
          opacity={ai.opacity} preserveAspectRatio="none"/>}
        {ai.selected && <rect className="wsi-ai-mark" x={ai.selected.x} y={ai.selected.y}
          width={ai.selected.width} height={ai.selected.height} vectorEffect="non-scaling-stroke"/>}
        {marks.map(mark => <rect key={mark.id} x={mark.x} y={mark.y} width={mark.width} height={mark.height}
          className={active === mark.id ? 'wsi-selected-mark' : ''} vectorEffect="non-scaling-stroke"/>)}
        {draft && <rect x={draft.x} y={draft.y} width={draft.width} height={draft.height} className="wsi-draft-mark" vectorEffect="non-scaling-stroke"/>}
      </svg>, overlay)}
  </div>
}
