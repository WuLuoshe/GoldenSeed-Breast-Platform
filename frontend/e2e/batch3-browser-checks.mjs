// 第三批浏览器功能检查（任务书 14.2 / 14.3 / 14.4）。
// 运行方式（仓库根目录）：
//   npm run build && npm run preview   （frontend 目录，默认 http://localhost:4173）
//   node frontend/e2e/batch3-browser-checks.mjs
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
const shotDir = path.join(repoRoot, 'docs', 'doctor-workspace-batch3-screenshots')
mkdirSync(shotDir, { recursive: true })

const results = []
const pageErrors = []
function check(name, ok, detail = '') {
  results.push({ name, ok: Boolean(ok), detail })
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? ' — ' + detail : ''}`)
}

// 本机只装好了完整版 Chromium（headless shell 下载失败），
// 用 channel: 'chromium' 走新 headless 模式，避免依赖 headless shell。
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
  // 模拟登录有 480ms 延迟，需等待真实路由跳转完成再断言。
  const dest = role === 'patient' ? /\/patient\/confirm-profile$/ : new RegExp(`/${role}/workspace$`)
  await page.waitForURL(dest, { timeout: 10000 })
}

const rowCount = page => page.locator('.dw-pc__table tbody tr').count()

// ---------- 主流程：医生 ----------
const { context, page } = await newPage()

await login(page, 'doctor')
check('01 医生登录进入工作台', page.url().includes('/doctor/workspace'), page.url())

await page.click('a.dw-nav-link:has-text("患者中心")')
await page.waitForURL(/\/doctor\/patients$/)
const total = (await page.textContent('.dw-pc__stat-value'))?.trim()
check('02 侧边栏进入患者中心且统计为 12', total === '12', `总数=${total}`)

await page.fill('.dw-pc__search input', '甲')
await page.waitForFunction(() => document.querySelectorAll('.dw-pc__table tbody tr').length === 1)
check('03 搜索患者姓名', (await rowCount(page)) === 1)

await page.fill('.dw-pc__search input', 'p118')
await page.waitForFunction(() => document.querySelectorAll('.dw-pc__table tbody tr').length === 1)
const codeHit = await page.textContent('.dw-pc__code')
check('04 搜索患者编号（忽略大小写）', codeHit?.trim() === 'DEMO-P118', codeHit ?? '')

await page.fill('.dw-pc__search input', '')
await page.click('.dw-pc__chips button:has-text("癌前智能筛查")')
await page.click('.dw-pc__chips button:has-text("癌后康复管理")')
await page.waitForFunction(() => document.querySelectorAll('.dw-pc__table tbody tr').length === 8)
check('05 业务阶段多选（第一页满 8 条，共 9 条）', (await page.textContent('.dw-pc__result'))?.includes('9 位患者'), await page.textContent('.dw-pc__result') ?? '')

await page.click('.dw-pc__chips button:has-text("在管")')
await page.waitForFunction(() => document.querySelectorAll('.dw-pc__table tbody tr').length === 6)
check('06 阶段 + 管理状态组合筛选', (await rowCount(page)) === 6)

await page.click('.dw-pc__advanced-toggle')
await page.fill('.dw-pc__advanced-grid input[type="number"] >> nth=0', '60')
await page.click('button:has-text("应用筛选")')
await page.waitForFunction(() => document.querySelectorAll('.dw-pc__table tbody tr').length === 2)
check('07 高级筛选（最小年龄 60）组合生效', (await rowCount(page)) === 2)

await page.click('button:has-text("清空筛选")')
await page.waitForFunction(() => document.querySelectorAll('.dw-pc__table tbody tr').length === 8)
const boxes = page.locator('.dw-pc__table tbody tr input[type="checkbox"]')
await boxes.nth(0).check()
await boxes.nth(1).check()
check('08 批量选择两位患者', (await page.textContent('.dw-pc__bulk-count'))?.includes('2') === true)

await page.selectOption('.dw-pc__bulk select >> nth=0', '演示医生 丁')
await page.click('button:has-text("批量分配医生")')
const firstDoctors = await page.locator('.dw-pc__table tbody tr td:nth-child(6)').allTextContents()
check('09 批量分配负责医生', firstDoctors[0]?.trim() === '演示医生 丁' && firstDoctors[1]?.trim() === '演示医生 丁', firstDoctors.slice(0, 2).join('|'))

await page.selectOption('.dw-pc__bulk select >> nth=1', 'contact-pending')
await page.click('button:has-text("调整管理状态")')
await page.waitForFunction(() => document.querySelector('.dw-pc__status--contact-pending') !== null)
const pendingStat = (await page.textContent('.dw-pc__stat >> nth=2'))?.replace(/\s/g, '')
check('10 批量调整管理状态且统计同步', pendingStat?.includes('5') === true, pendingStat ?? '')

await page.click('button:has-text("取消选择")')
await boxes.nth(0).check()
await page.selectOption('.dw-pc__bulk select >> nth=1', 'archived')
await page.click('button:has-text("调整管理状态")')
const confirmVisible = await page.isVisible('.dw-pc__bulk-confirm')
await page.click('button:has-text("确认归档")')
await page.waitForFunction(() => document.querySelector('.dw-pc__status--archived') !== null)
check('11 归档需二次确认', confirmVisible)

await page.click('a:has-text("新增患者")')
await page.waitForURL(/\/doctor\/patients\/new$/)
await page.click('button:has-text("保存并建档")')
check('12 必填校验拦截空表单', (await page.locator('.dw-pc__error').count()) === 3)
await page.fill('label:has-text("患者姓名") input', '演示患者 新')
await page.fill('label:has-text("年龄") input', '44')
await page.selectOption('label:has-text("性别") select', '女')
await page.click('button:has-text("保存并建档")')
await page.click('button:has-text("确认创建")')
await page.waitForSelector('.dw-pc__success')
const successText = await page.textContent('.dw-pc__success-line')
check('13 新增患者成功并生成编号', successText?.includes('DEMO-P141') === true, successText?.trim() ?? '')

await page.click('a:has-text("返回患者中心")')
await page.fill('.dw-pc__search input', '演示患者 新')
await page.waitForFunction(() => document.querySelectorAll('.dw-pc__table tbody tr').length === 1)
check('14 新患者可在目录中搜索到', (await rowCount(page)) === 1)

await page.click('.dw-pc__table tbody tr >> text=查看档案')
await page.waitForURL(/\/doctor\/patients\/DEMO-P141$/)
check('15 点击患者进入独立档案', page.url().endsWith('/doctor/patients/DEMO-P141'))

for (const label of ['全周期时间轴', '癌前智能筛查', '癌中辅助诊疗', '癌后康复随访', '基本资料', '档案概览']) {
  await page.click(`.dw-pc__tab:has-text("${label}")`)
}
check('16 六个档案标签均可切换', (await page.getAttribute('.dw-pc__tab:has-text("档案概览")', 'aria-selected')) === 'true')

await page.goto(`${BASE}/doctor/patients/DEMO-P112`)
await page.click('.dw-pc__tab:has-text("全周期时间轴")')
const times = await page.locator('.dw-pc__timeline-meta span:first-child').allTextContents()
const sortedDesc = times.every((value, index) => index === 0 || times[index - 1] >= value)
check('17 时间轴按实际发生时间倒序', times.length === 4 && sortedDesc, times.join(' > '))

// 上一步 goto 会刷新页面、内存 store 重置，因此这里用种子患者验证 SPA 内的去重与置顶：
// 访问 P103 → 再从最近访问面板重访 P103 → 列表仍为两条且 P103 置顶、P112 其次。
await page.click('.dw-pc__summary-foot a:has-text("返回患者中心")')
await page.waitForURL(/\/doctor\/patients$/)
await page.click('.dw-pc__table tbody tr:nth-child(1) >> text=查看档案')
await page.waitForURL(/\/doctor\/patients\/DEMO-P103$/)
await page.click('.dw-pc__summary-foot a:has-text("返回患者中心")')
await page.click('.dw-pc__recent-item a >> nth=0')
await page.waitForURL(/\/doctor\/patients\/DEMO-P103$/)
await page.click('.dw-pc__summary-foot a:has-text("返回患者中心")')
await page.waitForFunction(() => document.querySelectorAll('.dw-pc__recent-item').length === 2)
const recent = await page.locator('.dw-pc__recent-item').allTextContents()
check('18 最近访问去重且新访问置顶', recent.length === 2 && recent[0]?.includes('DEMO-P103') === true && recent[1]?.includes('DEMO-P112') === true, recent.map(text => text.slice(0, 18)).join(' | '))

await page.goto(`${BASE}/doctor/patients/DEMO-P999`)
check('19 不存在的患者 ID 显示空状态', (await page.isVisible('text=未找到该患者档案')) === true)

await page.goto(`${BASE}/doctor/workspace`)
await page.waitForLoadState('networkidle')
check('20 第二批首页回归：14 条待办', (await page.locator('.dw-home__task').count()) === 14)

// ---------- 响应式截图与溢出检查 ----------
for (const width of [1440, 1024, 768, 390]) {
  await page.setViewportSize({ width, height: 900 })
  await page.goto(`${BASE}/doctor/patients`)
  await page.waitForLoadState('networkidle')
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  check(`21 患者中心 ${width}px 无横向溢出`, overflow <= 0, `overflow=${overflow}`)
  await page.screenshot({ path: path.join(shotDir, `patients-${width}.png`), fullPage: true })
  await page.goto(`${BASE}/doctor/patients/DEMO-P112`)
  await page.waitForLoadState('networkidle')
  const recordOverflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  check(`22 患者档案 ${width}px 无横向溢出`, recordOverflow <= 0, `overflow=${recordOverflow}`)
  await page.screenshot({ path: path.join(shotDir, `record-${width}.png`), fullPage: true })
}
await page.setViewportSize({ width: 1440, height: 900 })
await page.goto(`${BASE}/doctor/patients/new`)
await page.screenshot({ path: path.join(shotDir, 'new-patient-1440.png'), fullPage: true })
await context.close()

// ---------- 角色保护 ----------
const imaging = await newPage()
await login(imaging.page, 'imaging')
await imaging.page.goto(`${BASE}/doctor/patients`)
await imaging.page.waitForLoadState('networkidle')
check('23 影像人员不能访问患者中心', (await imaging.page.isVisible('text=当前演示身份无权访问此工作区')) === true)
await imaging.context.close()

const patient = await newPage()
await login(patient.page, 'patient')
await patient.page.check('.profile-check input')
await patient.page.click('.onboarding-card button.button')
await patient.page.waitForLoadState('networkidle')
await patient.page.goto(`${BASE}/doctor/patients`)
await patient.page.waitForLoadState('networkidle')
check('24 患者角色不能访问患者中心', (await patient.page.isVisible('text=当前演示身份无权访问此工作区')) === true)
await patient.context.close()

const guest = await newPage()
await guest.page.goto(`${BASE}/doctor/patients`)
await guest.page.waitForLoadState('networkidle')
check('25 未登录访问患者中心回登录页', guest.page.url().includes('/staff/login'), guest.page.url())
await guest.context.close()

check('26 全流程无页面脚本错误', pageErrors.length === 0, pageErrors.slice(0, 3).join(' | '))

await browser.close()

writeFileSync(path.join(repoRoot, 'docs', 'doctor-workspace-batch3-browser-results.json'), JSON.stringify({ results, pageErrors }, null, 2))
const failed = results.filter(item => !item.ok)
console.log(`\n${results.length - failed.length}/${results.length} 通过`)
process.exit(failed.length === 0 ? 0 : 1)
