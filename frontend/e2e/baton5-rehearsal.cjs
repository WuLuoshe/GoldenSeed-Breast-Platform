// node e2e/baton5-rehearsal.cjs (set PLAYWRIGHT_MODULE_PATH if Playwright is external).
// Requires Edge, the backend and GenBio virtual environments, and the public sample library.
const assert = require('node:assert/strict')
const { execFileSync, spawn } = require('node:child_process')
const { randomBytes, randomUUID } = require('node:crypto')
const { once } = require('node:events')
const fs = require('node:fs')
const net = require('node:net')
const os = require('node:os')
const path = require('node:path')
const { setTimeout: delay } = require('node:timers/promises')
const { chromium } = require(process.env.PLAYWRIGHT_MODULE_PATH || 'playwright')

const frontend = path.resolve(__dirname, '..')
const backend = path.resolve(frontend, '../backend')
const python = path.join(backend, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
const host = '127.0.0.1'
const base = 'http://' + host + ':5173'
const ports = [8000, 5173, 8765]
const run = randomUUID().slice(0, 8)
const errors = { pageerror: [], console: [], http: [] }
const scanned = new Set()
const button = (scope, name) => scope.getByRole('button', { name, exact: true })
const heading = (page, name) => page.getByRole('heading', { name, exact: true })
const panel = (page, name) => page.locator('section.pt-panel').filter({ has: heading(page, name) })

async function checkPorts() {
  for (const port of ports) {
    const probe = net.createServer()
    probe.listen(port, host)
    await once(probe, 'listening')
    await new Promise(resolve => probe.close(resolve))
  }
}

async function waitForServer(child, url) {
  for (let attempt = 0; attempt < 120; attempt++) {
    assert.equal(child.exitCode, null, url + ' server exited: ' + child.exitCode)
    const response = await fetch(url, { signal: AbortSignal.timeout(1000) }).catch(() => null)
    if (response?.ok) {
      if (url.endsWith('/health')) assert.equal((await response.json()).status, 'ok')
      else await response.text()
      return
    }
    await delay(500)
  }
  throw new Error('Server did not start: ' + url)
}

async function isolatedRun() {
  await checkPorts()
  const tempRoot = fs.realpathSync(os.tmpdir())
  const runtime = fs.mkdtempSync(path.join(tempRoot, 'breast-baton5-'))
  const db = 'sqlite+aiosqlite:///' + path.join(runtime, 'breastcare.db').replaceAll('\\', '/')
  const datasets = process.env.DATASETS_PUBLIC_DIR || path.resolve(backend, '../../datasets-public')
  const env = {
    ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1',
    RUNTIME_DIR: runtime, DATABASE_URL: db, MIGRATION_DATABASE_URL: db,
    STORAGE_BACKEND: 'filesystem', LOCAL_WORKFLOW_DEMO: '1', INFERENCE_PROVIDER: 'local_stub',
    DATASETS_PUBLIC_DIR: datasets, WSI_DATA_DIR: process.env.WSI_DATA_DIR || datasets,
    GENBIO_HE_AUTOSTART: '1', GENBIO_HE_URL: 'http://' + host + ':8765'
  }
  for (const key of ['SCREENER_PASSWORD', 'SCREENER2_PASSWORD', 'CLINICIAN_PASSWORD',
    'ADMIN_PASSWORD', 'JWT_SECRET', 'OBJECT_MAP_KEY']) env[key] = randomBytes(32).toString('hex')

  let api, vite, browser
  const stop = () => {
    if (vite && vite.exitCode === null) vite.kill()
    // scripts.local watches EOF and shuts down the API, worker and GenBio together.
    if (api && !api.stdin.writableEnded) api.stdin.end()
  }
  process.once('SIGINT', stop)
  process.once('SIGTERM', stop)
  try {
    api = spawn(python, ['-m', 'scripts.local', '--watch-parent'], {
      cwd: backend, env, windowsHide: true, stdio: ['pipe', 'inherit', 'inherit']
    })
    await waitForServer(api, 'http://' + host + ':8000/health')

    // Keep the two demo login identities. Both start at stage 1 in this database only.
    const source = JSON.parse(fs.readFileSync(path.join(backend, '../docs/demo-cases-breast-v1.json'), 'utf8'))
    const pending = source.cases.find(c => c.breast_profile.lesion_nature === 'pending').breast_profile
    const cases = source.cases.filter(c => ['benign', 'malignant'].includes(c.breast_profile.lesion_nature))
    assert.equal(cases.length, 2)
    for (const c of cases) c.breast_profile = { ...pending, clinical_summary: '【虚构】待医生分流' }
    const fixture = path.join(runtime, 'pending.json')
    fs.writeFileSync(fixture, JSON.stringify({ cases }))
    execFileSync(python, ['-m', 'scripts.seed_breast_demo', '--cases', fixture], {
      cwd: backend, env, windowsHide: true, timeout: 60000
    })
    assert.ok(fs.statSync(path.join(runtime, 'breastcare.db')).size > 0)
    vite = spawn(process.execPath, ['node_modules/vite/bin/vite.js', '--host', host, '--port', '5173', '--strictPort'], {
      cwd: frontend, env: { ...process.env, VITE_DEMO_FALLBACK: 'false' }, windowsHide: true, stdio: 'inherit'
    })
    await waitForServer(vite, base)
    browser = await chromium.launch({ channel: 'msedge', headless: true })
    console.log('Edge', browser.version(), 'isolated SQLite, VITE_DEMO_FALLBACK=false')
    await rehearse(browser)
  } finally {
    process.off('SIGINT', stop)
    process.off('SIGTERM', stop)
    const closed = [api, vite].filter(p => p && p.exitCode === null && !p.signalCode).map(p => once(p, 'exit'))
    stop()
    await Promise.all([browser?.close(), ...closed])
    if (path.dirname(fs.realpathSync(runtime)) === tempRoot && path.basename(runtime).startsWith('breast-baton5-'))
      fs.rmSync(runtime, { recursive: true, maxRetries: 4 })
    await checkPorts()
    console.log('PASS released ports', ports.join(', '))
  }
}

async function scan(page, ready) {
  await ready.waitFor()
  const route = new URL(page.url()).pathname
  const text = await page.locator('body').innerText()
  assert.ok(text.trim(), 'Empty page ' + route)
  assert.doesNotMatch(text, /口腔|牙龈|舌头|槟榔|黏膜|mouth-anatomy/i, route)
  scanned.add(route.replace(/\/patient\/[0-9a-f-]{36}\//, '/patient/:pid/'))
}

async function visit(page, route, title) {
  await page.goto(base + route)
  const scope = route.endsWith('/timeline') ? page.locator('[data-directory="timeline"] section.pt-panel') : page
  await scan(page, heading(scope, title))
  assert.equal(new URL(page.url()).pathname, route)
}

async function submit(page, endpoint, control, method = 'POST', status = 200) {
  const [response] = await Promise.all([
    page.waitForResponse(r => r.request().method() === method && new URL(r.url()).pathname === endpoint),
    control.click()
  ])
  assert.equal(response.status(), status, method + ' ' + endpoint + ' HTTP ' + response.status())
  return response.json()
}

async function login(browser, nature) {
  const patient = Boolean(nature)
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } })
  const page = await context.newPage()
  page.setDefaultTimeout(25000)
  page.on('pageerror', e => errors.pageerror.push(e.message))
  page.on('console', msg => { if (msg.type() === 'error') errors.console.push(msg.text()) })
  page.on('response', r => { if (r.status() >= 400) errors.http.push([r.status(), r.url()]) })
  if (!patient && !scanned.has('/')) {
    await page.goto(base)
    await scan(page, page.locator('h1').filter({ hasText: '乳腺肿瘤' }))
  }
  await page.goto(base + (patient ? '/patient/login' : '/staff/login'))
  if (patient) await page.getByLabel('演示病例').selectOption(nature)
  const label = patient ? '患者工作台演示' : '医生工作台演示'
  const entry = button(page, label)
  await scan(page, entry)
  const session = await submit(page, '/v1/demo-session', entry)
  assert.equal(session.role, patient ? 'patient' : 'clinician')
  assert.ok(session.demo && session.access_token && !session.localDemo && !session.access_token.startsWith('demo-fallback-'))
  await page.waitForURL(base + (patient ? '/patient/workspace' : '/doctor/workspace'))
  await scan(page, page.locator('[data-directory="workspace"]'))
  async function get(url) {
    const response = await page.request.get(base + url, { headers: { Authorization: 'Bearer ' + session.access_token } })
    assert.equal(response.status(), 200, url + ' HTTP ' + response.status())
    return response.json()
  }
  return { page, context, pid: session.patient_id, get }
}

