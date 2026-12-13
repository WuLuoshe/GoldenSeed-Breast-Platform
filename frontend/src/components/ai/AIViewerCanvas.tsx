import { useEffect, useRef, useState } from 'react'
import {
  ArrowsClockwise,
  Brain,
  CheckCircle,
  CircleNotch,
  FrameCorners,
  HandGrabbing,
  MagnifyingGlassMinus,
  MagnifyingGlassPlus,
  Scan
} from '@phosphor-icons/react'

type TaskModel = 'CAMELYON' | 'BCNB'

type AnalysisResult =
  | {
      task: 'CAMELYON'
      text: '[检测结果：发现转移灶 / 置信度：92%]'
      label: '转移灶'
    }
  | {
      task: 'BCNB'
      text: '[检测结果：成功定位肿瘤区域 / 面积：1.2mm²]'
      label: '肿瘤区域'
    }

const taskLabels: Record<TaskModel, string> = {
  CAMELYON: '任务 A：淋巴结转移灶识别 (CAMELYON)',
  BCNB: '任务 B：原发穿刺癌灶定位 (BCNB)'
}

const taskShortLabels: Record<TaskModel, string> = {
  CAMELYON: '淋巴结转移灶识别',
  BCNB: '原发穿刺癌灶定位'
}

const taskDescriptions: Record<TaskModel, string> = {
  CAMELYON: '识别淋巴结内转移癌灶，输出转移灶边界框与置信度。',
  BCNB: '定位原发乳腺穿刺切片中的肿瘤区域，输出肿瘤区域边界框与面积。'
}

const viewerTools = [
  { label: '放大', Icon: MagnifyingGlassPlus },
  { label: '缩小', Icon: MagnifyingGlassMinus },
  { label: '平移', Icon: HandGrabbing },
  { label: '重置视图', Icon: ArrowsClockwise },
  { label: '全屏', Icon: FrameCorners }
]

export default function AIViewerCanvas() {
  const [task, setTask] = useState<TaskModel>('CAMELYON')
  const [analyzing, setAnalyzing] = useState(false)
  const [result, setResult] = useState<AnalysisResult | null>(null)
  const timer = useRef<number | undefined>(undefined)

  useEffect(
    () => () => {
      if (timer.current) window.clearTimeout(timer.current)
    },
    []
  )

  function switchTask(next: TaskModel) {
    if (timer.current) window.clearTimeout(timer.current)
    setAnalyzing(false)
    setResult(null)
    setTask(next)
  }

  function analyze() {
    if (analyzing) return
    if (timer.current) window.clearTimeout(timer.current)
    setAnalyzing(true)
    setResult(null)
    const runningTask = task
    timer.current = window.setTimeout(() => {
      if (runningTask === 'CAMELYON')
        setResult({
          task: 'CAMELYON',
          text: '[检测结果：发现转移灶 / 置信度：92%]',
          label: '转移灶'
        })
      else
        setResult({
          task: 'BCNB',
          text: '[检测结果：成功定位肿瘤区域 / 面积：1.2mm²]',
          label: '肿瘤区域'
        })
      setAnalyzing(false)
    }, 1500)
  }

  const activeResult = result?.task === task ? result : null

  return (
    <div className="ai-viewer-workspace">
      <section className="ai-viewer-stage" aria-label="切片展示区">
        <div className="ai-viewer-toolbar">
          <div className="ai-viewer-toolbar-title">
            <Scan size={18} />
            <strong>WSI VIEWER</strong>
            <span>MOCK</span>
          </div>
          <div className="ai-viewer-tools" aria-label="阅片工具栏">
            {viewerTools.map(({ label, Icon }) => (
              <button
                type="button"
                key={label}
                aria-label={label}
                title={label}
              >
                <Icon size={18} />
              </button>
            ))}
          </div>
        </div>

        <div className="ai-slide-watermark">
          <span>公开数据集测试切片 (Mock)</span>
          <strong>
            {task === 'CAMELYON'
              ? 'CAMELYON 淋巴结演示'
              : 'BCNB 穿刺切片演示'}
          </strong>
          <small>公开数据演示 · 非真实患者影像</small>
        </div>

        {activeResult && (
          <div
            className={`ai-detection-box ai-detection-box--${activeResult.task.toLowerCase()}`}
          >
            <span>{activeResult.label}</span>
          </div>
        )}

        <div className="ai-viewer-status">
          <span className="ai-viewer-status-dot" aria-hidden="true" />
          <span>
            {activeResult
              ? `当前任务结果：${activeResult.label}`
              : analyzing
                ? 'AI 正在分析当前切片…'
                : '等待开始 AI 分析'}
          </span>
          <small>{task}</small>
        </div>
      </section>

      <aside className="ai-control-panel" aria-label="AI 任务控制面板">
        <div className="ai-control-heading">
          <div>
            <span className="pt-eyebrow">AI TASK CONTROL</span>
            <h2>选择分析任务</h2>
          </div>
          <Brain size={24} />
        </div>

        <div
          className="ai-task-grid"
          role="radiogroup"
          aria-label="当前任务模型"
        >
          {(Object.keys(taskLabels) as TaskModel[]).map((value, index) => (
            <button
              type="button"
              role="radio"
              aria-checked={task === value}
              className={`ai-task-card ${task === value ? 'is-active' : ''}`}
              disabled={analyzing}
              onClick={() => switchTask(value)}
              key={value}
            >
              <span>TASK {index === 0 ? 'A' : 'B'}</span>
              <strong>{value}</strong>
              <small>{taskShortLabels[value]}</small>
            </button>
          ))}
        </div>

        <div className="ai-model-summary">
          <span>模型说明</span>
          <p>{taskDescriptions[task]}</p>
          <small>结果仅对应当前任务，切换任务会清空上一次 Mock 结果。</small>
        </div>

        {activeResult ? (
          <section
            className={`ai-result-card ai-result-card--${activeResult.task.toLowerCase()}`}
            aria-live="polite"
          >
            <div className="ai-result-heading">
              <CheckCircle size={18} weight="fill" />
              <strong>分析完成</strong>
              <span>Mock</span>
            </div>
            <div className="ai-result-metric">
              <strong>
                {activeResult.task === 'CAMELYON' ? '92%' : '1.2mm²'}
              </strong>
              <span>
                {activeResult.task === 'CAMELYON' ? '置信度' : '肿瘤区域面积'}
              </span>
            </div>
            <p>{activeResult.text}</p>
            <small>{taskLabels[activeResult.task]}</small>
          </section>
        ) : (
          <div className="ai-result-placeholder" aria-live="polite">
            <Brain size={28} />
            <p>
              {analyzing
                ? '模型正在生成定位结果，请稍候。'
                : '完成分析后，检测结果与关键指标将在这里展示。'}
            </p>
          </div>
        )}

        <button
          className="button ai-analyze-button"
          disabled={analyzing}
          onClick={analyze}
        >
          {analyzing ? (
            <>
              <CircleNotch className="spin" size={20} />
              AI 分析中…
            </>
          ) : (
            <>
              <Brain size={20} />
              开始 AI 分析
            </>
          )}
        </button>
      </aside>
    </div>
  )
}
