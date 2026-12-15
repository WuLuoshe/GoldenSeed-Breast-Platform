import { describe, expect, it } from 'vitest'
import { demoPatients } from '../src/data/patientsDemo'
import {
  computeScreeningStats,
  createScreeningRecord,
  emptyScreeningFilter,
  filterScreeningRecords,
  isScreeningFilterActive,
  matchesScreeningFilter,
  nextScreeningCode,
  saveReview,
  sortScreeningRecords,
  trackingForPatient,
  TRACKING_NOT_MEASURED_NOTICE,
  validateNewScreening
} from '../src/services/screeningModel'
import type { NewScreeningDraft } from '../src/services/screeningModel'
import { demoScreeningRecords } from '../src/data/screeningDemo'
import type { ScreeningRecord } from '../src/data/screeningDemo'
import type { ScreeningImageAsset } from '../src/data/screeningDemo'
import { AI_MODEL_NOT_CONNECTED } from '../src/data/screeningDemo'

const asset = (id: string): ScreeningImageAsset => ({
  id,
  src: `/assets/${id}.png`,
  source: 'local-demo',
  fileName: `${id}.png`,
  captureTime: '2026-11-08T09:00'
})

// 期望值全部按种子数据手工推导：6 条记录 S101-S106，
// 采集时间 S106 11-08 08:40 > S102 11-07 09:40 > S103 11-06 16:05 > S104 11-06 14:02 > S101 11-06 09:20 > S105 10-15 11:00。

describe('筛查统计', () => {
  it('总数/待审核/已审核/涉及患者数由记录实时计算', () => {
    expect(computeScreeningStats(demoScreeningRecords)).toEqual({
      total: 6,
      pendingReview: 4,
      reviewed: 2,
      patientCount: 6
    })
  })
})

describe('搜索与筛选', () => {
  const patientById = new Map(demoPatients.map(patient => [patient.id, patient]))

  it('按患者姓名搜索', () => {
    const hits = filterScreeningRecords(demoScreeningRecords, demoPatients, { ...emptyScreeningFilter, query: '甲' })
    expect(hits.map(record => record.id)).toEqual(['DEMO-S101'])
  })

  it('按患者编号搜索且忽略大小写', () => {
    const hits = filterScreeningRecords(demoScreeningRecords, demoPatients, { ...emptyScreeningFilter, query: 'p125' })
    expect(hits.map(record => record.id)).toEqual(['DEMO-S102'])
  })

  it('按记录编号搜索', () => {
    const hits = filterScreeningRecords(demoScreeningRecords, demoPatients, { ...emptyScreeningFilter, query: 'DEMO-S104' })
    expect(hits.map(record => record.id)).toEqual(['DEMO-S104'])
  })

  it('筛查状态筛选', () => {
    const hits = filterScreeningRecords(demoScreeningRecords, demoPatients, { ...emptyScreeningFilter, statuses: ['registered'] })
    expect(hits.map(record => record.id).sort()).toEqual(['DEMO-S102', 'DEMO-S103', 'DEMO-S105'])
  })

  it('医生审核状态筛选', () => {
    const hits = filterScreeningRecords(demoScreeningRecords, demoPatients, { ...emptyScreeningFilter, reviews: ['reviewed'] })
    expect(hits.map(record => record.id).sort()).toEqual(['DEMO-S101', 'DEMO-S104'])
  })

  it('AI 状态筛选只含未接入一个真实取值', () => {
    const hits = filterScreeningRecords(demoScreeningRecords, demoPatients, { ...emptyScreeningFilter, aiStates: ['not-connected'] })
    expect(hits).toHaveLength(6)
  })

  it('状态与审核组合筛选共同生效', () => {
    const hits = filterScreeningRecords(demoScreeningRecords, demoPatients, {
      ...emptyScreeningFilter,
      statuses: ['registered'],
      reviews: ['pending']
    })
    expect(hits.map(record => record.id).sort()).toEqual(['DEMO-S102', 'DEMO-S103', 'DEMO-S105'])
  })

  it('默认按采集时间倒序、同时间以编号升序收尾', () => {
    const tied: ScreeningRecord[] = [
      { ...demoScreeningRecords[0], id: 'DEMO-S202', capturedAt: '2026-11-01T10:00' },
      { ...demoScreeningRecords[0], id: 'DEMO-S201', capturedAt: '2026-11-01T10:00' }
    ]
    expect(sortScreeningRecords(tied).map(record => record.id)).toEqual(['DEMO-S201', 'DEMO-S202'])
    expect(sortScreeningRecords(demoScreeningRecords).map(record => record.id)).toEqual([
      'DEMO-S106', 'DEMO-S102', 'DEMO-S103', 'DEMO-S104', 'DEMO-S101', 'DEMO-S105'
    ])
  })

  it('筛选激活判断', () => {
    expect(isScreeningFilterActive(emptyScreeningFilter)).toBe(false)
    expect(isScreeningFilterActive({ ...emptyScreeningFilter, query: '甲' })).toBe(true)
    expect(isScreeningFilterActive({ ...emptyScreeningFilter, reviews: ['pending'] })).toBe(true)
  })

  it('未知患者 ID 的记录不匹配姓名搜索', () => {
    const orphan: ScreeningRecord = { ...demoScreeningRecords[0], id: 'DEMO-S900', patientId: 'DEMO-P999' }
    expect(matchesScreeningFilter(orphan, patientById, { ...emptyScreeningFilter, query: '甲' })).toBe(false)
  })
})

