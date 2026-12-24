import { followupStatus } from '../src/services/followupModel'
import { expect, it } from 'vitest'
import { hasDocuments, doctorPending, doctorAppointments, doctorTasks, doctorSchedule } from '../src/services/doctorWorklist'
import { canOpenTab, doctorSection, doctorTabs, patientTabs } from '../src/layouts/workflowConfig'
import { getMockWorkflow, MOCK_BENIGN_PATIENT_ID } from '../src/services/mockDemoData'
import type { WorkflowEvent } from '../src/services/breastApi'

const event = (id: string, kind: string, role = 'patient', related_id?: string, created_at = '2026-12-17T10:00:00Z'): WorkflowEvent => ({
  id, kind, role, patient_id: MOCK_BENIGN_PATIENT_ID, title: id, created_at, detail: { notes: '虚构测试', related_id }
})

it('九个医生导航和患者导航独立，旧患者详情仍可访问', () => {
  expect(doctorTabs.map(t => t.label)).toEqual(['工作概览', '患者管理', '检查与诊断评估', '治疗管理', '随访管理', '就诊安排', '患者沟通', '消息与待办', '个人设置'])
  expect(patientTabs).toHaveLength(12)
  expect(patientTabs.some(t => t.path === 'education')).toBe(true)
  expect(doctorTabs.some(t => t.path === 'education')).toBe(false)
  for (const path of ['profile', 'reports', 'timeline', 'education', 'viewer', 'ocr', 'stage2', 'stage3']) expect(canOpenTab('clinician', path)).toBe(true)
  for (const path of ['patients', 'ocr', 'viewer']) expect(canOpenTab('patient', path)).toBe(false)
  expect(doctorSection('reports')).toBe('patients')
  expect(doctorSection('timeline')).toBe('patients')
  expect(doctorSection('stage2')).toBe('treatment')
})

it('已复评和已取消计划的反馈不再作为待办', () => {
  const record = getMockWorkflow(MOCK_BENIGN_PATIENT_ID)
  record.events = [event('a','feedback'), event('b','feedback'), event('c','feedback','patient','plan-c'),
    event('review-a','task_complete','clinician','a'), event('cancel-c','followup_cancelled','clinician','plan-c')]
  expect(doctorPending(record).feedback.map(e => e.id)).toEqual(['b'])
})

it('最新留言为患者才显示待回复，医生回复后移出待回复列表', () => {
  const record = getMockWorkflow(MOCK_BENIGN_PATIENT_ID)
  record.events = [event('old','message','patient'), event('reply','message','clinician',undefined,'2026-12-17T11:00:00Z')]
  expect(doctorPending(record).awaitingReply).toBeUndefined()
  record.events.unshift(event('new','message','patient',undefined,'2026-12-17T12:00:00Z'))
  expect(doctorPending(record).awaitingReply?.id).toBe('new')
})

it('跨患者就诊工作列表排除取消的意向，保留有效安排', () => {
  const record = getMockWorkflow(MOCK_BENIGN_PATIENT_ID)
  record.events = [event('a','appointment'), event('b','appointment'), event('cancel','appointment_cancel','patient','a')]
  expect(doctorAppointments(record).map(e => e.id)).toEqual(['b'])
})

it('日历保留有效计划并排除已取消的随访和就诊', () => {
  const record = getMockWorkflow(MOCK_BENIGN_PATIENT_ID)
  record.events = [event('p','followup_plan'),event('x','followup_plan'),event('c','followup_cancelled','clinician','x'),
    event('a','appointment'),event('b','appointment_cancel','patient','a')]
  expect(doctorSchedule(record).map(e=>e.id)).toEqual(['p'])
})

it('按任务而非患者聚合，保留对应患者与处理入口', () => {
  const record = getMockWorkflow(MOCK_BENIGN_PATIENT_ID)
  record.profile.lesion_nature = 'pending'
  record.events = [event('m','message'),event('f','feedback')]
  const tasks = doctorTasks([{id:MOCK_BENIGN_PATIENT_ID,record}])
  expect(tasks.map(t=>t.path)).toEqual(['followup','messages','screening'])
  expect(tasks.every(t=>t.id===MOCK_BENIGN_PATIENT_ID)).toBe(true)
})

it('首页只将未反馈的有效计划作为安排，区分到期和未来时间', () => {
  const plans = ['past','done','cancel','next','later'].map((id,i)=>({
    ...event(id,'followup_plan'), detail:{notes:id,date:'2026-12-1'+i+'T10:00:00Z'}
  }))
  const state = followupStatus([...plans,event('f','feedback','patient','done'),event('c','followup_cancelled','clinician','cancel')],Date.parse('2026-12-11T11:00:00Z'))
  expect(state.next?.id).toBe('next')
  expect(state.past.map(e=>e.id)).toEqual(['past'])
  expect(state.open.map(e=>e.id)).toEqual(['past','next','later'])
  expect(followupStatus([plans[1],event('f','feedback','patient','done')]).open).toHaveLength(0)
})

it('多份资料只计一位患者，没有资料不计入', () => {
  const record = getMockWorkflow(MOCK_BENIGN_PATIENT_ID)
  record.events = [event('d1','document'), event('d2','document')]
  expect([record, { ...record, events: [] }].filter(hasDocuments)).toHaveLength(1)
})
