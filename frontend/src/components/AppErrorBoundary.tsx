import { Component } from 'react'
import type { ErrorInfo, ReactNode } from 'react'
import { Heartbeat } from '@phosphor-icons/react'

type Props = { children: ReactNode }
type State = { hasError: boolean }

/**
 * 全局渲染错误边界：任何页面崩溃时展示友好占位，而不是整屏红字。
 */
export default class AppErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false }

  static getDerivedStateFromError(): State {
    return { hasError: true }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('[ErrorBoundary] 页面渲染异常', error, info)
  }

  render() {
    if (!this.state.hasError) return this.props.children
    return (
      <div className="app-error-fallback" role="alert">
        <div className="app-error-card">
          <span className="app-error-icon" aria-hidden="true">
            <Heartbeat size={36} weight="duotone" />
          </span>
          <span className="app-error-eyebrow">DEMO SAFE MODE</span>
          <h1>系统演示中，请稍候</h1>
          <p>
            当前页面正在切换演示数据，稍等片刻或重新加载即可继续演示流程。
          </p>
          <button
            type="button"
            className="button"
            onClick={() => window.location.reload()}
          >
            重新加载
          </button>
        </div>
      </div>
    )
  }
}
