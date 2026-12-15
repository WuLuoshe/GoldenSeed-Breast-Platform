import { describe, expect, it } from 'vitest'
import { demoPatients, demoTimelineEvents } from '../src/data/patientsDemo'
import type { DemoPatient } from '../src/data/patientsDemo'
import {
  assignDoctor,
  computePatientStats,
  createPatient,
  emptyPatientFilter,
  eventsForStage,
  filterPatients,
  filterSummaryParts,
  formatVisitLabel,
  matchesPatientFilter,
  nextPatientCode,
  paginatePatients,
  pruneSelection,
  recordVisit,
  setManagementStatus,
  sortPatients,
  sortTimeline,
  timelineForPatient,
  validateNewPatient
} from '../src/services/patientCenterModel'
import type { NewPatientDraft, PatientFilter } from '../src/services/patientCenterModel'

function byCode(code: string): DemoPatient {
  const patient = demoPatients.find(item => item.patientCode === code)
  if (!patient) throw new Error(`missing demo patient ${code}`)
  return patient
}

const draft: NewPatientDraft = {
  name: '演示患者 测试',
  age: '42',
  gender: '女',
  stages: ['pre'],
  doctor: '演示医生 甲',
  status: 'active',
  phone: '',
  note: ''
}

describe('患者搜索', () => {
  it('按姓名与编号都能命中，且忽略大小写', () => {
    expect(filterPatients(demoPatients, { ...emptyPatientFilter, query: '甲' }).map(p => p.patientCode)).toEqual(['DEMO-P103'])
    expect(filterPatients(demoPatients, { ...emptyPatientFilter, query: 'demo-p118' }).map(p => p.patientCode)).toEqual(['DEMO-P118'])
  })

  it('无结果时返回空列表', () => {
    expect(filterPatients(demoPatients, { ...emptyPatientFilter, query: '不存在的人' })).toEqual([])
  })
})

describe('业务阶段多选', () => {
  it('多选为「任一命中」语义，同一患者可因多阶段被命中', () => {
    const onlyPre = filterPatients(demoPatients, { ...emptyPatientFilter, stages: ['pre'] })
    expect(onlyPre.some(p => p.patientCode === 'DEMO-P112')).toBe(true)
    const preAndPost = filterPatients(demoPatients, { ...emptyPatientFilter, stages: ['pre', 'post'] })
    expect(preAndPost.map(p => p.patientCode)).toContain('DEMO-P129')
    expect(preAndPost.length).toBeGreaterThan(onlyPre.length)
  })

  it('空阶段数组表示全部', () => {
    expect(filterPatients(demoPatients, emptyPatientFilter).length).toBe(demoPatients.length)
  })
})

describe('管理状态筛选', () => {
  it('按状态过滤且可与阶段组合', () => {
    const archived = filterPatients(demoPatients, { ...emptyPatientFilter, statuses: ['archived'] })
    expect(archived.map(p => p.patientCode).sort()).toEqual(['DEMO-P119', 'DEMO-P129'])
    const combined = filterPatients(demoPatients, { ...emptyPatientFilter, statuses: ['archived'], stages: ['pre'] })
    expect(combined.map(p => p.patientCode)).toEqual(['DEMO-P129'])
  })
})

