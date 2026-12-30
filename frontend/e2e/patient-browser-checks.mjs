// LEGACY FLOW: targets the earlier self-registration (/patient/register phone form).
// In release/breast-v1.1, /patient/register intentionally renders BreastLogin (demo identity selector).
// Update or skip this script unless self-registration is explicitly re-enabled.
import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { mkdirSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const require = createRequire(import.meta.url)
const { chromium } = require(process.env.PLAYWRIGHT_MODULE_PATH || 'playwright')
const base = process.env.BASE_URL || 'http://127.0.0.1:5173'
const frontend = fileURLToPath(new URL('../', import.meta.url))
const output =
  process.env.PATIENT_QA_OUTPUT || path.join(frontend, 'tmp', 'patient-qa')
mkdirSync(output, { recursive: true })
const browser = await chromium.launch({
  channel: process.env.BROWSER_CHANNEL || 'msedge',
  headless: true
})
const results = []
const errors = []
const context = await browser.newContext({
  viewport: { width: 1440, height: 1000 }
})
const page = await context.newPage()
page.on('pageerror', (error) => errors.push(error.message))
page.on('console', (message) => {
  if (message.type() === 'error' && !message.text().includes('401'))
    errors.push(message.text())
})
async function check(name, action) {
  await action()
  results.push({ name, passed: true })
  console.log('PASS', name)
}
async function visit(route) {
  await page.goto(base + '/patient/' + route)
  await page.locator('.pt-content').waitFor()
  await page.evaluate(() => document.fonts.ready)
}
async function shot(name) {
  await page.evaluate(() => {
    document.activeElement?.blur()
    window.scrollTo(0, 0)
  })
  await page.waitForTimeout(500)
  await page.screenshot({ path: path.join(output, name), fullPage: true })
}
try {
  await check('注册、恢复码展示与首次建档', async () => {
    await page.goto(base + '/patient/register')
    const phone = '139' + String(Date.now()).slice(-8)
    await page.getByLabel('手机号', { exact: true }).fill(phone)
    await page.getByLabel('密码', { exact: true }).fill('PatientTest2026')
    await page.getByLabel('确认密码', { exact: true }).fill('PatientTest2026')
    await page.locator('input[type=checkbox]').check()
    await page.getByRole('button', { name: '注册并建档' }).click()
    await page.getByRole('heading', { name: '请妥善保存新的恢复码' }).waitFor()
    await page.getByRole('button', { name: '我已保存，继续' }).click()
    await page.waitForURL('**/patient/onboarding')
    await page.getByLabel('姓名', { exact: true }).fill('流程测试者')
    await page.getByLabel('年龄', { exact: true }).fill('35')
    await page
      .getByRole('checkbox', {
        name: '我同意本地服务保存上述健康信息用于本人的健康管理。'
      })
      .check()
    await page.getByRole('button', { name: '保存健康档案' }).click()
    await page.waitForURL('**/patient/workspace')
    await page.getByRole('heading', { name: '流程测试者，您好' }).waitFor()
    await shot('patient-home-desktop.png')
    await page.reload()
    await page.getByRole('heading', { name: '流程测试者，您好' }).waitFor()
  })
  let reportPath
  await check('图片上传、问卷、分析状态、审核申请与报告打印', async () => {
    await visit('screening')
    const darkImage = await page.evaluate(() => {
      const canvas = document.createElement('canvas')
      canvas.width = canvas.height = 400
      const context = canvas.getContext('2d')
      context.fillStyle = '#000'
      context.fillRect(0, 0, 400, 400)
      return canvas.toDataURL('image/png').split(',')[1]
    })
    await page.getByLabel('选择乳腺照片', { exact: true }).setInputFiles({ name: 'dark.png', mimeType: 'image/png', buffer: Buffer.from(darkImage, 'base64') })
    await page.getByText('图片整体过暗，请在均匀光线下重新拍摄', { exact: true }).waitFor()
    await page
      .getByLabel('选择乳腺照片', { exact: true })
      .setInputFiles(path.join(frontend, 'public/assets/breast-anatomy.svg'))
    await page.getByText('基础质量校验通过', { exact: false }).waitFor()
    await page.getByLabel('异常持续时间').selectOption('不足 1 周')
    await page.getByLabel('当前疼痛情况').selectOption('无疼痛')
    await page.getByLabel('异常表现与部位').fill('虚构症状记录，用于流程测试')
    await page.locator('input[type=checkbox]').check()
    assert.equal(
      await page
        .locator('.pt-check span')
        .last()
        .evaluate((element) => getComputedStyle(element).textDecorationLine),
      'none'
    )
    await shot('patient-screening-desktop.png')
    await page.getByRole('button', { name: '保存并进入分析' }).click()
    await page.waitForURL('**/patient/reports/*')
    reportPath = new URL(page.url()).pathname
    await page.getByRole('button', { name: '运行模拟分析' }).click()
    await page.getByText('风险 未评估', { exact: true }).waitFor()
    await page
      .getByRole('button', { name: '申请医生审核', exact: true })
      .click()
    await page
      .getByRole('button', { name: '已申请审核', exact: true })
      .waitFor()
    assert.equal(
      await page.getByRole('button', { name: /生成模拟审核回执/ }).count(),
      0
    )
    await shot('patient-report-desktop.png')
    await page.emulateMedia({ media: 'print' })
    assert.equal(await page.locator('.pt-sidebar').isVisible(), false)
    await page.pdf({
      path: path.join(output, 'patient-report.pdf'),
      format: 'A4',
      printBackground: true
    })
    await page.emulateMedia({ media: 'screen' })
  })
  await check('医院科室筛选、医生详情、预约与取消', async () => {
    await visit('appointments')
    await page.getByLabel('可预约时间').selectOption({ index: 1 })
    await page.getByLabel('就诊说明').fill('虚构预约流程测试')
    await page.getByRole('button', { name: '确认演示预约' }).click()
    await page.getByRole('heading', { name: '预约详情', exact: true }).waitFor()
    page.once('dialog', (dialog) => dialog.accept())
    await page.getByRole('button', { name: '取消预约', exact: true }).click()
    await page.getByText('已取消', { exact: true }).waitFor()
  })
  await check('检查资料上传与档案持久化', async () => {
    await visit('profile')
    await page.getByLabel('资料名称').fill('虚构病理资料演示')
    await page.getByLabel('资料类型').selectOption('病理报告')
    await page
      .getByLabel('选择附件', { exact: true })
      .setInputFiles(path.join(frontend, 'public/assets/breast-anatomy.svg'))
    await page.getByText('基础质量校验通过', { exact: false }).waitFor()
    await page.getByRole('button', { name: '保存到档案' }).click()
    await page.getByRole('heading', { name: '虚构病理资料演示' }).waitFor()
  })
  await check('康复日志与非确诊患者的医学只读空态', async () => {
    await visit('followup')
    await page.getByLabel('疼痛程度（0 无痛，10 最痛）').fill('2')
    await page
      .getByLabel('其他不适与想告诉医生的变化')
      .fill('流程测试，无真实症状')
    await page.getByRole('button', { name: '保存康复记录' }).click()
    await page.getByRole('heading', { name: '疼痛 2/10' }).waitFor()
    await visit('treatment')
    await page
      .getByRole('heading', { name: '暂无医生核实的诊疗记录' })
      .waitFor()
  })
  await check('留言、关联本人报告和历史沟通记录', async () => {
    await visit('messages')
    await page.getByLabel('留言内容').fill('这是一条虚构的沟通流程测试留言')
    await page.getByLabel('关联我的报告').selectOption({ index: 1 })
    await page.getByRole('button', { name: '保存留言', exact: true }).click()
    await page
      .getByText('这是一条虚构的沟通流程测试留言', { exact: true })
      .waitFor()
    assert.equal(
      await page.getByRole('button', { name: '体验模拟医生回复' }).count(),
      0
    )
  })
  await check('科普详情、来源与收藏', async () => {
    await visit('education/basics')
    await page.getByRole('button', { name: '收藏文章', exact: true }).click()
    await page.getByRole('button', { name: '已收藏 · 取消收藏' }).waitFor()
    await page.getByRole('link', { name: /NHS/ }).waitFor()
    await visit('education')
    await page.getByRole('button', { name: /我的收藏/ }).click()
    assert.equal(await page.locator('.pt-education-card').count(), 1)
  })
  await check('消息已读、手机各页面和 320px 最小宽度', async () => {
    await visit('notifications')
    await page.getByRole('button', { name: '全部标记已读' }).click()
    await page
      .getByRole('button', { name: '全部标记已读', disabled: true })
      .waitFor()
    await page.setViewportSize({ width: 390, height: 844 })
    const routes = [
      'workspace',
      'screening',
      'reports',
      'profile',
      'appointments',
      'treatment',
      'followup',
      'messages',
      'education',
      'notifications',
      'account'
    ]
    for (const route of routes) {
      await visit(route)
      assert.equal(
        await page.evaluate(
          () => document.documentElement.scrollWidth > innerWidth
        ),
        false,
        '390px overflow ' + route
      )
    }
    await visit('workspace')
    await shot('patient-home-mobile.png')
    await page.setViewportSize({ width: 320, height: 720 })
    for (const route of routes) {
      await visit(route)
      assert.equal(
        await page.evaluate(
          () => document.documentElement.scrollWidth > innerWidth
        ),
        false,
        '320px overflow ' + route
      )
    }
  })
  await check('退出后深链重定向与跨账号报告不可见', async () => {
    await visit('account')
    await page.getByRole('button', { name: '退出登录', exact: true }).click()
    await page.waitForURL('**/patient/login')
    await page.goto(base + reportPath)
    await page.waitForURL('**/patient/login')
    await page
      .getByRole('button', { name: '康复随访演示', exact: true })
      .click()
    await page.waitForURL('**/patient/workspace')
    await page.goto(base + reportPath)
    await page.getByRole('heading', { name: '报告不存在或无权访问' }).waitFor()
  })
  await check('确诊演示首页、只读治疗、医生随访任务与演示回复', async () => {
    await page.setViewportSize({ width: 1440, height: 1000 })
    await visit('workspace')
    await page.getByText('康复管理 · 虚构样例', { exact: true }).waitFor()
    await visit('treatment')
    await page.getByRole('heading', { name: '医生来源的只读方案' }).waitFor()
    await visit('followup')
    await page.getByRole('button', { name: '填写问卷' }).click()
    await page.getByRole('button', { name: '保存康复记录' }).click()
    await page.getByRole('button', { name: '已完成', exact: true }).waitFor()
    await visit('messages')
    await page.getByRole('button', { name: '体验模拟医生回复' }).click()
    await page.getByText('系统生成的模拟回复', { exact: true }).waitFor()
  })
  await check('原医生端与门户回归', async () => {
    await page.goto(base + '/staff/login?demo=doctor')
    await page.getByRole('button', { name: '登录演示系统' }).click()
    await page.waitForURL('**/doctor/workspace')
    await page.getByRole('heading', { name: /医生/ }).first().waitFor()
    await page.goto(base + '/doctor/patients')
    await page
      .getByRole('heading', { name: /患者中心/ })
      .first()
      .waitFor()
    await page.goto(base + '/doctor/screening')
    await page
      .getByRole('heading', { name: /癌前智能筛查/ })
      .first()
      .waitFor()
    await page.goto(base + '/')
    assert.equal(await page.locator('h1').count(), 1)
  })
  assert.deepEqual(errors, [])
} finally {
  writeFileSync(
    path.join(output, 'browser-results.json'),
    JSON.stringify({ results, errors }, null, 2)
  )
  await browser.close()
}
