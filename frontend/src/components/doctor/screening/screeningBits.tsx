import { CheckCircle, ClockAfternoon, CubeTransparent, FileArrowUp } from '@phosphor-icons/react'
import type { Icon } from '@phosphor-icons/react'
import { AI_MODEL_NOT_CONNECTED, reviewStatusLabels, screeningStatusLabels } from '../../../data/screeningDemo'
import type { ReviewStatus, ScreeningRecordStatus } from '../../../data/screeningDemo'

// 筛查列表与详情共用的状态标记：始终「文字 + 图标」双重表达，不只依赖颜色。

const statusIcons: Record<ScreeningRecordStatus, Icon> = {
  registered: FileArrowUp,
  assessed: CheckCircle
}

const reviewIcons: Record<ReviewStatus, Icon> = {
  pending: ClockAfternoon,
  reviewed: CheckCircle
}

export function RecordStatusBadge({ status }: { status: ScreeningRecordStatus }) {
  const StatusIcon = statusIcons[status]
  return (
    <span className={`dw-sc__badge dw-sc__badge--${status}`}>
      <StatusIcon size={14} aria-hidden="true" />
      {screeningStatusLabels[status]}
    </span>
  )
}

export function ReviewStatusBadge({ status }: { status: ReviewStatus }) {
  const ReviewIcon = reviewIcons[status]
  return (
    <span className={`dw-sc__badge dw-sc__badge--review-${status}`}>
      <ReviewIcon size={14} aria-hidden="true" />
      {reviewStatusLabels[status]}
    </span>
  )
}

export function AiStateBadge() {
  return (
    <span className="dw-sc__badge dw-sc__badge--ai">
      <CubeTransparent size={14} aria-hidden="true" />
      {AI_MODEL_NOT_CONNECTED}
    </span>
  )
}
