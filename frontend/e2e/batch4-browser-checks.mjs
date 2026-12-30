// 第四批浏览器功能检查（任务书 P9 / P10）。
// 运行方式（仓库根目录）：
//   npm run build && npm run preview   （frontend 目录，默认 http://localhost:4173）
//   node frontend/e2e/batch4-browser-checks.mjs
// 需要可解析的 playwright 模块：优先本地依赖，其次 PLAYWRIGHT_MODULE_PATH 指向的目录。
import { createRequire } from 'node:module'
import { mkdirSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

const require = createRequire(import.meta.url)
function loadPlaywright() {
  try {
    return require('playwright')
  } catch {
    const fromEnv = process.env.PLAYWRIGHT_MODULE_PATH
    if (!fromEnv) throw new Error('playwright 不可用：请设置 PLAYWRIGHT_MODULE_PATH')
    return require(path.join(fromEnv, 'index.js'))
  }
}
const { chromium } = loadPlaywright()

const BASE = process.env.BASE_URL ?? 'http://localhost:4173'
const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const shotDir = path.join(repoRoot, 'docs', 'doctor-workspace-batch4-screenshots')
mkdirSync(shotDir, { recursive: true })
// 上传演示使用仓库内公开教育素材，不生成假病灶图。
const uploadFile = path.join(repoRoot, 'frontend', 'public', 'assets', 'mouth-anatomy.png')

const results = []
const pageErrors = []
function check(name, ok, detail = '') {
  results.push({ name, ok: Boolean(ok), detail })
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? ' — ' + detail : ''}`)
}

// 本机只装好了完整版 Chromium（headless shell 下载失败），与第三批同款处理。
const browser = await chromium.launch({ channel: 'chromium' })

async function newPage(width = 1440, height = 900) {
  const context = await browser.newContext({ viewport: { width, height } })
  const page = await context.newPage()
  page.on('pageerror', error => pageErrors.push(error.message))
  return { context, page }
}

async function login(page, role) {
  await page.goto(`${BASE}${role === 'patient' ? '/patient/login' : '/staff/login'}`)
  await page.fill('#account', `demo.${role}`)
  await page.fill('#password', 'demo123')
  await page.click('button[type="submit"]')
  const dest = role === 'patient' ? /\/patient\/confirm-profile$/ : new RegExp(`/${role}/workspace$`)
  await page.waitForURL(dest, { timeout: 10000 })
}

const rowCount = page => page.locator('.dw-sc__table tbody tr').count()
const statValues = page => page.locator('.dw-sc__stat-value').allTextContents()

// ---------- 主流程：医生 ----------
const { context, page } = await newPage()

await login(page, 'doctor')
check('01 医生登录进入工作台', page.url().includes('/doctor/workspace'), page.url())

await page.click('a.dw-nav-link:has-text("癌前智能筛查")')
await page.waitForURL(/\/doctor\/screening$/)
check('02 侧栏进入筛查工作台', page.url().endsWith('/doctor/screening'))

await page.waitForSelector('.dw-sc__stat-value')
const stats = (await statValues(page)).map(value => value.trim())
check('03 统计由演示记录实时计算（6/4/2/6）', stats.join(',') === '6,4,2,6', stats.join(','))

await page.fill('.dw-sc__search input', '甲')
await page.waitForFunction(() => document.querySelectorAll('.dw-sc__table tbody tr').length === 1)
check('04 搜索患者姓名', (await rowCount(page)) === 1)

await page.fill('.dw-sc__search input', 'p125')
await page.waitForFunction(() => document.querySelectorAll('.dw-sc__table tbody tr').length === 1)
const codeHit = await page.textContent('.dw-sc__code')
check('05 搜索患者编号（忽略大小写）', codeHit?.trim() === 'DEMO-S102', codeHit ?? '')

await page.fill('.dw-sc__search input', '')
await page.click('.dw-sc__chips button:has-text("已登记")')
await page.waitForFunction(() => document.querySelectorAll('.dw-sc__table tbody tr').length === 3)
check('06 筛查状态筛选（已登记 3 条）', (await rowCount(page)) === 3)

await page.click('.dw-sc__chips button:has-text("已登记")')
await page.click('.dw-sc__chips button:has-text("未接入")')
await page.waitForFunction(() => document.querySelectorAll('.dw-sc__table tbody tr').length === 6)
check('07 AI 状态筛选（未接入 6 条）', (await rowCount(page)) === 6)

await page.click('.dw-sc__chips button:has-text("未接入")')
await page.click('.dw-sc__chips button:has-text("已审核")')
await page.waitForFunction(() => document.querySelectorAll('.dw-sc__table tbody tr').length === 2)
check('08 医生审核状态筛选（已审核 2 条）', (await rowCount(page)) === 2)

await page.click('button:has-text("清空筛选")')
await page.waitForFunction(() => document.querySelectorAll('.dw-sc__table tbody tr').length === 6)
check('09 清空筛选恢复全部记录', (await rowCount(page)) === 6)

// ---------- 新建筛查记录 ----------
await page.click('a:has-text("新建筛查记录")')
await page.waitForURL(/\/doctor\/screening\/new$/)
await page.click('button:has-text("保存演示筛查记录")')
check('10 必填校验拦截空表单', (await page.locator('.dw-sc__error').count()) >= 2, `errors=${await page.locator('.dw-sc__error').count()}`)

await page.selectOption('.dw-sc__patient-select', 'DEMO-P103')
const echo = await page.textContent('.dw-sc__patient-echo')
check('11 选择患者后回显既有记录数', echo?.includes('1') === true, echo?.trim() ?? '')

await page.setInputFiles('.dw-sc__upload input[type="file"]', uploadFile)
await page.waitForSelector('.dw-sc__thumb img')
check('12 上传本地图片并生成预览', (await page.locator('.dw-sc__thumb img').count()) === 1)

await page.fill('label:has-text("采集时间") input', '2026-11-08T09:00')
await page.click('button:has-text("保存演示筛查记录")')
await page.click('button:has-text("确认保存")')
await page.waitForSelector('.dw-sc__success')
const successText = await page.textContent('.dw-sc__success-line')
check('13 保存成功并生成演示编号 DEMO-S107', successText?.includes('DEMO-S107') === true, successText?.trim() ?? '')

await page.click('a:has-text("返回工作台")')
await page.waitForURL(/\/doctor\/screening$/)
await page.fill('.dw-sc__search input', 'DEMO-S107')
await page.waitForFunction(() => document.querySelectorAll('.dw-sc__table tbody tr').length === 1)
check('14 新记录立即进入列表', (await rowCount(page)) === 1)

// ---------- 详情五区域 ----------
await page.click('.dw-sc__table tbody tr >> text=查看详情')
await page.waitForURL(/\/doctor\/screening\/DEMO-S107$/)
const regionTitles = await page.locator('.dw-sc__region-title').allTextContents()
check('15 五个业务区域标题齐全', regionTitles.length === 5, regionTitles.join('|'))

const scaleBefore = await page.evaluate(() => document.querySelector('.dw-sc__viewer-img')?.style.transform ?? '')
await page.click('.dw-sc__viewer-zoom-in')
const scaleAfter = await page.evaluate(() => document.querySelector('.dw-sc__viewer-img')?.style.transform ?? '')
check('16 影像查看器可放大', scaleBefore !== scaleAfter && scaleAfter.includes('scale'), `${scaleBefore} -> ${scaleAfter}`)

await page.fill('.dw-sc__review-note', '演示审核意见：资料完整。')
await page.click('button:has-text("保存演示审核记录")')
await page.waitForSelector('.dw-sc__review-done')
const reviewDone = await page.textContent('.dw-sc__review-done')
check('17 保存演示审核备注并显示已保存', reviewDone?.includes('演示审核记录已保存') === true, reviewDone?.trim() ?? '')
check('18 审核操作日志记录一条', (await page.locator('.dw-sc__review-log li').count()) === 1)

const aiText = await page.textContent('#dw-sc-region-02')
check('19 AI 区域仍为未接入且无预测框', aiText?.includes('AI 模型服务尚未接入') === true && (await page.locator('.dw-sc__ai-box').count()) === 0)

const trackingText = await page.textContent('#dw-sc-region-03')
check('20 动态追踪显示未测量口径', trackingText?.includes('未测量病灶变化，须由医生核实') === true && trackingText?.includes('尚未建立有效病灶关联') === true)

const triageText = await page.textContent('#dw-sc-region-04')
check('21 多模态分诊为未接入占位', triageText?.includes('多模态辅助分诊服务尚未接入') === true)

await page.goto(`${BASE}/doctor/screening/DEMO-S999`)
await page.waitForLoadState('networkidle')
check('22 未知记录 ID 显示空状态', (await page.isVisible('text=未找到该筛查记录')) === true)

// ---------- 回归 ----------
await page.goto(`${BASE}/doctor/patients`)
await page.waitForLoadState('networkidle')
const patientTotal = (await page.textContent('.dw-pc__stat-value'))?.trim()
check('23 第三批患者中心回归（总数 12）', patientTotal === '12', patientTotal ?? '')

await page.goto(`${BASE}/doctor/workspace`)
await page.waitForLoadState('networkidle')
check('24 第二批首页回归：14 条待办', (await page.locator('.dw-home__task').count()) === 14)

// ---------- 响应式截图与溢出检查 ----------
for (const width of [1440, 1024, 768, 390]) {
  await page.setViewportSize({ width, height: 900 })
  await page.goto(`${BASE}/doctor/screening`)
  await page.waitForLoadState('networkidle')
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  check(`25 筛查工作台 ${width}px 无横向溢出`, overflow <= 0, `overflow=${overflow}`)
  await page.screenshot({ path: path.join(shotDir, `screening-${width}.png`), fullPage: true })
  await page.goto(`${BASE}/doctor/screening/DEMO-S101`)
  await page.waitForLoadState('networkidle')
  const detailOverflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  check(`26 筛查详情 ${width}px 无横向溢出`, detailOverflow <= 0, `overflow=${detailOverflow}`)
  await page.screenshot({ path: path.join(shotDir, `screening-record-${width}.png`), fullPage: true })

  await page.goto(`${BASE}/doctor/screening/new`)
  await page.waitForSelector('.dw-sc__form')
  const createMetrics = await page.evaluate(() => {
    const root = document.documentElement
    const visible = selector => {
      const element = document.querySelector(selector)
      if (!element) return false
      const rect = element.getBoundingClientRect()
      return rect.width > 0 && rect.height > 0 && getComputedStyle(element).display !== 'none'
    }
    const saveButton = Array.from(document.querySelectorAll('button'))
      .find(button => button.textContent?.includes('保存演示筛查记录'))
    const saveVisible = Boolean(saveButton && saveButton.getBoundingClientRect().width > 0)
    const previousScrollBehavior = root.style.scrollBehavior
    root.style.scrollBehavior = 'auto'
    const initialScrollY = window.scrollY
    window.scrollTo(0, root.scrollHeight)
    const didScroll = window.scrollY > 0
    window.scrollTo(0, initialScrollY)
    root.style.scrollBehavior = previousScrollBehavior
    return {
      overflow: root.scrollWidth - root.clientWidth,
      formVisible: visible('.dw-sc__form'),
      uploadVisible: visible('.dw-sc__upload'),
      uploadInputVisible: visible('.dw-sc__upload input[type="file"]'),
      saveVisible,
      canScroll: root.scrollHeight <= root.clientHeight || didScroll
    }
  })
  check(
    `27 新建筛查 ${width}px 无横向溢出且表单可操作`,
    createMetrics.overflow <= 0 &&
      createMetrics.formVisible &&
      createMetrics.uploadVisible &&
      createMetrics.uploadInputVisible &&
      createMetrics.saveVisible &&
      createMetrics.canScroll,
    `overflow=${createMetrics.overflow}; form=${createMetrics.formVisible}; upload=${createMetrics.uploadVisible}; uploadInput=${createMetrics.uploadInputVisible}; save=${createMetrics.saveVisible}; scroll=${createMetrics.canScroll}`
  )
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({ path: path.join(shotDir, `screening-new-${width}.png`), fullPage: true })
}
await page.setViewportSize({ width: 1440, height: 900 })
await page.goto(`${BASE}/doctor/screening/DEMO-S101`)
await page.waitForLoadState('networkidle')
await page.locator('#dw-sc-region-01').scrollIntoViewIfNeeded()
await page.screenshot({ path: path.join(shotDir, 'screening-viewer-1440.png') })
await page.locator('#dw-sc-region-05').scrollIntoViewIfNeeded()
await page.screenshot({ path: path.join(shotDir, 'screening-review-1440.png') })
await context.close()

// ---------- 角色保护 ----------
const imaging = await newPage()
await login(imaging.page, 'imaging')
await imaging.page.goto(`${BASE}/doctor/screening`)
await imaging.page.waitForLoadState('networkidle')
check('28 影像人员不能访问筛查工作台', (await imaging.page.isVisible('text=当前演示身份无权访问此工作区')) === true)
await imaging.context.close()

const patient = await newPage()
await login(patient.page, 'patient')
await patient.page.check('.profile-check input')
await patient.page.click('.onboarding-card button.button')
await patient.page.waitForLoadState('networkidle')
await patient.page.goto(`${BASE}/doctor/screening`)
await patient.page.waitForLoadState('networkidle')
check('29 患者角色不能访问筛查工作台', (await patient.page.isVisible('text=当前演示身份无权访问此工作区')) === true)
await patient.context.close()

const guest = await newPage()
await guest.page.goto(`${BASE}/doctor/screening`)
await guest.page.waitForLoadState('networkidle')
check('30 未登录访问筛查工作台回登录页', guest.page.url().includes('/staff/login'), guest.page.url())
await guest.context.close()

check('31 全流程无页面脚本错误', pageErrors.length === 0, pageErrors.slice(0, 3).join(' | '))

await browser.close()

writeFileSync(path.join(repoRoot, 'docs', 'doctor-workspace-batch4-browser-results.json'), JSON.stringify({ results, pageErrors }, null, 2) + '\n')
const failed = results.filter(item => !item.ok)
console.log(`\n${results.length - failed.length}/${results.length} 通过`)
process.exit(failed.length === 0 ? 0 : 1)
