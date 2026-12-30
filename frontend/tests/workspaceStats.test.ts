import { expect, it } from 'vitest'
import { doctorStats, materials, planStats, planSummary, timelineStats } from '../src/services/workspaceStats'
import type { WorkflowEvent } from '../src/services/breastApi'
import { getMockWorkflow, MOCK_BENIGN_PATIENT_ID } from '../src/services/mockDemoData'

const now = Date.parse('2026-01-02T00:00:00Z')
const event = (id:string, kind:string, related_id?:string,date?:string):WorkflowEvent=>({
  id,kind,role:'patient',patient_id:MOCK_BENIGN_PATIENT_ID,created_at:new Date(now).toISOString(),
  title:id,detail:{notes:'',related_id,date}
})
const plan = (id:string, date?:string)=>event(id,'followup_plan',undefined,date)
it('区分无计划、零反馈及日期缺失，不以系统默认日期计为过期',()=>{
  expect(planSummary([]).rate).toBeNull()
  const {states}=planStats([plan('a'),plan('b','invalid'),plan('c','2026-01-01'),plan('d','2026-01-03')],now)
  expect([...states.values()].sort()).toEqual(['open','past','undated','undated'])
  expect(planSummary([...states.values()]).rate).toBe(0)
})
it('同一计划多次反馈仅算一次，全部反馈复评后才算完成',()=>{
  const data=[plan('a'),plan('b'),event('x','feedback','a'),event('y','feedback','a'),
    event('review','task_complete','x'),event('extra','feedback')]
  const {states,feedback}=planStats(data,now)
  expect(feedback).toBe(3)
  expect(states.get('a')).toBe('review')
  expect(planSummary([...states.values()]).rate).toBe(50)
  expect(planStats([...data,event('check','task_complete','y')],now).states.get('a')).toBe('done')
})
it('已取消的计划及关联反馈不进入计划统计和医生积压',()=>{
  const record=getMockWorkflow(MOCK_BENIGN_PATIENT_ID)
  record.events=[plan('a'),event('c','followup_cancelled','a'),event('f','feedback','a')]
  const {groups}=doctorStats('followup',[{id:record.patient.id,record}],now)
  expect(groups[0].items.every(i=>i.count===0)).toBe(true)
  expect(groups[0].note).toContain('待复评反馈 0 条')
})
it('资料按记录汇总，筛选患者去重，只统计传入的名册',()=>{
  const record=getMockWorkflow(MOCK_BENIGN_PATIENT_ID)
  record.events=[event('a','document'),event('b','document')]
  const {groups,matches}=doctorStats('workspace',[{id:record.patient.id,record}])
  const docs=groups[0].items.find(i=>i.key.endsWith(':docs'))!
  expect(docs.count).toBe(2)
  expect([...matches.get(docs.key)!]).toEqual([record.patient.id])
  expect(doctorStats('workspace',[]).groups[0].items.every(i=>!i.count)).toBe(true)
})
it('资料只按类别计算覆盖，时间线记录保留未知类型',()=>{
  const record=getMockWorkflow(MOCK_BENIGN_PATIENT_ID)
  record.timeline.encounters=[]
  record.events=[event('a','document'),event('b','document')]
  expect(materials(record).filled).toBe(1)
  expect(timelineStats(['document','document','legacy']).map(i=>i.count)).toEqual([2,1])
})
it('就诊统计忽略已取消的意向',()=>{
  const record=getMockWorkflow(MOCK_BENIGN_PATIENT_ID)
  record.events=[event('visit','appointment'),event('remove','appointment_cancel','visit'),plan('p')]
  expect(doctorStats('appointments',[{id:'patient',record}]).groups[0].items.map(i=>i.count)).toEqual([0,1])
})

it('概览按年龄边界分组，未登记与零岁分开且点击可定位患者',()=>{
  const rows = [0,29,30,39,40,49,50,59,60,NaN].map((age,i)=>{
    const record = getMockWorkflow(MOCK_BENIGN_PATIENT_ID)
    return {id:String(i), record:{...record,patient:{...record.patient,age}}}
  })
  const {groups,matches} = doctorStats('workspace',rows)
  const ages = groups.find(g=>g.view==='columns')!.items
  for (const age of ages) expect(age.parts?.reduce((n,p)=>n+p.count,0)).toBe(age.count)
  expect(ages.map(item=>item.count)).toEqual([2,2,2,2,1,1])
  expect([...matches.get(ages[1].key)!]).toEqual(['2','3'])
  expect(ages.at(-1)?.label).toBe('未登记')
})

it('诊疗记录按事件计数，筛选时同一患者仅出现一次',()=>{
  const record=getMockWorkflow(MOCK_BENIGN_PATIENT_ID)
  record.timeline.encounters=[]
  record.events=[event('a','document'),event('b','document'),plan('p'),event('f','feedback','p'),event('m','message')]
  const {groups,matches}=doctorStats('workspace',[{id:'p',record}])
  const records=groups.find(g=>g.title==='诊疗记录构成')!
  expect(records.items.map(i=>i.count)).toEqual([2,0,2,1])
  expect([...matches.get(records.items[2].key)!]).toEqual(['p'])
})
