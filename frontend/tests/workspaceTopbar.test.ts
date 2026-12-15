import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { expect, it } from 'vitest'
import WorkspaceTopbar from '../src/components/doctor/WorkspaceTopbar'

it('初始收起的身份按钮有名称与展开状态，且不引用未挂载的弹层', () => {
  const html = renderToStaticMarkup(createElement(MemoryRouter, null,
    createElement(WorkspaceTopbar, {
      activeKey: 'home', activeLabel: '工作台', roleLabel: '医生',
      onExit: () => {}, onOpenMenu: () => {}, menuOpen: false,
      menuButtonRef: { current: null }
    })))
  const button = html.match(/<button[^>]*class="icon-button dw-account-button"[^>]*>/)?.[0]
  expect(button).toBeDefined()
  expect(button).toContain('aria-label="演示身份与退出"')
  expect(button).toContain('aria-expanded="false"')
  expect(button).not.toContain('aria-controls=')
  expect(html).not.toContain('id="dw-account-popover"')
})
