import { beforeEach, describe, expect, it } from 'vitest'
import { demoPatients } from '../src/data/patientsDemo'
import { computePatientStats } from '../src/services/patientCenterModel'
import type { NewPatientDraft } from '../src/services/patientCenterModel'
import { patientStore, resetPatientStore } from '../src/services/patientStore'

const draft: NewPatientDraft = {
  name: '演示患者 新增',
  age: '39',
  gender: '男',
  stages: ['pre', 'on'],
  doctor: '演示医生 丙',
  status: 'contact-pending',
  phone: '139-0000-0000（演示）',
  note: '测试备注'
}

beforeEach(() => {
  resetPatientStore()
})

describe('patientStore 跨路由共享状态', () => {
  it('新增患者后目录、统计与编号同步更新', () => {
    const created = patientStore.addPatient(draft)
    expect(created.patientCode).toBe('DEMO-P141')
    const state = patientStore.get()
    expect(state.patients.length).toBe(demoPatients.length + 1)
    expect(state.patients.some(p => p.id === 'DEMO-P141')).toBe(true)
    expect(computePatientStats(state.patients).contactPending).toBe(4)
    expect(state.patients.find(p => p.id === 'DEMO-P141')?.contactPhone).toBe('139-0000-0000（演示）')
  })

  it('订阅者在变更后收到通知', () => {
    let calls = 0
    const unsubscribe = patientStore.subscribe(() => {
      calls += 1
    })
    patientStore.assignDoctor(['DEMO-P103'], '演示医生 乙')
    patientStore.setManagementStatus(['DEMO-P103'], 'archived')
    unsubscribe()
    patientStore.recordVisit('DEMO-P103', '2026-11-08T10:00')
    expect(calls).toBe(2)
    expect(patientStore.get().visits.length).toBe(1)
  })

  it('批量操作不修改医学时间轴', () => {
    const before = patientStore.getTimeline()
    patientStore.setManagementStatus(['DEMO-P103'], 'archived')
    expect(patientStore.getTimeline()).toBe(before)
    expect(before.every(event => event.medicalReview === undefined || event.medicalReview === '未接入')).toBe(true)
  })

  it('最近访问记录去重并置顶', () => {
    patientStore.recordVisit('DEMO-P103', '2026-11-08T09:00')
    patientStore.recordVisit('DEMO-P118', '2026-11-08T09:10')
    patientStore.recordVisit('DEMO-P103', '2026-11-08T09:20')
    expect(patientStore.get().visits.map(v => v.patientId)).toEqual(['DEMO-P103', 'DEMO-P118'])
  })

  it('reset 后恢复初始演示数据', () => {
    patientStore.addPatient(draft)
    resetPatientStore()
    expect(patientStore.get().patients.length).toBe(demoPatients.length)
    expect(patientStore.get().visits).toEqual([])
  })
})
