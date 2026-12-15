import { beforeEach, describe, expect, it } from 'vitest'
import { demoScreeningRecords } from '../src/data/screeningDemo'
import type { ScreeningImageAsset } from '../src/data/screeningDemo'
import { patientStore } from '../src/services/patientStore'
import { AI_MODEL_NOT_CONNECTED } from '../src/data/screeningDemo'
import { resetScreeningStore, screeningStore, useScreeningStore } from '../src/services/screeningStore'

const asset: ScreeningImageAsset = {
  id: 'IMG-T1',
  src: 'blob:demo',
  source: 'local-demo',
  fileName: 'demo.png',
  captureTime: '2026-11-08T09:00'
}

beforeEach(() => resetScreeningStore())

describe('筛查记录 store', () => {
  it('初始快照为六条种子记录', () => {
    expect(screeningStore.get().records).toHaveLength(6)
  })

  it('新增记录使用递增编号并进入快照', () => {
    const record = screeningStore.addRecord(
      { patientId: 'DEMO-P103', capturedAt: '2026-11-08T09:00', note: '演示' },
      [asset]
    )
    expect(record.id).toBe('DEMO-S107')
    expect(screeningStore.get().records).toHaveLength(7)
    expect(screeningStore.get().records[6].id).toBe('DEMO-S107')
  })

  it('新增记录不触碰患者目录', () => {
    const patientsBefore = patientStore.get().patients
    screeningStore.addRecord({ patientId: 'DEMO-P103', capturedAt: '2026-11-08T09:00', note: '' }, [asset])
    expect(patientStore.get().patients).toBe(patientsBefore)
    expect(patientStore.get().patients).toHaveLength(demoScreeningRecords.length * 2)
  })

  it('保存审核只更新审核字段且 AI 状态保持未接入', () => {
    screeningStore.saveReview('DEMO-S102', { note: '演示意见', actor: '演示医生 甲', at: '2026-11-08T10:30' })
    const record = screeningStore.get().records.find(item => item.id === 'DEMO-S102')!
    expect(record.review.status).toBe('reviewed')
    expect(record.review.log).toHaveLength(1)
    expect(record.aiState).toBe(AI_MODEL_NOT_CONNECTED)
  })

  it('旧快照在写入后保持不变', () => {
    const snapshot = screeningStore.get()
    screeningStore.addRecord({ patientId: 'DEMO-P125', capturedAt: '2026-11-08T09:30', note: '' }, [asset])
    expect(snapshot.records).toHaveLength(6)
  })

  it('useScreeningStore 导出供组件订阅', () => {
    expect(typeof useScreeningStore).toBe('function')
  })
})
