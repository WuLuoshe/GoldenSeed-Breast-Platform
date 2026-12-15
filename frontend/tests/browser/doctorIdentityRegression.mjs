import assert from 'node:assert/strict'

// 在已登录医生工作台、390px 视口调用；仅使用现有浏览器工具，无新增依赖。
// const { runDoctorIdentityRegression } = await import('file:///.../tests/browser/doctorIdentityRegression.mjs')
// await runDoctorIdentityRegression(tab)
export async function runDoctorIdentityRegression(tab) {
  const results = []
  const button = tab.playwright.getByRole('button', { name: '演示身份与退出', exact: true })
  async function state(label, open) {
    const actual = await tab.playwright.evaluate(() => {
      const element = document.querySelector('.dw-account-button')
      const controls = element?.getAttribute('aria-controls')
      return {
        name: element?.getAttribute('aria-label'),
        expanded: element?.getAttribute('aria-expanded'), controls,
        targetCount: controls ? document.querySelectorAll(`[id="${controls}"]`).length : 0,
        popovers: document.querySelectorAll('#dw-account-popover').length,
        focused: document.activeElement === element
      }
    })
    assert.equal(actual.name, '演示身份与退出', label)
    assert.equal(actual.expanded, String(open), label)
    assert.equal(actual.controls, open ? 'dw-account-popover' : null, label)
    assert.equal(actual.targetCount, open ? 1 : 0, label)
    assert.equal(actual.popovers, open ? 1 : 0, label)
    results.push({ label, ...actual })
    return actual
  }
  await state('initial collapsed', false)
  await button.press('Enter')
  await state('Enter opens unique real DOM target', true)
  await button.press('Tab')
  assert.equal(await tab.playwright.evaluate(() => document.activeElement?.textContent?.includes('退出演示')), true)
  await tab.playwright.locator('#dw-account-popover button').press('Escape')
  assert.equal((await state('Escape closes and restores focus', false)).focused, true)
  await button.press('Space')
  await state('Space opens', true)
  await button.press('Space')
  await state('Space closes', false)
  for (let index = 0; index < 3; index++) {
    await button.click()
    await state(`repeat ${index + 1} open`, true)
    await button.click()
    await state(`repeat ${index + 1} closed`, false)
  }
  await button.click()
  await tab.playwright.getByRole('heading', { name: '医生工作台', exact: true }).click()
  await state('outside click closes', false)
  return { passedStates: results.length, failed: 0, results }
}
