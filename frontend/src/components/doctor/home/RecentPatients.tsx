import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CaretDown, Info, User } from '@phosphor-icons/react'
import {
  careStageFullLabels,
  doctorRecentPatients,
  patientArchiveUnavailableNotice
} from '../../../data/doctorHomeDemo'
import { stageIcons } from './doctorHomeIcons'
import { doctorPatientRecordPath } from '../../../data/doctorNavMeta'
import { usePatientStore } from '../../../services/patientStore'

const NARROW_QUERY = '(max-width: 768px)'

function prefersCollapsed(): boolean {
  return typeof window !== 'undefined'
    && typeof window.matchMedia === 'function'
    && window.matchMedia(NARROW_QUERY).matches
}

// 可折叠的最近访问患者。桌面默认展开、窄屏默认收起；
// 一旦用户手动开合，后续视口变化不再覆盖他的选择（任务书 7.3）。
export default function RecentPatients() {
  const [userChoice, setUserChoice] = useState<boolean | null>(null)
  const [narrow, setNarrow] = useState(prefersCollapsed)
  const [notice, setNotice] = useState<string | null>(null)
  const { patients } = usePatientStore()

  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return
    const list = window.matchMedia(NARROW_QUERY)
    const onChange = () => setNarrow(list.matches)
    list.addEventListener('change', onChange)
    return () => list.removeEventListener('change', onChange)
  }, [])

  const open = userChoice ?? !narrow
  const headingId = 'dw-home-recent-title'
  const panelId = 'dw-home-recent-panel'

  return (
    <section className="dw-panel dw-home__recent" aria-labelledby={headingId}>
      <h2 className="dw-panel-title" id={headingId}>
        <button
          type="button"
          className="dw-home__recent-toggle"
          aria-expanded={open}
          aria-controls={panelId}
          onClick={() => setUserChoice(!open)}
        >
          最近访问患者
          <CaretDown size={16} aria-hidden="true" className={open ? 'is-open' : undefined} />
        </button>
      </h2>

      <div className="dw-home__recent-body" id={panelId} hidden={!open}>
        {doctorRecentPatients.length === 0 ? (
          <p className="dw-caption">暂无最近访问记录。</p>
        ) : (
          <ul>
            {doctorRecentPatients.map(patient => {
              const StageIcon = stageIcons[patient.stage]
              const recordPath = patients.some(item => item.id === patient.patientId)
                ? doctorPatientRecordPath(patient.patientId)
                : null
              return (
                <li className="dw-home__recent-item" key={patient.patientId}>
                  <span className="dw-home__recent-avatar" aria-hidden="true"><User size={17} /></span>
                  <div className="dw-home__recent-main">
                    <p className="dw-home__recent-name">{patient.alias}</p>
                    <p className="dw-home__recent-meta">
                      <span>{patient.patientId}</span>
                      <span className="dw-home__recent-stage">
                        <StageIcon size={13} aria-hidden="true" />
                        {careStageFullLabels[patient.stage]}
                      </span>
                    </p>
                  </div>
                  <div className="dw-home__recent-side">
                    <span className="dw-home__recent-visit">{patient.lastVisitLabel}</span>
                    {recordPath ? (
                      <Link className="text-button dw-home__recent-action" to={recordPath}>查看档案</Link>
                    ) : (
                      <button
                        type="button"
                        className="text-button dw-home__recent-action"
                        onClick={() => setNotice(patientArchiveUnavailableNotice)}
                      >
                        查看档案
                      </button>
                    )}
                  </div>
                </li>
              )
            })}
          </ul>
        )}
        <p className="dw-caption">
          均为虚构演示患者，不含医学诊断。已建档的演示患者可直接打开档案。
        </p>
      </div>

      {/* 档案页尚未建设：不跳转、不改路由，只给一条轻量提示（任务书 7.4）。 */}
      <p className="dw-home__recent-notice" role="status" aria-live="polite">
        {notice && <><Info size={16} aria-hidden="true" />{notice}</>}
      </p>
    </section>
  )
}
