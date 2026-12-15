import { useState } from 'react'
import type { FormEvent } from 'react'
import { ArrowLeft, FloppyDisk } from '@phosphor-icons/react'
import { Link } from 'react-router-dom'
import { careStageFullLabels } from '../../../data/doctorHomeDemo'
import type { CareStageId } from '../../../data/doctorHomeDemo'
import { currentDemoDoctor, demoGenderOptions, managementStatusLabels } from '../../../data/patientsDemo'
import type { DemoGender, ManagementStatusId } from '../../../data/patientsDemo'
import { DOCTOR_PATIENTS_PATH } from '../../../data/doctorNavMeta'
import { validateNewPatient } from '../../../services/patientCenterModel'
import type { NewPatientDraft, NewPatientErrors } from '../../../services/patientCenterModel'

type Props = {
  doctors: readonly string[]
  nextCode: string
  onSubmit: (draft: NewPatientDraft) => void
}

const stageOrder: readonly CareStageId[] = ['pre', 'on', 'post']
const statusOrder: readonly ManagementStatusId[] = ['active', 'contact-pending', 'archived']

const emptyDraft: NewPatientDraft = {
  name: '',
  age: '',
  gender: '',
  stages: [],
  doctor: currentDemoDoctor,
  status: 'active',
  phone: '',
  note: ''
}

// 新增患者建档表单：独立页面、单页表单，不做多步骤向导（任务书 7）。
// 不收集身份证号与真实病历；手机号为可选演示字段，不调用任何真实短信。
export default function PatientForm({ doctors, nextCode, onSubmit }: Props) {
  const [draft, setDraft] = useState<NewPatientDraft>(emptyDraft)
  const [errors, setErrors] = useState<NewPatientErrors>({})
  const [confirming, setConfirming] = useState(false)

  function toggleStage(stage: CareStageId) {
    const stages = draft.stages.includes(stage) ? draft.stages.filter(item => item !== stage) : [...draft.stages, stage]
    setDraft({ ...draft, stages })
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    const nextErrors = validateNewPatient(draft)
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) return
    setConfirming(true)
  }

  return (
    <form className="dw-panel dw-pc__form" onSubmit={submit} noValidate>
      <div className="dw-pc__form-grid">
        <label className="dw-pc__field">
          <span>患者姓名 <em aria-hidden="true">*</em></span>
          <input
            value={draft.name}
            aria-invalid={errors.name ? true : undefined}
            aria-describedby={errors.name ? 'dw-pc-err-name' : undefined}
            onChange={event => setDraft({ ...draft, name: event.target.value })}
          />
          {errors.name && <p className="dw-pc__error" id="dw-pc-err-name" role="alert">{errors.name}</p>}
        </label>
        <label className="dw-pc__field">
          <span>年龄 <em aria-hidden="true">*</em></span>
          <input
            value={draft.age}
            inputMode="numeric"
            placeholder="0 - 120"
            aria-invalid={errors.age ? true : undefined}
            aria-describedby={errors.age ? 'dw-pc-err-age' : undefined}
            onChange={event => setDraft({ ...draft, age: event.target.value })}
          />
          {errors.age && <p className="dw-pc__error" id="dw-pc-err-age" role="alert">{errors.age}</p>}
        </label>
        <label className="dw-pc__field">
          <span>性别 <em aria-hidden="true">*</em></span>
          <select
            value={draft.gender}
            aria-invalid={errors.gender ? true : undefined}
            aria-describedby={errors.gender ? 'dw-pc-err-gender' : undefined}
            onChange={event => setDraft({ ...draft, gender: event.target.value as DemoGender | '' })}
          >
            <option value="">请选择</option>
            {demoGenderOptions.map(gender => <option key={gender} value={gender}>{gender}</option>)}
          </select>
          {errors.gender && <p className="dw-pc__error" id="dw-pc-err-gender" role="alert">{errors.gender}</p>}
        </label>
        <label className="dw-pc__field">
          <span>负责医生</span>
          <select value={draft.doctor} onChange={event => setDraft({ ...draft, doctor: event.target.value })}>
            {doctors.map(doctor => <option key={doctor} value={doctor}>{doctor}</option>)}
          </select>
        </label>
        <label className="dw-pc__field">
          <span>管理状态</span>
          <select value={draft.status} onChange={event => setDraft({ ...draft, status: event.target.value as ManagementStatusId })}>
            {statusOrder.map(status => <option key={status} value={status}>{managementStatusLabels[status]}</option>)}
          </select>
        </label>
        <label className="dw-pc__field">
          <span>联系手机号（可选）</span>
          <input
            value={draft.phone}
            placeholder="仅演示字段"
            onChange={event => setDraft({ ...draft, phone: event.target.value })}
          />
          <p className="dw-caption">仅保存为演示字段；本原型不发送短信，也不创建真实账号。</p>
        </label>
      </div>

      <fieldset className="dw-pc__field-set">
        <legend>业务阶段（可暂不选择）</legend>
        <div className="dw-pc__chips">
          {stageOrder.map(stage => (
            <button type="button" className="dw-pc__chip" key={stage} aria-pressed={draft.stages.includes(stage)} onClick={() => toggleStage(stage)}>
              {careStageFullLabels[stage]}
            </button>
          ))}
        </div>
      </fieldset>

      <label className="dw-pc__field dw-pc__field--wide">
        <span>管理备注（可选）</span>
        <textarea rows={3} value={draft.note} onChange={event => setDraft({ ...draft, note: event.target.value })} />
      </label>

      <p className="dw-caption">患者编号由系统自动生成，保存后为 {nextCode}。不收集身份证号与真实病历。</p>

      {confirming && (
        <div className="dw-pc__form-confirm" role="alert">
          <p>确认为「{draft.name.trim()}」创建演示档案（编号 {nextCode}）？创建后仅进入本地演示目录。</p>
          <div className="dw-pc__form-confirm-actions">
            <button type="button" className="button" onClick={() => onSubmit(draft)}>确认创建</button>
            <button type="button" className="button button-secondary" onClick={() => setConfirming(false)}>返回修改</button>
          </div>
        </div>
      )}

      <div className="dw-pc__form-actions">
        <button type="submit" className="button">
          <FloppyDisk size={17} aria-hidden="true" />
          保存并建档
        </button>
        <Link className="button button-secondary" to={DOCTOR_PATIENTS_PATH}>
          <ArrowLeft size={16} aria-hidden="true" />
          取消返回
        </Link>
      </div>
    </form>
  )
}