describe('高级筛选组合', () => {
  it('年龄、医生、建档与最近活动时间范围共同生效', () => {
    const filter: PatientFilter = {
      ...emptyPatientFilter,
      ageMin: 50,
      ageMax: 70,
      doctor: '演示医生 乙',
      createdAtFrom: '2026-07-01',
      createdAtTo: '2026-08-31',
      activityFrom: '2026-11-08',
      activityTo: '2026-11-30'
    }
    expect(filterPatients(demoPatients, filter).map(p => p.patientCode)).toEqual(['DEMO-P118'])
  })

  it('matchesPatientFilter 对边界值含闭区间', () => {
    const patient = byCode('DEMO-P103')
    expect(matchesPatientFilter(patient, { ...emptyPatientFilter, ageMin: 58, ageMax: 58 })).toBe(true)
    expect(matchesPatientFilter(patient, { ...emptyPatientFilter, createdAtFrom: '2026-08-14', createdAtTo: '2026-08-14' })).toBe(true)
    expect(matchesPatientFilter(patient, { ...emptyPatientFilter, activityTo: '2026-11-07' })).toBe(false)
  })

  it('筛选摘要列出已启用条件', () => {
    const parts = filterSummaryParts({ ...emptyPatientFilter, query: '甲', stages: ['pre'], ageMin: 40, ageMax: null })
    expect(parts).toEqual(['搜索：甲', '阶段：癌前', '年龄：40 - 不限'])
  })
})

describe('患者统计计算', () => {
  it('四项统计来自同一数据源且不重复计数', () => {
    const stats = computePatientStats(demoPatients)
    expect(stats.total).toBe(12)
    expect(stats.active + stats.contactPending + stats.archived).toBe(stats.total)
    expect(stats).toEqual({ total: 12, active: 7, contactPending: 3, archived: 2 })
  })

  it('管理状态变化后统计同步更新', () => {
    const next = setManagementStatus(demoPatients, ['DEMO-P103'], 'archived')
    expect(computePatientStats(next)).toEqual({ total: 12, active: 6, contactPending: 3, archived: 3 })
  })
})

describe('新增患者数据校验', () => {
  it('必填与年龄格式校验', () => {
    expect(validateNewPatient(draft)).toEqual({})
    expect(validateNewPatient({ ...draft, name: '  ' }).name).toBeTruthy()
    expect(validateNewPatient({ ...draft, age: 'abc' }).age).toBeTruthy()
    expect(validateNewPatient({ ...draft, age: '121' }).age).toBeTruthy()
    expect(validateNewPatient({ ...draft, age: '-1' }).age).toBeTruthy()
    expect(validateNewPatient({ ...draft, gender: '' }).gender).toBeTruthy()
  })
})

describe('患者编号生成', () => {
  it('取最大序号加一并补零', () => {
    expect(nextPatientCode(demoPatients)).toBe('DEMO-P141')
    expect(nextPatientCode([])).toBe('DEMO-P001')
    const created = createPatient(draft, nextPatientCode(demoPatients), '2026-11-08T10:00')
    expect(nextPatientCode([...demoPatients, created])).toBe('DEMO-P142')
  })

  it('创建结果带建档日期与最近活动时间', () => {
    const created = createPatient(draft, 'DEMO-P141', '2026-11-08T10:00')
    expect(created.createdAt).toBe('2026-11-08')
    expect(created.lastActivityAt).toBe('2026-11-08T10:00')
    expect(created.contactPhone).toBeUndefined()
  })
})

describe('批量管理', () => {
  it('批量分配医生只改选中患者', () => {
    const next = assignDoctor(demoPatients, ['DEMO-P103', 'DEMO-P118'], '演示医生 丁')
    expect(next.find(p => p.id === 'DEMO-P103')?.responsibleDoctor).toBe('演示医生 丁')
    expect(next.find(p => p.id === 'DEMO-P118')?.responsibleDoctor).toBe('演示医生 丁')
    expect(next.find(p => p.id === 'DEMO-P121')?.responsibleDoctor).toBe('演示医生 乙')
  })

  it('批量调整管理状态只改选中患者', () => {
    const next = setManagementStatus(demoPatients, ['DEMO-P121'], 'archived')
    expect(next.find(p => p.id === 'DEMO-P121')?.managementStatus).toBe('archived')
    expect(next.find(p => p.id === 'DEMO-P103')?.managementStatus).toBe('active')
  })

  it('筛选变化后清理不再适用的选择', () => {
    const visible = filterPatients(demoPatients, { ...emptyPatientFilter, statuses: ['archived'] })
    expect(pruneSelection(['DEMO-P103', 'DEMO-P119'], visible)).toEqual(['DEMO-P119'])
  })
})

