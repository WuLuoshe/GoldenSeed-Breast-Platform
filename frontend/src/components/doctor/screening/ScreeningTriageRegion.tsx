import { Info } from '@phosphor-icons/react'
import { screeningTriageNotice } from '../../../data/screeningDemo'

// 区域 04：多模态辅助分诊。纯结构预留，槽位只读；
// 输入分组名称取自后端 rules.py 的既有契约（image_risk / symptom / history），标注未接入。
export default function ScreeningTriageRegion() {
  const slots = [
    { id: 'image_risk', label: '影像风险（后端契约字段）' },
    { id: 'symptom', label: '症状（后端契约字段）' },
    { id: 'history', label: '病史（后端契约字段）' },
    { id: 'level', label: '分诊等级（routine / priority / urgent）' }
  ]
  return (
    <div className="dw-sc__frame">
      {slots.map(slot => (
        <p className="dw-sc__frame-row" key={slot.id}>
          <span>{slot.label}</span>
          <span>未接入</span>
        </p>
      ))}
      <p className="dw-note">
        <Info size={18} aria-hidden="true" />
        {screeningTriageNotice}
      </p>
    </div>
  )
}
