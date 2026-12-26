const KEY = 'breastcare.copilot.hidden'
const EVENT = 'breastcare:copilot-visibility'

export function isCopilotHidden() {
  try {
    return localStorage.getItem(KEY) === '1'
  } catch {
    return false
  }
}

export function setCopilotHidden(hidden: boolean) {
  try {
    if (hidden) localStorage.setItem(KEY, '1')
    else localStorage.removeItem(KEY)
  } catch {
    /* 存储不可用时仅本次会话生效 */
  }
  window.dispatchEvent(new Event(EVENT))
}

export function onCopilotVisibilityChange(handler: () => void) {
  const sync = () => handler()
  window.addEventListener(EVENT, sync)
  window.addEventListener('storage', sync)
  return () => {
    window.removeEventListener(EVENT, sync)
    window.removeEventListener('storage', sync)
  }
}