async function checkServices({ get }) {
  const pcr = await get('/v1/breast-pcr/status')
  assert.equal(pcr.compare_ready, true)
  assert.equal(pcr.metrics, null)
  const dataset = await get('/v1/breast-triage/dataset-status')
  assert.equal(dataset.source, 'public')
  for (const key of ['cbis', 'cmmd']) {
    assert.equal(dataset[key + '_available'], true)
    assert.ok(dataset[key + '_entries'] > 0)
  }
  // The GenBio service checks its files at startup. Health alone does not run inference.
  let ai = await get('/v1/wsi/ai/health')
  for (let i = 0; ai.status === 'unavailable' && i < 60; i++) {
    await delay(1000)
    ai = await get('/v1/wsi/ai/health')
  }
  assert.equal(ai.status, 'ok', JSON.stringify(ai))
  assert.ok(ai.available && ai.model_version)
  console.log('PASS authenticated status endpoints', JSON.stringify({ ai, pcr, dataset }))
}

async function triage(doctor, route) {
  const { page, get } = doctor
  const { benign, pid, profile, root, nature, summary, birads } = route
  await visit(page, root + 'profile', 'AI 良恶性分流辅助提示')
  const before = await get(profile)
  assert.equal(before.lesion_nature, 'pending')
  assert.equal(before.management_stage, 'stage1_assessment')
  const prompt = panel(page, 'AI 良恶性分流辅助提示')
  const decision = panel(page, '诊断分流操作台 · 医生复核')
  const lesion = benign
    ? { shape: 'oval', margin: 'circumscribed', calcification: 'none', birads }
    : { shape: 'irregular', margin: 'spiculated', calcification: 'pleomorphic', birads }
  for (const [name, value] of Object.entries(lesion))
    await prompt.locator('select[name=' + name + ']').selectOption(value)
  const endpoint = '/v1/patients/' + pid + '/breast-triage'
  const [request, hint] = await Promise.all([
    page.waitForRequest(r => r.method() === 'POST' && r.url().endsWith(endpoint)),
    submit(page, endpoint, button(prompt, '获取辅助提示'))
  ])
  assert.deepEqual(request.postDataJSON(), { lesion, receptors: {} })
  assert.equal(hint.patient_id, pid)
  assert.equal(hint.simulated, true)
  assert.equal(hint.review_required, true)
  assert.equal(hint.suggestion, benign ? 'benign' : 'suspicious')
  await scan(page, prompt.getByText(hint.disclaimer))
  await button(prompt, '将建议填入分流选项').click()
  assert.equal(await decision.locator('input:checked').inputValue(), benign ? 'BENIGN' : 'PENDING')
  assert.deepEqual(await get(profile), before, 'Hint must not change the signed profile')
  await decision.locator('input[value=' + nature.toUpperCase() + ']').check()
  await decision.locator('select[name=birads]').selectOption(birads)
  await decision.getByLabel('分流说明').fill(summary)
  const confirmed = await submit(page, profile, button(decision, '确认分流'), 'PUT')
  assert.equal(confirmed.lesion_nature, nature)
  assert.equal(confirmed.management_stage, 'stage2_' + nature)
  assert.equal(confirmed.birads, birads)
  await page.waitForURL(base + root + 'stage2')
  await scan(page, heading(page, benign ? '良性建档视图' : '恶性建档视图'))
  console.log('PASS', nature, 'pending, simulated hint', hint.suggestion, 'read-only until clinician confirmation')
}

