import { Link } from 'react-router-dom'
import { ArrowRight, CheckCircle, Info } from '@phosphor-icons/react'
import { careModules } from '../../data/content'
import { doctorModuleLabel, doctorModulePath } from '../../data/doctorNavMeta'
import type { DoctorModuleId } from '../../data/doctorNavMeta'

type ModuleInfo = { summary: string; detail?: string; reserved: string[] }

// 全周期三项沿用 content.ts 中该业务的说明文案，保持门户与工作台口径一致。
function careInfo(slug: 'screening' | 'diagnosis' | 'rehabilitation'): ModuleInfo {
  const module = careModules.find(item => item.slug === slug)
  const tags: readonly string[] = module ? module.tags : []
  return {
    summary: module?.description ?? '该业务模块尚在规划中。',
    detail: module?.detail,
    reserved: tags.map(tag => `预留方向：${tag}`)
  }
}

const moduleInfo: Record<DoctorModuleId, ModuleInfo> = {
  patients: {
    summary: '患者中心将用于集中查看患者与全周期记录。当前尚未建设，不提供患者档案或详情。',
    reserved: ['患者列表与检索', '全周期档案视图', '档案与各业务记录的关联']
  },
  screening: careInfo('screening'),
  diagnosis: careInfo('diagnosis'),
  rehabilitation: careInfo('rehabilitation'),
  'imaging-reports': {
    summary: '影像与报告将用于承接影像资料与检查报告的协同。真实影像与报告数据尚未接入。',
    reserved: ['影像资料查看入口', '检查报告状态', '与医学影像工作人员的协同']
  },
  messages: {
    summary: '消息通知尚未接入真实通知服务，因此工作台不显示未读数量。',
    reserved: ['待办与随访提醒', '检查报告状态更新', '系统公告']
  },
  settings: {
    summary: '系统设置尚未开放。',
    reserved: ['个人偏好', '通知偏好', '演示数据说明']
  }
}

export default function ModulePlaceholder({ moduleId }: { moduleId: DoctorModuleId }) {
  const label = doctorModuleLabel(moduleId)
  const info = moduleInfo[moduleId]
  return (
    <section className="dw-panel dw-placeholder" aria-labelledby="dw-placeholder-title">
      <div className="dw-placeholder-head">
        <span className="dw-planned-tag">规划中</span>
        <h1 className="dw-page-title" id="dw-placeholder-title">{label}</h1>
      </div>
      <p className="dw-placeholder-summary">{info.summary}</p>
      {info.detail && <p className="dw-placeholder-detail">{info.detail}</p>}
      {info.reserved.length > 0 && (
        <div className="dw-placeholder-reserved">
          <h2 className="dw-panel-title">下一阶段预留</h2>
          <ul>
            {info.reserved.map(item => <li key={item}><CheckCircle size={18} aria-hidden="true" />{item}</li>)}
          </ul>
        </div>
      )}
      <div className="dw-placeholder-actions">
        <Link className="button" to={doctorModulePath(null)}>返回工作台 <ArrowRight size={17} aria-hidden="true" /></Link>
      </div>
      <p className="dw-note"><Info size={18} aria-hidden="true" />本页是规划中说明，未接入真实数据、医学模型或患者记录。</p>
    </section>
  )
}
