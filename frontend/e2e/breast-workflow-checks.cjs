const assert = require('node:assert/strict')
const { randomUUID } = require('node:crypto')
const fs = require('node:fs')
const path = require('node:path')
const { chromium } = require(process.env.PLAYWRIGHT_MODULE_PATH || 'playwright')

const base = process.env.BREAST_QA_URL || 'http://127.0.0.1:5173'
const output = process.env.BREAST_QA_OUTPUT || path.join(__dirname, '../tmp/breast-qa')
const run = randomUUID().slice(0, 8)
const reportFile = Buffer.from('%PDF-1.4\n%%EOF\n')
fs.mkdirSync(output, { recursive: true })

async function requestOn(page, pathname, method, status, action) {
  const [response] = await Promise.all([
    page.waitForResponse((res) =>
      new URL(res.url()).pathname === pathname && res.request().method() === method
    ),
    action()
  ])
  assert.equal(response.status(), status, method + ' ' + pathname + ' ' + await response.text())
  return response.json()
}

async function login(page, role, nature) {
  const patient = role === 'patient'
  await page.goto(base + (patient ? '/patient/login' : '/staff/login'))
  if (patient) await page.getByLabel('演示病例').selectOption(nature)
  const label = patient ? '患者工作台演示' : '医生工作台演示'
  const session = await requestOn(page, '/v1/demo-session', 'POST', 200,
    () => page.getByRole('button', { name: label, exact: true }).click())
  assert.equal(session.role, role)
  assert.equal(session.demo, true)
  await page.waitForURL('**/' + (patient ? 'patient' : 'doctor') + '/workspace')
  return session
}

function panel(page, title) {
  return page.locator('section.pt-panel').filter({
    has: page.getByRole('heading', { name: title, exact: true })
  })
}

async function visitCase(page, patientBase, route, heading) {
  await page.goto(base + patientBase + route)
  const scope = route === 'timeline' ? page.locator('[data-directory="timeline"] section.pt-panel') : page
  await scope.getByRole('heading', { name: heading, exact: typeof heading === 'string' }).waitFor()
}

async function saveEvent(page, eventsPath, button) {
  return requestOn(page, eventsPath, 'POST', 201, () => button.click())
}