describe('排序与分页', () => {
  it('默认按最近活动倒序且排序稳定', () => {
    const sorted = sortPatients(demoPatients)
    expect(sorted[0].patientCode).toBe('DEMO-P103')
    expect(sorted[sorted.length - 1].patientCode).toBe('DEMO-P129')
    const tied: DemoPatient[] = [
      { ...byCode('DEMO-P103'), id: 'B', patientCode: 'DEMO-P902', lastActivityAt: '2026-11-01T09:00' },
      { ...byCode('DEMO-P103'), id: 'A', patientCode: 'DEMO-P901', lastActivityAt: '2026-11-01T09:00' }
    ]
    expect(sortPatients(tied).map(p => p.patientCode)).toEqual(['DEMO-P901', 'DEMO-P902'])
  })

  it('分页越界时收敛到合法页', () => {
    const page = paginatePatients(demoPatients, 99, 8)
    expect(page.page).toBe(2)
    expect(page.pageCount).toBe(2)
    expect(page.items.length).toBe(4)
    expect(paginatePatients([], 1, 8)).toMatchObject({ page: 1, pageCount: 1, total: 0 })
  })
})

describe('最近访问去重与排序', () => {
  it('同一患者只保留一次并置顶，最多五条', () => {
    let visits = recordVisit([], 'DEMO-P103', '2026-11-08T09:00')
    visits = recordVisit(visits, 'DEMO-P118', '2026-11-08T09:10')
    visits = recordVisit(visits, 'DEMO-P103', '2026-11-08T09:20')
    expect(visits.map(v => v.patientId)).toEqual(['DEMO-P103', 'DEMO-P118'])
    expect(visits[0].at).toBe('2026-11-08T09:20')
    let many = visits
    for (const id of ['DEMO-P121', 'DEMO-P090', 'DEMO-P125', 'DEMO-P134']) many = recordVisit(many, id, '2026-11-08T10:00')
    expect(many.length).toBe(5)
    expect(many[0].patientId).toBe('DEMO-P134')
    expect(many.some(v => v.patientId === 'DEMO-P118')).toBe(false)
  })

  it('访问标签按相对时间表达', () => {
    expect(formatVisitLabel('2026-11-08T10:00', '2026-11-08T10:00')).toBe('刚刚')
    expect(formatVisitLabel('2026-11-08T09:30', '2026-11-08T10:00')).toBe('30 分钟前')
    expect(formatVisitLabel('2026-11-08T08:00', '2026-11-08T10:00')).toBe('今天 08:00')
    expect(formatVisitLabel('2026-11-07T08:00', '2026-11-08T10:00')).toBe('11-07 08:00')
  })
})

describe('时间轴排序与档案缺失', () => {
  it('按实际发生时间倒序，不强制阶段顺序', () => {
    const events = timelineForPatient(demoTimelineEvents, 'DEMO-P112')
    expect(events.map(e => e.id)).toEqual(['E26', 'E25', 'E24', 'E23'])
    expect(events.map(e => e.businessStage)).toEqual(['on', 'on', 'pre', 'pre'])
  })

  it('阶段子集与空档案处理', () => {
    expect(eventsForStage(demoTimelineEvents, 'DEMO-P129', 'on')).toEqual([])
    expect(eventsForStage(demoTimelineEvents, 'DEMO-P129', 'post').length).toBe(2)
    expect(timelineForPatient(demoTimelineEvents, 'DEMO-P999')).toEqual([])
    expect(sortTimeline(demoTimelineEvents)[0].id).toBe('E04')
  })

  it('无时间轴记录的患者返回空列表', () => {
    expect(timelineForPatient(demoTimelineEvents, 'DEMO-P082')).toEqual([])
  })
})