async function viewSlide(page, root, box) {
  await visit(page, root + 'viewer', '病理切片工作台')
  await page.locator('.wsi-overlay').waitFor({ state: 'attached' })
  assert.match(await page.locator('.wsi-reader-info').innerText(), /normal_108/)
  if (box) await page.locator('.wsi-marks li').filter({ hasText: box.x + ', ' + box.y }).waitFor()
  await scan(page, button(page, '框选'))
}

async function annotate(doctor, route) {
  const { page, get } = doctor
  const levels = new Set()
  const onTile = response => {
    const match = response.url().match(/\/tiles\/(\d+)\/\d+_\d+\.jpg$/)
    if (match && response.ok() && response.headers()['content-type'] === 'image/jpeg') levels.add(Number(match[1]))
  }
  page.on('response', onTile)
  await viewSlide(page, route.root)
  const zoom = page.getByLabel('相对全览缩放')
  await zoom.filter({ hasText: '1.0×' }).waitFor()
  for (const magnification of ['2.0×', '4.0×']) {
    await button(page, '放大').click()
    await zoom.filter({ hasText: magnification }).waitFor()
  }
  await button(page, '框选').click()
  const overlay = page.locator('.wsi-draw-area')
  await overlay.scrollIntoViewIfNeeded()
  const { x, y, width, height } = await overlay.boundingBox()
  await page.mouse.move(x + width * 0.4, y + height * 0.35)
  await page.mouse.down()
  await page.mouse.move(x + width * 0.6, y + height * 0.55, { steps: 8 })
  await page.mouse.up()
  const slide = await page.locator('.wsi-library select').inputValue()
  const marks = '/v1/wsi/patients/' + route.pid + '/slides/CAMELYON/' + slide + '/marks'
  const box = await submit(page, marks, button(page, '保存框选'))
  assert.ok(box.width > 0 && box.height > 0 && box.can_delete)
  await scan(page, page.getByText('标注已保存。', { exact: true }))
  assert.ok(levels.size >= 2, 'Expected JPEG tiles at multiple levels')
  assert.doesNotMatch(await page.locator('.wsi-page').innerText(), /部分图像加载失败/)
  page.off('response', onTile)
  await page.reload()
  await scan(page, page.locator('.wsi-marks li').filter({ hasText: box.x + ', ' + box.y }))
  assert.deepEqual(await get(marks), [box])
  console.log('PASS normal_108 manual mark persisted after reload, 1x/2x/4x, JPEG levels', [...levels])
  return box
}

