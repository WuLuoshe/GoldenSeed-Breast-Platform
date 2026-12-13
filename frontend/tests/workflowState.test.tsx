import type { ReactElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter, Outlet, Route, Routes } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import WorkflowStepper from '../src/components/WorkflowStepper'
import EventCard from '../src/components/workflow/EventCard'
import Profile from '../src/pages/doctor/Profile'
import Stage2 from '../src/pages/doctor/Stage2'
import Stage3 from '../src/pages/doctor/Stage3'
import {
  diseaseStageOf, lesionTypeOf, managementStageOf
} from '../src/services/breastApi'
import type { BreastProfile } from '../src/services/breastApi'
import { planRequest } from '../src/services/followupModel'
import {
  MOCK_PENDING_PATIENT_ID, getMockWorkflow
} from '../src/services/mockDemoData'

const patient = getMockWorkflow(MOCK_PENDING_PATIENT_ID)

function renderPage(element: ReactElement, profile: BreastProfile) {
  const context = {
    profile, patientId: patient.patient.id, patientBase: '/doctor/patient/test/',
    clinician: true, session: { role: 'clinician' }, events: [],
    currentPatient: {
      ...patient.patient, diseaseStage: diseaseStageOf(profile), lesionType: lesionTypeOf(profile)
    }
  }
  return renderToStaticMarkup(
    <MemoryRouter>
      <Routes>
        <Route element={<Outlet context={context} />}>
          <Route index element={element} />
        </Route>
      </Routes>
    </MemoryRouter>
  )
}

describe('诊疗阶段', () => {
  const closed: BreastProfile = {
    ...patient.profile, lesion_nature: 'excluded', management_stage: managementStageOf('EXCLUDED')
  }

  it('排除肿瘤后显示结束状态，进度条不再显示第三阶段', () => {
    expect(closed.management_stage).toBe('closed')
    const stage = diseaseStageOf(closed)
    expect(stage).toBe('CLOSED')
    const html = renderToStaticMarkup(<WorkflowStepper currentStage={stage} />)
    expect(html).toContain('本轮排查结束')
    expect(html).not.toContain('第三阶段')
    expect(diseaseStageOf({ ...closed, management_stage: 'stage3_followup' })).toBe('CLOSED')
    expect(diseaseStageOf({ ...closed, lesion_nature: 'benign' })).toBe('CLOSED')
  })

  it('结束后不显示分流、建档或随访下发入口', () => {
    for (const element of [<Profile />, <Stage2 />, <Stage3 />]) {
      const html = renderPage(element, closed)
      expect(html).toContain('本轮排查结束')
      expect(html).not.toMatch(/进入第二阶段建档|确认分流|下发随访计划|转入第三阶段随访/)
    }
  })

  it('检查、诊疗、随访的原有阶段独立保留', () => {
    expect(diseaseStageOf(patient.profile)).toBe('STAGE_1')
    for (const stage of ['stage2_benign', 'stage2_malignant'])
      expect(diseaseStageOf({ ...patient.profile, management_stage: stage })).toBe('STAGE_2')
    const followup = diseaseStageOf({ ...patient.profile, management_stage: 'stage3_followup' })
    expect(followup).toBe('STAGE_3')
    expect(renderToStaticMarkup(<WorkflowStepper currentStage={followup} />)).toContain('第三阶段')
  })

  it('分流表单与第二阶段直接使用档案中的 BI-RADS', () => {
    const profile = { ...patient.profile, birads: '4B' as const }
    expect(renderPage(<Profile />, profile)).toMatch(/value="4B" selected/)
    expect(renderPage(<Stage2 />, {
      ...profile, lesion_nature: 'benign', management_stage: 'stage2_benign'
    })).toContain('BI-RADS 4B')
  })
})

it('相同患者与随访内容复用请求标识，内容、患者或操作变更后重新生成', () => {
  const payload = { tasks: [{ title: 'test', frequency: 'monthly' }], notes: 'a', date: '2026-12-20' }
  const first = planRequest(null, 'p1', payload)
  expect(planRequest(first, 'p1', structuredClone(payload)).id).toBe(first.id)
  for (const patch of [{ notes: 'b' }, { date: '2026-12-21' }, { tasks: [] }])
    expect(planRequest(first, 'p1', { ...payload, ...patch }).id).not.toBe(first.id)
  expect(planRequest(first, 'p2', payload).id).not.toBe(first.id)
  expect(planRequest(null, 'p1', payload).id).not.toBe(first.id)
})

it('附件只需下载标识和文件元数据即可显示', () => {
  const event = {
    ...patient.events[0], kind: 'document',
    detail: { notes: '', filename: 'sample.pdf', mime: 'application/pdf', size_bytes: 12, download_id: 'id' }
  }
  const html = renderToStaticMarkup(<EventCard patientId={patient.patient.id} event={event} />)
  expect(html).toContain('查看附件 sample.pdf')
  expect(html).toContain('12 字节')
})
