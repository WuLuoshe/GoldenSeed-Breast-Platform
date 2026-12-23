import { Link } from 'react-router-dom'
import { Panel } from '../../components/patient/PatientUi'
import { CopilotVisibilitySwitch } from '../../components/agent/CopilotVisibility'
import { roles } from '../../layouts/workflowConfig'
import { useWorkflow } from '../../layouts/PatientLayout'

export default function Account() {
  const { session, favorite, patientBase, logout } = useWorkflow()
  return (
    <>
      <Panel title="个人中心">
        <dl className="pt-details">
          <div>
            <dt>当前身份</dt>
            <dd>{roles[session.role]}</dd>
          </div>
          <div>
            <dt>数据来源</dt>
            <dd>本地虚构病例 / 软件工作流演示</dd>
          </div>
          <div>
            <dt>我的收藏</dt>
            <dd>{favorite.length} 篇资料，保存在当前浏览器</dd>
          </div>
        </dl>
        <div className="pt-actions">
          <Link className="button button-secondary" to={patientBase + 'profile'}>
            健康档案
          </Link>
          <Link className="button button-secondary" to={patientBase + 'timeline'}>
            诊疗时间线
          </Link>
          <button className="button button-secondary" onClick={logout}>
            退出当前账号
          </button>
        </div>
      </Panel>
      <Panel title="隐私与权限">
        <p>
          患者只能访问自身档案，临床字段和医生计划仅由授权医生维护。会话过期后需要重新登录。请使用虚构资料演示。
        </p>
      </Panel>
      <Panel title="助手显示">
        <CopilotVisibilitySwitch />
      </Panel>
    </>
  )
}