async function verifyPath(browser, doctor, doctorSession, nature, errors) {
  const patientContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } })
  const patient = await patientContext.newPage()
  collectErrors(patient, errors)
  const session = await login(patient, 'patient', nature)
  const pid = session.patient_id
  const patientBase = '/patient/patient/' + pid + '/'
  const doctorBase = '/doctor/patient/' + pid + '/'
  const workflowPath = '/v1/workflow/patients/' + pid
  const eventsPath = workflowPath + '/events'
  const profilePath = '/v1/patients/' + pid + '/breast-profile'
  const plansPath = '/v1/patients/' + pid + '/followup-plans'
  const summary = '【虚构】' + nature + ' 档案复核 ' + run
  const title = '【虚构】' + nature + ' 随访 ' + run
  const reviewText = '【虚构】医生已核对反馈 ' + nature + ' ' + run
  const filename = 'workflow-' + nature + '-' + run + '.pdf'

  await visitCase(patient, patientBase, 'screening', '第一阶段 · 检查与诊断评估')
  const symptoms = panel(patient, '第一阶段 · 检查与诊断评估')
  await symptoms.getByLabel('记录名称').fill('患者症状录入 ' + run)
  await symptoms.getByLabel('补充说明').fill('【虚构】患者自述症状 ' + nature)
  const symptom = await saveEvent(patient, eventsPath, symptoms.getByRole('button', { name: '保存记录' }))

  await visitCase(patient, patientBase, 'reports', '检查资料与病理报告')
  const reports = panel(patient, '检查资料与病理报告')
  await reports.getByLabel('记录名称').fill('患者上传检查资料 ' + run)
  await reports.getByLabel('补充说明').fill('【虚构】患者上传测试')
  await reports.getByLabel('选择检查资料').setInputFiles({
    name: filename, mimeType: 'application/pdf', buffer: reportFile
  })
  const document = await saveEvent(patient, eventsPath, reports.getByRole('button', { name: '保存记录' }))
  assert.equal(document.detail.filename, filename)
  assert.equal(document.role, 'patient')

  await visitCase(doctor, doctorBase, 'reports', '已归档资料')
  const attachment = doctor.getByRole('button', { name: '查看附件 ' + filename })
  await attachment.waitFor()
  const [download] = await Promise.all([doctor.waitForEvent('download'), attachment.click()])
  assert.equal(download.suggestedFilename(), filename)
  assert.deepEqual(fs.readFileSync(await download.path()), reportFile)
  console.log('PASS', nature, 'patient symptom, upload and doctor attachment round trip')

  await visitCase(doctor, doctorBase, 'profile', '乳腺临床档案 · 医生复核')
  await doctor.locator('select[name=lesion_nature]').selectOption(nature)
  await doctor.locator('select[name=management_stage]').selectOption('stage2_' + nature)
  await doctor.getByLabel('医生复核摘要').fill(summary)
  const saved = await requestOn(doctor, profilePath, 'PUT', 200,
    () => doctor.getByRole('button', { name: '保存医生复核档案' }).click())
  assert.equal(saved.clinical_summary, summary)

  const benign = nature === 'benign'
  await visitCase(doctor, doctorBase, 'stage2', benign ? '良性建档视图' : '恶性建档视图')
  let treatment
  if (benign) {
    await doctor.getByLabel('观察记录', { exact: true }).fill('【虚构】良性观察记录 ' + run)
    treatment = await saveEvent(doctor, eventsPath, doctor.getByRole('button', { name: '保存观察记录' }))
  } else {
    const plan = panel(doctor, '恶性肿瘤诊疗方案')
    await plan.getByLabel('补充说明').fill('【虚构】医生录入恶性诊疗方案 ' + run)
    treatment = await saveEvent(doctor, eventsPath, plan.getByRole('button', { name: '保存记录' }))
    await requestOn(doctor, profilePath, 'PUT', 200,
      () => doctor.getByRole('button', { name: '转入第三阶段随访' }).click())
    await doctor.waitForURL('**/stage3')
  }
  assert.equal(treatment.kind, 'treatment')

  let plan
  const nextDate = new Date(Date.now() + 7 * 86400000).toISOString().slice(0, 16)
  if (benign) {
    await visitCase(doctor, doctorBase, 'followup', '下达下一次随访安排')
    const form = panel(doctor, '下达下一次随访安排')
    await form.getByLabel('记录名称').fill(title)
    await form.getByLabel('随访 / 复查时间').fill(nextDate)
    await form.getByLabel('补充说明').fill('【虚构】良性复查计划')
    plan = await saveEvent(doctor, eventsPath, form.getByRole('button', { name: '保存记录' }))
  } else {
    await doctor.getByLabel('每月症状自查并反馈').check()
    await doctor.getByLabel('首次执行日期').fill(nextDate)
    await doctor.getByLabel('补充说明').fill(title)
    plan = await saveEvent(doctor, eventsPath, doctor.getByRole('button', { name: '下发随访计划' }))
  }
  assert.equal(plan.kind, 'followup_plan')
  console.log('PASS', nature, 'doctor profile, treatment and follow-up plan')

  await patient.goto(base + '/patient/followup')
  const task = patient.locator('.patient-checkin-card[data-task-id="' + plan.id + '"]')
  await task.waitFor()
  assert.ok((await task.innerText()).includes(title))
  await patient.getByLabel('打卡任务').selectOption(plan.id)
  await patient.getByLabel('近期有无不适').fill('【虚构】患者随访打卡并反馈 ' + run)
  const feedback = await saveEvent(patient, eventsPath, patient.getByRole('button', { name: '提交反馈' }))
  assert.equal(feedback.detail.related_id, plan.id)
  await task.getByRole('button', { name: '已完成' }).waitFor()
  await patient.reload()
  await task.getByRole('button', { name: '已完成' }).waitFor()

  await visitCase(doctor, doctorBase, benign ? 'followup' : 'stage3', benign ? /^待复评反馈 · / : '患者反馈记录')
  const feedbackCard = doctor.locator(benign ? 'form.bw-inline-review' : 'article.bw-event')
  let review
  if (benign) {
    const form = feedbackCard.filter({ has: doctor.locator('input[name=related_id][value="' + feedback.id + '"]') })
    await form.getByLabel('复评意见').fill(reviewText)
    review = await saveEvent(doctor, eventsPath, form.getByRole('button', { name: '保存医生复评' }))
  } else {
    const card = feedbackCard.filter({ hasText: feedback.detail.notes })
    await card.getByRole('button', { name: '医生复评' }).click()
    await card.getByLabel('复评结论').fill(reviewText)
    review = await saveEvent(doctor, eventsPath, card.getByRole('button', { name: '保存复评' }))
  }
  assert.equal(review.detail.related_id, feedback.id)

  await patientContext.close()
  const newContext = await browser.newContext({ viewport: { width: 390, height: 844 } })
  const fresh = await newContext.newPage()
  collectErrors(fresh, errors)
  const newSession = await login(fresh, 'patient', nature)
  assert.equal(newSession.patient_id, pid)
  await visitCase(fresh, patientBase, 'timeline', '诊疗时间线')
  await fresh.locator('[data-directory="timeline"]').getByText(reviewText, { exact: true }).waitFor()
  assert.equal(await fresh.evaluate(() => document.documentElement.scrollWidth > innerWidth), false)
  await fresh.screenshot({ path: path.join(output, nature + '-timeline.png'), fullPage: true })
  await fresh.goto(base + '/patient/followup')
  const freshTask = fresh.locator('.patient-checkin-card[data-task-id="' + plan.id + '"]')
  await freshTask.getByRole('button', { name: '已完成' }).waitFor()
  await fresh.getByText('医生复评：' + reviewText, { exact: true }).waitFor()

  const headers = { Authorization: 'Bearer ' + doctorSession.access_token }
  const detail = await doctor.request.get(base + workflowPath, { headers })
  assert.equal(detail.status(), 200)
  const record = await detail.json()
  assert.equal(record.profile.clinical_summary, summary)
  const ids = new Set(record.events.map((event) => event.id))
  for (const event of [symptom, document, treatment, plan, feedback, review]) assert(ids.has(event.id))
  const canonical = await doctor.request.get(base + plansPath, { headers })
  assert.equal(canonical.status(), 200)
  assert.equal((await canonical.json()).find((item) => item.id === plan.id)?.status, 'completed')
  await newContext.close()
  console.log('PASS', nature, 'patient feedback, doctor review, reload and fresh login persisted')
}

function collectErrors(page, errors) {
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(message.text())
  })
}

;(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true })
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } })
    const doctor = await context.newPage()
    const errors = []
    collectErrors(doctor, errors)
    await doctor.goto(base + '/')
    await doctor.locator('h1').first().waitFor()
    await doctor.evaluate(() => document.fonts.ready)
    assert(!/口腔|牙龈|舌头/.test(await doctor.locator('body').innerText()))
    await doctor.screenshot({ path: path.join(output, 'home.png'), fullPage: true })
    const doctorSession = await login(doctor, 'clinician')
    await verifyPath(browser, doctor, doctorSession, 'benign', errors)
    await verifyPath(browser, doctor, doctorSession, 'malignant', errors)
    assert.deepEqual(errors, [])
    console.log('PASS shared workflow in Edge with no browser errors')
  } finally {
    await browser.close()
  }
})().catch((error) => {
  console.error(error)
  process.exitCode = 1
})
