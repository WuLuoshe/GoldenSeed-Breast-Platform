// 患者演示状态的轻量跨路由共享 store（第三批）。
//
// 采用模块级外部 store + useSyncExternalStore，不引入新的状态管理库：
// 患者中心、新增建档、患者档案与首页最近访问读取同一份快照。
// 状态只存在于内存中，刷新即恢复初始演示数据；不写入 localStorage，
// 也不写入任何真实个人信息。

import { useSyncExternalStore } from 'react'
import { demoPatients, demoTimelineEvents } from '../data/patientsDemo'
import type { DemoPatient, DemoTimelineEvent } from '../data/patientsDemo'
import {
  assignDoctor,
  createPatient,
  nextPatientCode,
  recordVisit,
  setManagementStatus
} from './patientCenterModel'
import type { NewPatientDraft, VisitEntry } from './patientCenterModel'

export type PatientStoreState = {
  readonly patients: readonly DemoPatient[]
  readonly visits: readonly VisitEntry[]
}

/** 本地时间、无时区后缀的 YYYY-MM-DDTHH:mm，与演示数据格式一致。 */
export function nowLocalIso(date: Date = new Date()): string {
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

let state: PatientStoreState = { patients: demoPatients, visits: [] }
const listeners = new Set<() => void>()

function setState(next: PatientStoreState): void {
  state = next
  listeners.forEach(listener => listener())
}

export const patientStore = {
  subscribe(listener: () => void): () => void {
    listeners.add(listener)
    return () => {
      listeners.delete(listener)
    }
  },
  get(): PatientStoreState {
    return state
  },
  /** 时间轴为不可变演示医学事件，store 只读提供，不接受修改。 */
  getTimeline(): readonly DemoTimelineEvent[] {
    return demoTimelineEvents
  },
  addPatient(draft: NewPatientDraft): DemoPatient {
    const code = nextPatientCode(state.patients)
    const patient = createPatient(draft, code, nowLocalIso())
    setState({ ...state, patients: [...state.patients, patient] })
    return patient
  },
  assignDoctor(ids: readonly string[], doctor: string): void {
    setState({ ...state, patients: assignDoctor(state.patients, ids, doctor) })
  },
  setManagementStatus(ids: readonly string[], status: Parameters<typeof setManagementStatus>[2]): void {
    setState({ ...state, patients: setManagementStatus(state.patients, ids, status) })
  },
  recordVisit(patientId: string, at: string = nowLocalIso()): void {
    setState({ ...state, visits: recordVisit(state.visits, patientId, at) })
  }
}

/** 仅测试使用：恢复初始演示数据与空访问记录。 */
export function resetPatientStore(): void {
  setState({ patients: demoPatients, visits: [] })
}

export function usePatientStore(): PatientStoreState {
  return useSyncExternalStore(patientStore.subscribe, patientStore.get, patientStore.get)
}
