// 医生工作台首页的图标映射。集中在此，避免同一个映射在五个组件里各写一遍。
// 只用项目已安装的 Phosphor（任务书 10.4），不混用 Emoji / Lucide / Material。

import {
  BellRinging,
  Brain,
  CheckCircle,
  Circle,
  CircleHalf,
  ClipboardText,
  Cube,
  FileImage,
  Heartbeat,
  PlusCircle,
  Scan
} from '@phosphor-icons/react'
import type { Icon } from '@phosphor-icons/react'
import type {
  ActivityTypeId,
  CareStageId,
  DemoTaskStatus,
  TaskKindId
} from '../../../data/doctorHomeDemo'

/** 业务阶段图标，与 content.ts 中 careModules 已有的三个图标一致。 */
export const stageIcons: Record<CareStageId, Icon> = {
  pre: Scan,
  on: Cube,
  post: Heartbeat
}

/** 待办类型图标，仅用于分类筛选按钮。 */
export const kindIcons: Record<TaskKindId, Icon> = {
  'ai-review': Brain,
  screening: Scan,
  followup: Heartbeat,
  'report-check': ClipboardText
}

/** 演示处理状态图标：空心圆 / 半圆 / 对勾（设计文档 2.4 第 1 层）。 */
export const statusIcons: Record<DemoTaskStatus, Icon> = {
  pending: Circle,
  'in-progress': CircleHalf,
  done: CheckCircle
}

/** 患者动态的事件类型图标，四类事件各不相同，避免混淆。 */
export const activityIcons: Record<ActivityTypeId, Icon> = {
  'screening-record': PlusCircle,
  'ai-followup': Brain,
  'report-status': FileImage,
  'followup-reminder': BellRinging
}
