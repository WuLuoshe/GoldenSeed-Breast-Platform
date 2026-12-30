import { useEffect, useState } from 'react'
import { isCopilotHidden, onCopilotVisibilityChange, setCopilotHidden } from './copilotPrefs'
import '../../styles/care-copilot.css'

// 个人设置里的开关：隐藏后仍可在此恢复悬浮 IP
export function CopilotVisibilitySwitch() {
  const [hidden, setHidden] = useState(isCopilotHidden)
  useEffect(() => onCopilotVisibilityChange(() => setHidden(isCopilotHidden())), [])
  return <div className="bc-copilot-visibility">
    <div>
      <strong>悬浮助手图标</strong>
      <small>{hidden ? '已隐藏，右下角不再显示乳护智伴；可在此重新开启。' : '显示在页面右下角，左键轻点打开对话，左键拖动可移动位置。'}</small>
    </div>
    <button type="button" role="switch" aria-checked={!hidden} className="bc-copilot-switch"
      onClick={() => setCopilotHidden(!hidden)}>
      <span aria-hidden="true"/>{hidden ? '已隐藏' : '显示中'}
    </button>
  </div>
}
