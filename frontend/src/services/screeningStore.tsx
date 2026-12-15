// 筛查记录的轻量跨路由共享 store（第四批），与第三批 patientStore 同构：
// 模块级外部 store + useSyncExternalStore，不引入新的状态管理库。
// 状态只存在于内存中，刷新即恢复种子记录；不写入 localStorage，也不写入真实个人信息。
//
// 患者目录仍由 patientStore 唯一持有：本 store 只保存筛查记录、影像引用与审核记录，
// 不复制患者姓名、编号或档案（任务书 P6 数据原则 1）。

import { useSyncExternalStore } from 'react'
import { demoScreeningRecords } from '../data/screeningDemo'
import type { ScreeningImageAsset, ScreeningRecord } from '../data/screeningDemo'
import { createScreeningRecord, nextScreeningCode, saveReview } from './screeningModel'
import type { NewScreeningDraft, ReviewInput } from './screeningModel'

export type ScreeningStoreState = {
  readonly records: readonly ScreeningRecord[]
}

let state: ScreeningStoreState = { records: demoScreeningRecords }
const listeners = new Set<() => void>()

function setState(next: ScreeningStoreState): void {
  state = next
  listeners.forEach(listener => listener())
}

export const screeningStore = {
  subscribe(listener: () => void): () => void {
    listeners.add(listener)
    return () => {
      listeners.delete(listener)
    }
  },
  get(): ScreeningStoreState {
    return state
  },
  addRecord(draft: NewScreeningDraft, images: readonly ScreeningImageAsset[]): ScreeningRecord {
    const record = createScreeningRecord(draft, images, nextScreeningCode(state.records))
    setState({ records: [...state.records, record] })
    return record
  },
  saveReview(recordId: string, input: ReviewInput): void {
    setState({
      records: state.records.map(record => (record.id === recordId ? saveReview(record, input) : record))
    })
  }
}

/** 仅测试使用：恢复种子记录。 */
export function resetScreeningStore(): void {
  setState({ records: demoScreeningRecords })
}

export function useScreeningStore(): ScreeningStoreState {
  return useSyncExternalStore(screeningStore.subscribe, screeningStore.get, screeningStore.get)
}
