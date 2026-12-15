import { Info } from '@phosphor-icons/react'
import { AI_MODEL_NOT_CONNECTED, screeningAiNotice } from '../../../data/screeningDemo'

// 区域 02：AI 病变识别。后端 providers 全部 simulated=True、findings 恒为 []，
// 因此本批只呈现「未接入」状态与未来结果的结构占位，绝不补画预测框（医学数据边界 4）。
export default function ScreeningAiRegion() {
  return (
    <div className="dw-sc__frame">
      <p className="dw-sc__frame-row">
        <span>模型：{AI_MODEL_NOT_CONNECTED}</span>
        <span>预测结果：无</span>
      </p>
      <p className="dw-note">
        <Info size={18} aria-hidden="true" />
        {screeningAiNotice}
      </p>
      <ul className="dw-sc__legend" aria-label="三类数据来源图例（当前均无数据）">
        <li className="dw-sc__legend--training"><i aria-hidden="true" />人工训练标注：无数据</li>
        <li className="dw-sc__legend--ai"><i aria-hidden="true" />AI 自动预测：无数据</li>
        <li className="dw-sc__legend--clinician"><i aria-hidden="true" />医生人工标记：无数据</li>
      </ul>
    </div>
  )
}
