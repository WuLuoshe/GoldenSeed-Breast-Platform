import { afterEach, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter, Outlet, Route, Routes } from 'react-router-dom'
import BreastLogin, { LoginForm } from '../src/pages/BreastLogin'
import PatientContextBar from '../src/components/PatientContextBar'
import PatientTreatment from '../src/pages/patient/PatientTreatment'
import Stage2 from '../src/pages/doctor/Stage2'
import { patientCareStage } from '../src/services/patientPresentation'
import { getMockWorkflow, MOCK_BENIGN_PATIENT_ID, MOCK_MALIGNANT_PATIENT_ID } from '../src/services/mockDemoData'

afterEach(() => vi.unstubAllGlobals())

it('患者登录仅提供一个演示入口，账号登录继续保留', () => {
  const html = renderToStaticMarkup(<MemoryRouter initialEntries={['/patient/login']}><LoginForm localDemo /></MemoryRouter>)
  expect(html.match(/患者工作台演示/g)).toHaveLength(1)
  expect(html).toContain('value="benign"')
  expect(html).toContain('value="malignant"')
  expect(html).not.toContain('良性路径患者演示')
  expect(html).not.toContain('恶性路径患者演示')
  expect(html).toContain('name="username"')
  expect(html).toContain('name="password"')
})

it('keeps demo login hidden before capabilities are confirmed', () => {
  const html = renderToStaticMarkup(<MemoryRouter initialEntries={['/patient/login']}><BreastLogin /></MemoryRouter>)
  expect(html).not.toContain('演示病例')
  expect(html).not.toContain('login-demo-grid')
  expect(html).toContain('name="username"')
  expect(html).toContain('name="password"')
})

for (const id of [MOCK_BENIGN_PATIENT_ID, MOCK_MALIGNANT_PATIENT_ID]) {
  const data = getMockWorkflow(id)
  it(`统一患者档案栏不显示分类与切换患者，医生端保留专业信息 ${id}`, () => {
    const render = (patientRole: boolean) => renderToStaticMarkup(<MemoryRouter>
      <PatientContextBar currentPatient={data.patient} profile={data.profile} patients={[]} patientRole={patientRole} />
    </MemoryRouter>)
    expect(render(true)).toContain('我的健康档案')
    expect(render(true)).not.toMatch(/确诊良性肿瘤|确诊恶性肿瘤|切换患者/)
    expect(render(false)).toContain(data.profile.lesion_nature === 'benign' ? '确诊良性肿瘤' : '确诊恶性肿瘤')
    expect(render(false)).toContain('切换患者')
  })
  it(`治疗页与旧第二阶段链接使用同一患者视图，完整保留医生摘要 ${id}`, () => {
    const context = { patientRole: true, clinician: false, patientId: id, patientBase: '/case/',
      profile: data.profile, events: [], eventCard: () => null,
      currentPatient: { diseaseStage: 'STAGE_2', lesionType: data.profile.lesion_nature.toUpperCase() } }
    const render = (element: React.ReactElement) => renderToStaticMarkup(<MemoryRouter><Routes>
      <Route element={<Outlet context={context} />}><Route index element={element} /></Route>
    </Routes></MemoryRouter>)
    expect(render(<Stage2 />)).toBe(render(<PatientTreatment />))
    expect(render(<Stage2 />)).toContain('我的治疗与复查安排')
    expect(render(<Stage2 />)).toContain(data.profile.clinical_summary)
    expect(render(<Stage2 />)).not.toMatch(/良性建档视图|恶性建档视图|保存医生/)
  })
}

it('两种第二阶段内部状态共用患者称呼，后续随访阶段照常区分', () => {
  const profile = getMockWorkflow(MOCK_BENIGN_PATIENT_ID).profile
  expect(patientCareStage({ ...profile, management_stage: 'stage2_benign' }))
    .toBe(patientCareStage({ ...profile, management_stage: 'stage2_malignant' }))
  expect(patientCareStage({ ...profile, management_stage: 'stage3_followup' })).toBe('随访与康复')
  expect(patientCareStage({ ...profile, management_stage: 'stage1_assessment' })).toBe('检查与评估')
})
