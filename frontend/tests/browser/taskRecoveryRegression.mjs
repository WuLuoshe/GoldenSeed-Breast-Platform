import assert from 'node:assert/strict'

// 在已登录、初始状态的医生工作台中由现有 CUA 浏览器执行，无新增依赖。
export async function runTaskRecoveryRegression(tab, checkpoint = async () => {}) {
  const checks = []
  const reset = tab.playwright.getByRole('button', { name: '恢复演示数据', exact: true })
  const undo = tab.playwright.getByRole('button', { name: /撤销上一步/ })
  const redo = tab.playwright.getByRole('button', { name: /重做上一步/ })
  const status = tab.playwright.getByRole('combobox', { name: '处理状态', exact: true })
  const snapshot = () => tab.playwright.evaluate(() =>
    Array.from(document.querySelectorAll('.dw-home__task'))
      .map(el => ({ id: el.getAttribute('aria-labelledby'), status: el.getAttribute('data-status') }))
      .sort((a, b) => a.id.localeCompare(b.id)))
  async function controls(label, expectedReset, expectedUndo, expectedRedo) {
    assert.equal(await reset.count(), 1, label)
    assert.equal(await reset.isVisible(), true, label)
    assert.equal(await reset.isEnabled(), expectedReset, label)
    assert.equal(await undo.isEnabled(), expectedUndo, label)
    assert.equal(await redo.isEnabled(), expectedRedo, label)
    checks.push({ label, reset: expectedReset, undo: expectedUndo, redo: expectedRedo })
  }

  const initial = await snapshot()
  assert.equal(initial.length, 14)
  await controls('初始状态三按钮常驻且禁用', false, false, false)
  await checkpoint('initial-disabled')
  let afterTwo
  for (let i = 0; i < 12; i++) {
    await tab.playwright.getByRole('button', { name: '开始处理', exact: true }).first().click()
    if (i === 1) afterTwo = await snapshot()
  }
  const latest = await snapshot()
  for (let i = 0; i < 10; i++) await undo.click()
  assert.deepEqual(await snapshot(), afterTwo)
  await controls('十级撤销耗尽，历史外仍有差异可批量重置', true, false, true)
  for (let i = 0; i < 10; i++) await redo.click()
  assert.deepEqual(await snapshot(), latest)
  await controls('连续重做十次', true, true, false)
  await undo.click()
  await tab.playwright.getByRole('button', { name: '开始处理', exact: true }).first().click()
  await controls('撤销后新操作清空重做', true, true, false)

  for (let i = 0; i < 14; i++) {
    await tab.playwright.getByRole('button', { name: '标记为已处理（演示）', exact: true }).first().click()
  }
  const completed = await snapshot()
  assert.equal(completed.every(task => task.status === 'done'), true)
  await controls('全部完成，默认全部状态', true, true, false)
  await tab.playwright.getByRole('heading', { name: '待办任务', exact: true }).click()
  await checkpoint('all-done-default')
  await status.selectOption({ label: '待处理' })
  await controls('全部完成，切到待处理', true, true, false)
  await checkpoint('all-done-pending')
  await status.selectOption({ label: '全部状态' })
  await controls('待处理切回全部状态', true, true, false)
  assert.deepEqual(await snapshot(), completed)
  await tab.playwright.getByRole('button', { name: '癌前筛查 4', exact: true }).click()
  await controls('分类筛选不影响历史能力', true, true, false)
  await tab.playwright.getByRole('button', { name: '全部任务 14', exact: true }).click()

  await reset.click()
  assert.deepEqual(await snapshot(), initial)
  await controls('批量恢复后不能重复重置，仍能撤销整批', false, true, false)
  await checkpoint('batch-reset')
  await undo.click()
  assert.deepEqual(await snapshot(), completed)
  await controls('一次撤销还原全部14项', true, true, true)
  await redo.click()
  assert.deepEqual(await snapshot(), initial)
  await controls('一次重做恢复初始14项', false, true, false)
  assert.equal(await tab.playwright.getByText('医学审核：未接入', { exact: true }).count(), 5)
  await tab.reload()
  await tab.playwright.getByRole('heading', { name: '医生工作台', exact: true }).waitFor({ state: 'visible' })
  assert.deepEqual(await snapshot(), initial)
  await controls('刷新恢复初始状态且清空历史', false, false, false)
  return { passed: checks.length, failed: 0, checks }
}