async function reportAndComparison(doctor, route) {
  const { page, get } = doctor
  const { root, profile, pid } = route
  await visit(page, root + 'ocr', '报告文字提取')
  const before = await get(profile)
  await page.getByLabel('病理报告文字').fill('ER：阳性 90%，PR：阳性 70%，HER2：1+，Ki-67：10%，分子分型：Luminal A')
  const report = await submit(page, '/v1/workflow/report-fields', button(page, '提取文字字段'))
  assert.equal(report.er_percent_raw, '90%')
  assert.equal(report.ki67_raw, '10%')
  await scan(page, page.locator('.ocr-field-list').getByText('阳性 90%'))
  assert.deepEqual(await get(profile), before, 'OCR text preview must not save the profile')
  const write = button(page, '核对并写入临床档案')
  page.once('dialog', dialog => dialog.dismiss())
  await write.click()
  assert.deepEqual(await get(profile), before, 'Cancelled confirmation must not save the profile')
  let confirmation
  page.once('dialog', async dialog => {
    confirmation = dialog.message()
    await dialog.accept()
  })
  const saved = await submit(page, profile, write, 'PUT')
  assert.ok(confirmation.includes(pid) && confirmation.includes('er_percent = 90'))
  const fields = { er_status: 'positive', er_percent: 90, pr_status: 'positive', pr_percent: 70,
    her2_status: '1+', ki67_percent: 10, molecular_subtype: report.report_molecular_subtype }
  assert.ok(fields.molecular_subtype)
  for (const [key, value] of Object.entries(fields)) assert.equal(saved[key], value, key)
  await scan(page, page.locator('.ocr-workspace').getByText(/核对字段已写入临床档案/))
  await visit(page, root + 'stage2', '恶性建档视图')
  const compare = panel(page, '新辅助治疗报告前后字段对比')
  assert.equal(await compare.getByLabel('基线 · ER（%）').inputValue(), '90')
  await compare.getByLabel('术后 / 复查 · ER（%）').fill('60%')
  await compare.getByLabel('术后 / 复查 · Ki-67（%）').fill('<10%')
  await compare.getByLabel('术后 ypT').fill('ypT1')
  const comparison = await submit(page, '/v1/patients/' + pid + '/pcr-compare', button(compare, '对比报告字段'))
  assert.equal(comparison.patient_id, pid)
  assert.equal(comparison.rows.find(r => r.field === 'er_percent').change, '减少')
  assert.equal(comparison.rows.find(r => r.field === 'ki67_percent').change, '含限定符，待核对')
  assert.equal(comparison.post_only.find(r => r.field === 'ypT').post, 'ypT1')
  await scan(page, compare.getByRole('cell', { name: 'ypT1', exact: true }))
  assert.deepEqual(await get(profile), saved, 'Comparison must not modify the reviewed profile')
  console.log('PASS OCR pasted text, cancel, confirm and persist; read-only pCR comparison with qualified value')
  return fields
}

