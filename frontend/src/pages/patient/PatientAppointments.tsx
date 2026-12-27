import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  CalendarCheck,
  ArrowRight,
  MapPin,
  UserCircle
} from '@phosphor-icons/react'
import { Panel, Empty } from '../../components/patient/PatientUi'
import { patientApi, dateTime } from '../../services/patientApi'
import type { Appointment, Doctor } from '../../services/patientApi'
import { usePatient } from '../../services/PatientContext'

export function appointmentSelection(catalog: Doctor[], hospital: string, department: string, doctorId: string) {
  const doctors = catalog.filter(
    (item) =>
      (hospital === 'all' || item.hospital === hospital) &&
      (department === 'all' || item.department === department)
  )
  return { doctors, doctor: doctors.find(item => item.id === doctorId) ?? doctors[0] }
}

export default function PatientAppointments() {
  const { data, catalog, busy, act } = usePatient()
  const { appointmentId } = useParams()
  const navigate = useNavigate()
  const [hospital, setHospital] = useState('all')
  const [department, setDepartment] = useState('all')
  const [doctorId, setDoctorId] = useState('')
  const [slot, setSlot] = useState('')
  const [tab, setTab] = useState('book')
  if (!data || !catalog) return null
  const { doctors, doctor } = appointmentSelection(catalog.doctors, hospital, department, doctorId)
  const detail = data.appointments.find((item) => item.id === appointmentId)
  async function book(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!doctor || !slot || busy) return
    const form = new FormData(event.currentTarget)
    const saved = await act(
      () =>
        patientApi<Appointment>('/appointments', 'POST', {
          doctor: doctor.id,
          slot,
          reason: form.get('reason')
        }),
      '演示预约已记录，未向真实医院挂号'
    )
    if (saved) navigate('/patient/appointments/' + saved.id)
  }
  async function cancel(id: string) {
    if (!window.confirm('确认取消这次本地演示预约？')) return
    await act(
      () => patientApi('/appointments/' + id + '/cancel', 'POST'),
      '预约已取消'
    )
  }
  if (appointmentId)
    return detail ? (
      <div className="pt-stack">
        <div className="pt-page-heading">
          <Link className="text-link" to="/patient/appointments">
            返回预约中心
          </Link>
          <h1>预约详情</h1>
        </div>
        <Panel
          title={
            catalog.doctors.find((item) => item.id === detail.doctor)
              ?.department
          }
        >
          <span className="pt-tag">
            {detail.status === 'booked' ? '已记录 · 演示预约' : '已取消'}
          </span>
          <dl className="pt-details">
            <div>
              <dt>医生</dt>
              <dd>
                {
                  catalog.doctors.find((item) => item.id === detail.doctor)
                    ?.name
                }
              </dd>
            </div>
            <div>
              <dt>医院</dt>
              <dd>
                {
                  catalog.doctors.find((item) => item.id === detail.doctor)
                    ?.hospital
                }
              </dd>
            </div>
            <div>
              <dt>时间</dt>
              <dd>{dateTime(detail.slot)}</dd>
            </div>
            <div>
              <dt>就诊说明</dt>
              <dd>{detail.reason}</dd>
            </div>
            <div>
              <dt>预约编号</dt>
              <dd>{detail.id}</dd>
            </div>
          </dl>
          <p className="pt-caption">
            当前仅验证本地预约流程，未连接医院挂号或支付服务。
          </p>
          {detail.status === 'booked' && (
            <button
              className="button button-secondary"
              disabled={busy}
              onClick={() => void cancel(detail.id)}
            >
              取消预约
            </button>
          )}
        </Panel>
      </div>
    ) : (
      <Empty
        title="预约不存在或无权访问"
        detail="请从我的预约中选择记录。"
        to="/patient/appointments"
        label="返回预约中心"
      />
    )
  return (
    <div className="pt-stack">
      <div className="pt-page-heading">
        <h1>连接适合您的专业关怀</h1>
        <p>选择科室、了解医生，再安排就诊时间。当前号源为本地演示。</p>
      </div>
      <div className="pt-tabs" role="tablist" aria-label="预约页面">
        <button
          role="tab"
          aria-selected={tab === 'book'}
          onClick={() => setTab('book')}
        >
          预约就诊
        </button>
        <button
          role="tab"
          aria-selected={tab === 'mine'}
          onClick={() => setTab('mine')}
        >
          我的预约 · {data.appointments.length}
        </button>
      </div>
      {tab === 'book' ? (
        <div className="pt-columns">
          <div className="pt-stack">
            <Panel title="医院与科室">
              <div className="pt-filters">
                <label>
                  医院
                  <select
                    value={hospital}
                    onChange={(event) => { setHospital(event.target.value); setSlot('') }}
                  >
                    <option value="all">全部医院</option>
                    {[
                      ...new Set(catalog.doctors.map((item) => item.hospital))
                    ].map((item) => (
                      <option key={item}>{item}</option>
                    ))}
                  </select>
                </label>
                <label>
                  科室
                  <select
                    value={department}
                    onChange={(event) => { setDepartment(event.target.value); setSlot('') }}
                  >
                    <option value="all">全部科室</option>
                    {catalog.doctors.map((item) => (
                      <option key={item.id}>{item.department}</option>
                    ))}
                  </select>
                </label>
              </div>
              <div className="pt-stack">
                {doctors.length ? (
                  doctors.map((item) => (
                    <button
                      className={
                        'pt-doctor-card ' +
                        (doctor?.id === item.id ? 'selected' : '')
                      }
                      key={item.id}
                      onClick={() => {
                        setDoctorId(item.id)
                        setSlot('')
                      }}
                      aria-pressed={doctor?.id === item.id}
                    >
                      <span className="pt-doctor-avatar">
                        <UserCircle size={38} />
                      </span>
                      <div>
                        <h3>{item.name}</h3>
                        <p>{item.title}</p>
                        <strong>{item.department}</strong>
                        <p>{item.specialty}</p>
                        <small>
                          <MapPin size={13} />
                          {item.hospital}
                        </small>
                      </div>
                      <ArrowRight size={18} />
                    </button>
                  ))
                ) : (
                  <Empty
                    title="暂无匹配科室"
                    detail="请调整医院或科室筛选条件。"
                  />
                )}
              </div>
            </Panel>
          </div>
          {doctor && <Panel title="医生详情与时间">
            <h3>{doctor.name}</h3>
            <span className="pt-tag">{doctor.department}</span>
            <p>{doctor.intro}</p>
            <p>专业方向 · {doctor.specialty}</p>
            <form className="pt-form" onSubmit={book}>
              <label>
                可预约时间
                <select
                  value={slot}
                  onChange={(event) => setSlot(event.target.value)}
                  required
                >
                  <option value="">请选择演示时间</option>
                  {catalog.slots.map((time) => (
                    <option value={time} key={time}>
                      {dateTime(time)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                就诊说明
                <textarea
                  name="reason"
                  required
                  maxLength={500}
                  placeholder="简要描述希望咨询的问题"
                />
              </label>
              <button className="button" disabled={busy || !slot}>
                <CalendarCheck size={18} />
                确认演示预约
              </button>
              <small>
                本地号源有冲突检查。重复提交同一预约会返回已有记录。
              </small>
            </form>
          </Panel>}
        </div>
      ) : (
        <Panel title="我的预约">
          {data.appointments.length ? (
            <div className="pt-stack">
              {data.appointments.map((item) => (
                <div className="pt-list-card" key={item.id}>
                  <div className="pt-between">
                    <h3>
                      {
                        catalog.doctors.find(
                          (doctor) => doctor.id === item.doctor
                        )?.department
                      }
                    </h3>
                    <span className="pt-tag">
                      {item.status === 'booked'
                        ? new Date(item.slot) < new Date()
                          ? '已过预约时间'
                          : '演示预约已记录'
                        : '已取消'}
                    </span>
                  </div>
                  <p>{dateTime(item.slot)}</p>
                  <div className="pt-actions">
                    <Link
                      className="text-link"
                      to={'/patient/appointments/' + item.id}
                    >
                      预约详情
                      <ArrowRight size={15} />
                    </Link>
                    {item.status === 'booked' && (
                      <button
                        className="pt-text-button"
                        disabled={busy}
                        onClick={() => void cancel(item.id)}
                      >
                        取消预约
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <Empty
              title="暂无预约记录"
              detail="选择医生与时间后，预约记录会保存在这里。"
            />
          )}
        </Panel>
      )}
    </div>
  )
}
