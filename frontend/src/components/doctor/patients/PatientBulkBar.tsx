import { useState } from 'react'
import { UserSwitch, X, Warning } from '@phosphor-icons/react'
import { managementStatusLabels } from '../../../data/patientsDemo'
import type { ManagementStatusId } from '../../../data/patientsDemo'

type Props = {
  selectedCount: number
  doctors: readonly string[]
  onAssign: (doctor: string) => void
  onSetStatus: (status: ManagementStatusId) => void
  onClear: () => void
}

const statusOrder: readonly ManagementStatusId[] = ['active', 'contact-pending', 'archived']

// 批量管理首版只做两项：分配负责医生、调整管理状态（任务书 8.2）。
// 归档用行内二次确认，不弹模态框。
export default function PatientBulkBar({ selectedCount, doctors, onAssign, onSetStatus, onClear }: Props) {
  const [doctor, setDoctor] = useState(doctors[0])
  const [status, setStatus] = useState<ManagementStatusId>('active')
  const [confirming, setConfirming] = useState(false)

  if (selectedCount === 0) return null

  function requestStatusChange() {
    if (status === 'archived' && !confirming) {
      setConfirming(true)
      return
    }
    setConfirming(false)
    onSetStatus(status)
  }

  return (
    <section className="dw-panel dw-pc__bulk" aria-label="批量管理">
      <p className="dw-pc__bulk-count" role="status">已选择 {selectedCount} 位患者</p>
      <div className="dw-pc__bulk-actions">
        <label className="dw-pc__field">
          <span>负责医生</span>
          <select value={doctor} onChange={event => setDoctor(event.target.value)}>
            {doctors.map(item => <option key={item} value={item}>{item}</option>)}
          </select>
        </label>
        <button type="button" className="button" onClick={() => onAssign(doctor)}>
          <UserSwitch size={16} aria-hidden="true" />
          批量分配医生
        </button>
        <label className="dw-pc__field">
          <span>管理状态</span>
          <select value={status} onChange={event => setStatus(event.target.value as ManagementStatusId)}>
            {statusOrder.map(item => <option key={item} value={item}>{managementStatusLabels[item]}</option>)}
          </select>
        </label>
        <button type="button" className="button button-secondary" onClick={requestStatusChange}>调整管理状态</button>
        <button type="button" className="text-button" onClick={onClear}>
          <X size={15} aria-hidden="true" />
          取消选择
        </button>
      </div>
      {confirming && (
        <div className="dw-pc__bulk-confirm" role="alert">
          <p><Warning size={16} aria-hidden="true" />确认将 {selectedCount} 位患者调整为已归档？归档只修改演示管理状态，不删除任何记录。</p>
          <div className="dw-pc__bulk-confirm-actions">
            <button type="button" className="button" onClick={() => { setConfirming(false); onSetStatus('archived') }}>确认归档</button>
            <button type="button" className="button button-secondary" onClick={() => setConfirming(false)}>取消</button>
          </div>
        </div>
      )}
      <p className="dw-caption">批量操作仅修改本地演示管理资料；不提供批量删除，也不修改医学记录。</p>
    </section>
  )
}