async function followup(doctor, patient, route) {
  const { page } = doctor
  const { nature, benign, profile, root, events, summary, birads } = route
  const treatment = '【虚构】' + (benign ? '良性定期观察' : '恶性诊疗记录') + run
  const form = benign ? page : panel(page, '恶性肿瘤诊疗方案')
  await form.getByLabel(benign ? '观察记录' : '补充说明', { exact: true }).fill(treatment)
  const record = await submit(page, events, button(form, benign ? '保存观察记录' : '保存记录'), 'POST', 201)
  assert.equal(record.kind, 'treatment')
  await scan(page, page.getByText(treatment, { exact: true }))
  const advanced = await submit(page, profile, button(page, '转入第三阶段随访'), 'PUT')
  assert.equal(advanced.management_stage, 'stage3_followup')
  assert.equal(advanced.clinical_summary, summary)
  assert.equal(advanced.birads, birads)
  await page.waitForURL(base + root + 'stage3')
  await scan(page, heading(page, '随访与康复'))
  const title = benign ? '每半年复查一次乳腺超声' : '每月症状自查并反馈'
  await page.getByLabel(title).check()
  await page.getByLabel('首次执行日期').fill(new Date(Date.now() + 7 * 86400000).toISOString().slice(0, 16))
  await page.getByLabel('补充说明').fill('【虚构】' + nature + run)
  const plan = await submit(page, events, button(page, '下发随访计划'), 'POST', 201)
  assert.equal(plan.kind, 'followup_plan')
  assert.equal(plan.title, title)
  await panel(page, '已下发随访计划').getByText(title).waitFor()

  const p = patient.page
  await visit(p, '/patient/followup', '症状反馈')
  const task = '.patient-checkin-card[data-task-id="' + plan.id + '"]'
  await p.locator(task).getByText(title).waitFor()
  const symptoms = '【虚构】完成本次随访 ' + nature + run
  await p.getByLabel('打卡任务').selectOption(plan.id)
  await p.getByLabel('近期有无不适').fill(symptoms)
  const feedback = await submit(p, events, button(p, '提交反馈'), 'POST', 201)
  assert.equal(feedback.role, 'patient')
  assert.equal(feedback.kind, 'feedback')
  assert.equal(feedback.detail.related_id, plan.id)
  await button(p.locator(task), '已完成').waitFor()
  await p.reload()
  await scan(p, button(p.locator(task), '已完成'))
  await p.locator('[data-directory="followup"]').getByText(symptoms, { exact: true }).waitFor()

  await button(page, '刷新反馈').click()
  const card = page.locator('article.bw-event').filter({ hasText: symptoms })
  await button(card, '医生复评').click()
  const conclusion = '【虚构】已复核随访反馈 ' + nature + run
  await card.getByLabel('复评结论').fill(conclusion)
  const review = await submit(page, events, button(card, '保存复评'), 'POST', 201)
  assert.equal(review.kind, 'task_complete')
  assert.equal(review.detail.related_id, feedback.id)
  await card.locator('summary').click()
  await card.getByText(conclusion, { exact: false }).waitFor()
  await page.reload()
  await card.locator('summary').click()
  await scan(page, card.getByText(conclusion, { exact: false }))
  await p.reload()
  await scan(p, p.getByText('医生复评：' + conclusion, { exact: true }))
  console.log('PASS', nature, 'treatment, Stage3 plan, patient check-in, doctor review and reload')
  return { record, plan, task, feedback, review, conclusion }
}

