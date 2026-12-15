import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CaretDown, ClockAfternoon, User } from '@phosphor-icons/react'
import type { DemoPatient } from '../../../data/patientsDemo'
import { doctorPatientRecordPath } from '../../../data/doctorNavMeta'
import { formatVisitLabel } from '../../../services/patientCenterModel'
import type { VisitEntry } from '../../../services/patientCenterModel'
import { nowLocalIso } from '../../../services/patientStore'
import { PatientStageTags } from './patientBits'

type Props = {
  visits: readonly VisitEntry[]
  patients: readonly DemoPatient[]
}

const NARROW_QUERY = '(max-width: 768px)'

function prefersCollapsed(): boolean {
  return typeof window !== 'undefined'
    && typeof window.matchMedia === 'function'
    && window.matchMedia(NARROW_QUERY).matches
}

// 最近访问患者：桌面默认展开、窄屏默认收起；用户手动开合后不再被视口覆盖。
// 访问记录由患者档案页写入共享 store，同一患者只出现一次并置顶。
export default function PatientRecentVisits({ visits, patients }: Props) {
  const [userChoice, setUserChoice] = useState<boolean | null>(null)
  const [narrow, setNarrow] = useState(prefersCollapsed)

  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return
    const list = window.matchMedia(NARROW_QUERY)
    const onChange = () => setNarrow(list.matches)
    list.addEventListener('change', onChange)
    return () => list.removeEventListener('change', onChange)
  }, [])

  const open = userChoice ?? !narrow
  const now = nowLocalIso()
  const rows = visits
    .map(visit => ({ visit, patient: patients.find(item => item.id === visit.patientId) }))
    .filter((row): row is { visit: VisitEntry; patient: DemoPatient } => row.patient !== undefined)

  return (
    <section className="dw-panel dw-pc__recent" aria-labelledby="dw-pc-recent-title">
      <h2 className="dw-panel-title" id="dw-pc-recent-title">
        <button type="button" className="dw-pc__recent-toggle" aria-expanded={open} aria-controls="dw-pc-recent-panel" onClick={() => setUserChoice(!open)}>
          最近访问患者
          <CaretDown size={16} aria-hidden="true" className={open ? 'is-open' : undefined} />
        </button>
      </h2>
      <div className="dw-pc__recent-body" id="dw-pc-recent-panel" hidden={!open}>
        {rows.length === 0 ? (
          <p className="dw-caption">
            <ClockAfternoon size={16} aria-hidden="true" />
            还没有访问记录。打开任意患者档案后，这里会显示最近访问的 5 位患者。
          </p>
        ) : (
          <ul>
            {rows.map(({ visit, patient }) => (
              <li className="dw-pc__recent-item" key={visit.patientId}>
                <span className="dw-pc__recent-avatar" aria-hidden="true"><User size={17} /></span>
                <div className="dw-pc__recent-main">
                  <Link className="dw-pc__recent-name" to={doctorPatientRecordPath(visit.patientId)}>{patient.name}</Link>
                  <p className="dw-pc__recent-meta">
                    <span>{patient.patientCode}</span>
                    <PatientStageTags stages={patient.businessStages} />
                  </p>
                </div>
                <span className="dw-pc__recent-visit">{formatVisitLabel(visit.at, now)}</span>
              </li>
            ))}
          </ul>
        )}
        <p className="dw-caption">均为虚构演示患者；访问记录只保存在本次演示会话中。</p>
      </div>
    </section>
  )
}