describe('新建筛查记录校验与创建', () => {
  const validDraft: NewScreeningDraft = {
    patientId: 'DEMO-P103',
    capturedAt: '2026-11-08T09:00',
    note: '演示采集说明'
  }

  it('空草稿给出三个字段级错误', () => {
    const errors = validateNewScreening({ patientId: '', capturedAt: '', note: '' }, [], '2026-11-08T10:00')
    expect(Object.keys(errors).sort()).toEqual(['capturedAt', 'images', 'patientId'])
  })

  it('采集时间晚于当前时间被拒绝', () => {
    const errors = validateNewScreening(validDraft, [asset('I1')], '2026-11-08T08:00')
    expect(errors.capturedAt).toBeTruthy()
  })

  it('合法草稿无错误', () => {
    expect(validateNewScreening(validDraft, [asset('I1')], '2026-11-08T10:00')).toEqual({})
  })

  it('编号在已有最大值上递增', () => {
    expect(nextScreeningCode(demoScreeningRecords)).toBe('DEMO-S107')
  })

  it('创建结果携带演示审核初态与未接入 AI 状态', () => {
    const record = createScreeningRecord(validDraft, [asset('I1')], 'DEMO-S107')
    expect(record.id).toBe('DEMO-S107')
    expect(record.patientId).toBe('DEMO-P103')
    expect(record.review.status).toBe('pending')
    expect(record.review.log).toEqual([])
    expect(record.aiState).toBe(AI_MODEL_NOT_CONNECTED)
  })
})

describe('医生审核与 AI 状态隔离', () => {
  it('保存审核后状态流转且 AI 状态保持未接入', () => {
    const before = demoScreeningRecords.find(record => record.id === 'DEMO-S102')!
    const after = saveReview(before, { note: '演示审核意见', actor: '演示医生 甲', at: '2026-11-08T10:30' })
    expect(after.review.status).toBe('reviewed')
    expect(after.review.reviewer).toBe('演示医生 甲')
    expect(after.review.note).toBe('演示审核意见')
    expect(after.review.log).toHaveLength(1)
    expect(after.aiState).toBe(AI_MODEL_NOT_CONNECTED)
    expect(before.review.status).toBe('pending')
  })

  it('审核不修改原始影像与采集信息', () => {
    const before = demoScreeningRecords[0]
    const after = saveReview(before, { note: '意见', actor: '演示医生 乙', at: '2026-11-08T11:00' })
    expect(after.images).toBe(before.images)
    expect(after.capturedAt).toBe(before.capturedAt)
    expect(after.status).toBe(before.status)
  })
})

describe('病变动态追踪', () => {
  it('按患者聚合时点且明确未测量', () => {
    const tracking = trackingForPatient(demoScreeningRecords, 'DEMO-P103')
    expect(tracking.records.map(record => record.id)).toEqual(['DEMO-S101'])
    expect(tracking.measured).toBe(false)
    expect(TRACKING_NOT_MEASURED_NOTICE).toContain('未测量病灶变化，须由医生核实')
  })

  it('无记录患者返回空时点', () => {
    expect(trackingForPatient(demoScreeningRecords, 'DEMO-P090').records).toEqual([])
  })
})