async function verifyFreshLogin(browser, route, saved, fields, mark) {
  const { pid, nature, root, summary, birads, workflow } = route
  const patient = await login(browser, nature)
  assert.equal(patient.pid, pid)
  await visit(patient.page, '/patient/followup', '症状反馈')
  await button(patient.page.locator(saved.task), '已完成').waitFor()
  await scan(patient.page, patient.page.getByText('医生复评：' + saved.conclusion, { exact: true }))
  await visit(patient.page, '/patient/patient/' + pid + '/timeline', '诊疗时间线')
  await patient.page.locator('[data-directory="timeline"]').getByText(saved.conclusion, { exact: true }).waitFor()
  await patient.context.close()

  const doctor = await login(browser)
  await visit(doctor.page, root + 'profile', '乳腺临床档案 · 医生复核')
  assert.equal(await doctor.page.getByLabel('医生复核摘要').inputValue(), summary)
  assert.equal(await doctor.page.locator('select[name=management_stage]').inputValue(), 'stage3_followup')
  const { profile, events } = await doctor.get(workflow)
  const expected = { lesion_nature: nature, management_stage: 'stage3_followup', clinical_summary: summary, birads, ...fields }
  for (const [key, value] of Object.entries(expected)) assert.equal(profile[key], value, key)
  for (const item of [saved.record, saved.plan, saved.feedback, saved.review]) {
    const persisted = events.find(e => e.id === item.id)
    assert.equal(persisted?.detail.notes, item.detail.notes)
    assert.equal(persisted.detail.related_id, item.detail.related_id)
    assert.equal(persisted.patient_id, pid)
  }
  const plans = await doctor.get('/v1/patients/' + pid + '/followup-plans')
  assert.equal(plans.find(p => p.id === saved.plan.id)?.status, 'completed')
  const next = events.find(e => e.kind === 'followup_plan' && e.detail.period === 1 && e.title === saved.plan.title)
  assert.equal(plans.find(p => p.id === next?.id)?.status, 'planned')
  if (mark) {
    assert.equal(events.find(e => e.kind === 'wsi_mark')?.id, mark.id)
    await viewSlide(doctor.page, root, mark)
  }
  await doctor.context.close()
  console.log('PASS', nature, 'fresh patient and clinician logins, profile, timeline, completed and next plans persisted')
}

async function rehearse(browser) {
  const patients = new Set()
  for (const nature of ['benign', 'malignant']) {
    const benign = nature === 'benign'
    const doctor = await login(browser)
    if (benign) await checkServices(doctor)
    const patient = await login(browser, nature)
    const pid = patient.pid
    assert.ok(pid && !patients.has(pid))
    patients.add(pid)
    const workflow = '/v1/workflow/patients/' + pid
    const route = {
      nature, benign, pid, workflow, events: workflow + '/events', root: '/doctor/patient/' + pid + '/',
      profile: '/v1/patients/' + pid + '/breast-profile', birads: benign ? '3' : '5',
      summary: '【虚构】医生复核确认 ' + nature + ' ' + run
    }
    await triage(doctor, route)
    let mark, fields
    if (!benign) {
      mark = await annotate(doctor, route)
      fields = await reportAndComparison(doctor, route)
    }
    const saved = await followup(doctor, patient, route)
    await patient.context.close()
    await doctor.context.close()
    await verifyFreshLogin(browser, route, saved, fields, mark)
  }
  console.log('PASS rendered text scan', [...scanned].join(', '))
  assert.deepEqual(errors, { pageerror: [], console: [], http: [] })
  console.log('PASS 0 pageerror, 0 console.error, 0 HTTP >= 400')
}

isolatedRun().catch(error => {
  console.error(error, errors)
  process.exitCode = 1
})
