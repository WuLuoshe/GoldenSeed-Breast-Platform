// Run against an isolated, freshly seeded local demo with a public CAMELYON sample.
const assert = require('node:assert/strict')
const { chromium } = require(process.env.PLAYWRIGHT_MODULE_PATH || 'playwright')
const base = 'http://127.0.0.1:5173'
const button = (page, name) => page.getByRole('button', { name, exact: true })
const link = (page, name) => page.getByRole('link', { name, exact: true }).first()

const sampleTokens = (process.env.WSI_SAMPLE_MATCH || 'normal_108|normal_152|tumor_043|patient_000_node_4')
  .split('|').map(item => item.trim()).filter(Boolean)

async function enter(page, role) {
  await page.goto(base + '/staff/login')
  await button(page, role).click()
  const entry = page.getByRole('link', { name: '统一健康档案', exact: true })
    .or(page.getByRole('link', { name: /患者管理|进入患者档案|查看档案|临床档案/ })).first()
  await entry.click()
  const viewerLink = page.getByRole('link', { name: '打开病理阅片', exact: true }).first()
  const patientLink = page.getByRole('link', { name: /查看档案|进入患者档案|临床档案/ }).first()
  await viewerLink.or(patientLink).waitFor()
  if (!(await viewerLink.isVisible())) {
    await patientLink.click()
  }
  await viewerLink.click()
  await page.locator('.wsi-overlay').waitFor({ state: 'attached' })
  const info = await page.locator('.wsi-reader-info').innerText()
  assert(sampleTokens.some(token => info.includes(token)), `Unexpected slide info: ${info}`)
}

async function draw(page) {
  await button(page, '框选').click()
  const overlay = page.locator('.wsi-draw-area')
  await overlay.scrollIntoViewIfNeeded()
  const { x, y, width, height } = await overlay.boundingBox()
  await page.mouse.move(x + width * 0.4, y + height * 0.35)
  await page.mouse.down()
  await page.mouse.move(x + width * 0.6, y + height * 0.55, { steps: 8 })
  await page.mouse.up()
  const [saved] = await Promise.all([
    page.waitForResponse(r => r.url().endsWith('/marks') && r.request().method() === 'POST'),
    button(page, '保存框选').click()
  ])
  assert.equal(saved.status(), 200)
  const box = await saved.json()
  assert.equal(box.can_delete, true)
  return box
}

async function run() {
  const browser = await chromium.launch({ channel: 'msedge', headless: true })
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
    const doctor = await browser.newPage()
    const errors = []
    for (const p of [page, doctor]) {
      p.on('pageerror', e => errors.push(e.message))
      p.setDefaultTimeout(12000)
    }
    await enter(page, '病理 / 影像工作台演示')
    const pid = new URL(page.url()).pathname.split('/').at(-2)
    const marks = page.locator('.wsi-marks')
    assert.equal(await marks.locator('li').count(), 0, 'Use a fresh test database')
    let writes = 0
    page.on('request', r => {
      if (r.url().endsWith('/marks') && r.method() === 'POST') writes++
    })
    // Fail exactly one read after the real write. Retry must not re-submit the mark.
    await page.route(base + '/v1/workflow/patients/' + pid, route =>
      route.fulfill({ status: 503, json: { detail: { message: 'test refresh failure' } } }), { times: 1 })
    const box = await draw(page)
    await marks.getByRole('alert').waitFor()
    await button(page, '重新刷新').click()
    await marks.getByText('当前患者的档案和诊疗时间线已更新。').waitFor()
    assert.equal(writes, 1)
    console.log('PASS refresh retry, exactly one POST')

    const coordinates = box.x + ', ' + box.y
    const event = page.locator('.bw-event').filter({ hasText: coordinates })
    await link(page, '诊疗时间线').click()
    await event.waitFor()
    await enter(doctor, '医生工作台演示')
    assert(doctor.url().includes(pid))
    await doctor.locator('.wsi-marks li').filter({ hasText: coordinates }).waitFor()
    assert.equal(await doctor.locator('.wsi-marks button[aria-label^="删除框选"]').count(), 0)
    console.log('PASS another clinician can locate but cannot delete')

    await link(page, '统一健康档案').click()
    await link(page, '打开病理阅片').click()
    const remove = button(page, '删除框选 ' + coordinates)
    await page.route('**/marks/' + box.id, route =>
      route.fulfill({ status: 403, json: {} }), { times: 1 })
    await remove.click()
    await marks.getByText(/标注删除失败/).waitFor()
    await remove.click()
    await marks.getByText('标注已删除。').waitFor()
    await link(page, '诊疗时间线').click()
    await page.getByRole('heading', { name: /诊疗时间线/ }).first().waitFor()
    assert.equal(await event.count(), 0)
    console.log('PASS owner delete error, retry and timeline without reload')
    assert.deepEqual(errors, [])
  } finally {
    await browser.close()
  }
}
run().catch(error => { console.error(error); process.exitCode = 1 })
