import { afterEach, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter, Outlet, Route, Routes } from 'react-router-dom'
import { mergeReport, reportUpdates, type Report } from '../src/pages/doctor/Ocr'
import TriageDecisionCard, { triageReceptors } from '../src/components/workflow/TriageDecisionCard'
import Stage2 from '../src/pages/doctor/Stage2'
import { getMockWorkflow, MOCK_MALIGNANT_PATIENT_ID as id, resolveMockResponse } from '../src/services/mockDemoData'

afterEach(() => vi.unstubAllGlobals())
const path = '/patients/' + id
const report = (text: string) => resolveMockResponse('/workflow/report-fields', 'POST', { text }) as Report

it('保留零值、限定符和原有档案，只合并可核对的字段', () => {
  const profile = getMockWorkflow(id).profile
  const fields = report('ER：阴性 0%，PR：弱阳性 ≤10%，HER2：2+，Ki-67：10-20%')
  expect(fields.pr_percent_raw).toBe('≤10%')
  expect(reportUpdates(fields)).toEqual({ er_status: 'negative', er_percent: 0, her2_status: '2+' })
  const next = mergeReport(profile, fields)
  for (const key of ['lesion_nature', 'pcr_response', 'management_stage', 'pr_status', 'pr_percent',
    'ki67_percent', 'molecular_subtype', 'clinical_summary', 'birads', 'recurrence_risk_level'] as const)
    expect(next[key]).toEqual(profile[key])
  expect(next).not.toHaveProperty('patient_id')
  expect(reportUpdates(report('未列出受体'))).toEqual({})
  expect(reportUpdates({ ...fields, derived_subtype: 'luminal_a', report_molecular_subtype: 'triple_negative' }))
    .toHaveProperty('molecular_subtype', 'triple_negative')
})

it('分流仅提交非空受体字段，保留 HER2 的 0 和 Ki-67 的零值', () => {
  const profile = getMockWorkflow(id).profile
  expect(triageReceptors({
    ...profile, er_status: '', pr_status: '   ', her2_status: null, ki67_percent: null
  })).toStrictEqual({})
  expect(triageReceptors({
    ...profile, er_status: null, her2_status: '0', ki67_percent: 0
  })).toStrictEqual({ pr_status: 'positive', her2_status: '0', ki67_percent: 0 })
})

it('辅助接口不修改档案，术后字段单独显示', () => {
  const before = getMockWorkflow(id).profile
  expect(resolveMockResponse(path + '/breast-triage', 'POST', {})).toMatchObject({ simulated: true })
  expect(resolveMockResponse(path + '/pcr-compare', 'POST', {
    baseline: { er_percent: '≥80%' }, post: { er_percent: 50, ypT: 'ypT1' }
  })).toMatchObject({
    rows: expect.arrayContaining([expect.objectContaining({ baseline: '≥80%', change: '含限定符，待核对' })]),
    post_only: expect.arrayContaining([expect.objectContaining({ field: 'ypT', post: 'ypT1' })])
  })
  expect(resolveMockResponse(path + '/breast-profile')).toEqual(before)
})

it('工作人员可预览，筛查人员和患者均不可写入模拟档案', () => {
  for (const role of ['screener', 'patient']) {
    vi.stubGlobal('sessionStorage', { getItem: () => JSON.stringify({ role, patient_id: id }) })
    expect(() => resolveMockResponse(path + '/breast-profile', 'PUT', {})).toThrow('无权')
    if (role === 'patient') {
      expect(() => report('ER：阴性')).toThrow('无权')
      expect(() => resolveMockResponse(path + '/pcr-compare', 'POST', {})).toThrow('无权')
    } else expect(report('ER：阴性').er).toBe('negative')
  }
})

function render(role: string, element: React.ReactElement) {
  const context = { session: { role }, clinician: role === 'clinician', patientRole: role === 'patient',
    profile: getMockWorkflow(id).profile, patientId: id, patientBase: '/case/', events: [],
    currentPatient: { lesionType: 'MALIGNANT', diseaseStage: 'STAGE_2' }, eventForm: () => null }
  return renderToStaticMarkup(<MemoryRouter><Routes>
    <Route element={<Outlet context={context} />}><Route index element={element} /></Route>
  </Routes></MemoryRouter>)
}

it('分流与报告对比按角色展示，医生仍须单独确认分流', () => {
  expect(render('patient', <TriageDecisionCard />)).not.toContain('获取辅助提示')
  expect(render('screener', <TriageDecisionCard />)).toContain('获取辅助提示')
  expect(render('screener', <TriageDecisionCard />)).not.toContain('确认分流')
  expect(render('clinician', <TriageDecisionCard />)).toContain('确认分流')
  expect(render('clinician', <Stage2 />)).toContain('填入示例对比字段')
  expect(render('patient', <Stage2 />)).not.toContain('填入示例对比字段')
})
