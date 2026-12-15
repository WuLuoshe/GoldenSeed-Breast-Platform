import { Link } from 'react-router-dom'
import { ArrowRight, Heartbeat, Scan, Files } from '@phosphor-icons/react'
export default function MedicalVisual({
  compact = false
}: {
  compact?: boolean
}) {
  return (
    <div
      className={
        'medical-visual breast-visual' + (compact ? ' visual-compact' : '')
      }
    >
      <div className="visual-label">
        <span className="status-dot" />
        乳腺肿瘤全程管理<span className="visual-demo">软件流程示意</span>
      </div>
      <div className="bw-breast-art">
        <img
          className="breast-education-image"
          src="/assets/breast-anatomy.svg"
          alt="乳腺组织结构教育示意图"
        />
      </div>
      {!compact && (
        <>
          <Link to="/care/screening" className="floating-card floating-screen">
            <span className="float-icon">
              <Scan size={23} />
            </span>
            <span>
              <strong>检查与诊断评估</strong>
              <small>资料登记 · 医生复核</small>
            </span>
          </Link>
          <Link to="/care/diagnosis" className="floating-card floating-ct">
            <span className="float-icon">
              <Files size={23} />
            </span>
            <span>
              <strong>良恶性分流管理</strong>
              <small>临床字段 · 诊疗记录</small>
            </span>
            <ArrowRight size={16} />
          </Link>
          <Link
            to="/care/rehabilitation"
            className="floating-card floating-recovery"
          >
            <span className="float-icon">
              <Heartbeat size={23} />
            </span>
            <span>
              <strong>随访与康复</strong>
              <small>患者反馈 · 医生复评</small>
            </span>
          </Link>
        </>
      )}
      <div className="visual-bottom">
        <span>乳腺教育示意 · 诊断由医生核实</span>
      </div>
    </div>
  )
}
