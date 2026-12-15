// 检查与诊断评估演示数据（第四批）。
// 全部为虚构演示资料：患者引用第三批 patientsDemo 的 DEMO-P 编号，不新建第二套患者体系；
// 影像仅指向公开教育素材或运行期本地演示文件，不含真实患者影像。
// 纯逻辑在 services/screeningModel.ts，跨路由共享状态在 services/screeningStore.tsx。

/**
 * AI 模型连接状态（不可变常量）。
 * 后端 providers 全部返回 simulated=True、findings 恒为 []，不存在真实模型输出；
 * 界面操作、状态推进都不得修改它（医学数据边界 3、4）。
 */
export const AI_MODEL_NOT_CONNECTED = '未接入'
export type AiModelState = typeof AI_MODEL_NOT_CONNECTED

/** 筛查记录状态，词表对齐后端 encounter.status。 */
export type ScreeningRecordStatus = 'registered' | 'assessed'

export const screeningStatusLabels: Record<ScreeningRecordStatus, string> = {
  registered: '已登记',
  assessed: '已评估'
}

/** 医生审核状态：中性工作流词汇，不携带医学诊断结论。 */
export type ReviewStatus = 'pending' | 'reviewed'

export const reviewStatusLabels: Record<ReviewStatus, string> = {
  pending: '待审核',
  reviewed: '已审核'
}

/** 影像来源：公开教育素材，或运行期选择的本地演示文件（不上传）。 */
export type ScreeningImageSource = 'public' | 'local-demo'

export const screeningImageSourceLabels: Record<ScreeningImageSource, string> = {
  public: '公开教育素材（演示）',
  'local-demo': '本地演示文件（未上传服务器）'
}

export type ScreeningImageAsset = {
  readonly id: string
  readonly src: string
  readonly source: ScreeningImageSource
  readonly fileName: string
  /** YYYY-MM-DDTHH:mm，与 patientsDemo 同口径。 */
  readonly captureTime: string
}

export type ReviewLogEntry = {
  readonly at: string
  readonly actor: string
  readonly action: string
}

export type ScreeningReview = {
  readonly status: ReviewStatus
  readonly reviewer: string | null
  readonly reviewedAt: string | null
  readonly note: string | null
  readonly log: readonly ReviewLogEntry[]
}

export type ScreeningRecord = {
  /** 演示记录编号，DEMO-S 系列，避免与患者编号 DEMO-P 冲突。 */
  readonly id: string
  /** 必须命中第三批患者目录。 */
  readonly patientId: string
  readonly status: ScreeningRecordStatus
  readonly capturedAt: string
  readonly note: string
  readonly images: readonly ScreeningImageAsset[]
  readonly aiState: AiModelState
  readonly review: ScreeningReview
}

export const screeningDemoNotice =
  '以下筛查记录与影像均为虚构演示数据；影像来自公开教育素材或本地演示文件，不含真实患者资料、临床诊断或治疗建议。'

export const screeningAiNotice =
  'AI 模型服务尚未接入。本区域不生成任何预测框、置信度、准确率或诊断结论。'

export const screeningTriageNotice =
  '多模态辅助分诊服务尚未接入。本区域不创造风险评分、医学分级或诊断建议。'

export const screeningTrackingNotice =
  '尚未建立有效病灶关联；以下为时点影像并列，不构成病变趋势判断。'

export const screeningConsentNotice =
  'AI 影像分析服务及正式授权流程尚未接入。本原型不会将影像发送至真实模型服务。'

const pendingReview: ScreeningReview = { status: 'pending', reviewer: null, reviewedAt: null, note: null, log: [] }

export const demoScreeningRecords: ScreeningRecord[] = [
  {
    id: 'DEMO-S101',
    patientId: 'DEMO-P103',
    status: 'assessed',
    capturedAt: '2026-11-06T09:20',
    note: '演示采集说明：左乳与右乳检查资料各一份。',
    images: [
      { id: 'IMG-101a', src: '/assets/breast-anatomy.svg', source: 'public', fileName: 'breast-anatomy.svg', captureTime: '2026-11-06T09:20' },
      { id: 'IMG-101b', src: '/assets/breast-anatomy.svg', source: 'public', fileName: 'breast-anatomy.svg', captureTime: '2026-11-06T09:24' }
    ],
    aiState: AI_MODEL_NOT_CONNECTED,
    review: {
      status: 'reviewed',
      reviewer: '演示医生 甲',
      reviewedAt: '2026-11-06T15:00',
      note: '演示审核意见：影像资料完整，进入随访提醒流程。',
      log: [{ at: '2026-11-06T15:00', actor: '演示医生 甲', action: '保存演示审核记录' }]
    }
  },
  {
    id: 'DEMO-S102',
    patientId: 'DEMO-P125',
    status: 'registered',
    capturedAt: '2026-11-07T09:40',
    note: '',
    images: [
      { id: 'IMG-102a', src: '/assets/breast-anatomy.svg', source: 'public', fileName: 'breast-anatomy.svg', captureTime: '2026-11-07T09:40' }
    ],
    aiState: AI_MODEL_NOT_CONNECTED,
    review: pendingReview
  },
  {
    id: 'DEMO-S103',
    patientId: 'DEMO-P134',
    status: 'registered',
    capturedAt: '2026-11-06T16:05',
    note: '演示采集说明：待补充乳腺检查资料。',
    images: [
      { id: 'IMG-103a', src: '/assets/breast-anatomy.svg', source: 'public', fileName: 'breast-anatomy.svg', captureTime: '2026-11-06T16:05' },
      { id: 'IMG-103b', src: '/assets/breast-anatomy.svg', source: 'public', fileName: 'breast-anatomy.svg', captureTime: '2026-11-06T16:09' }
    ],
    aiState: AI_MODEL_NOT_CONNECTED,
    review: pendingReview
  },
  {
    id: 'DEMO-S104',
    patientId: 'DEMO-P140',
    status: 'assessed',
    capturedAt: '2026-11-06T14:02',
    note: '',
    images: [
      { id: 'IMG-104a', src: '/assets/breast-anatomy.svg', source: 'public', fileName: 'breast-anatomy.svg', captureTime: '2026-11-06T14:02' }
    ],
    aiState: AI_MODEL_NOT_CONNECTED,
    review: {
      status: 'reviewed',
      reviewer: '演示医生 丁',
      reviewedAt: '2026-11-07T10:00',
      note: '演示审核意见：资料不足，需补充影像。',
      log: [{ at: '2026-11-07T10:00', actor: '演示医生 丁', action: '保存演示审核记录' }]
    }
  },
  {
    id: 'DEMO-S105',
    patientId: 'DEMO-P112',
    status: 'registered',
    capturedAt: '2026-10-15T11:00',
    note: '',
    images: [
      { id: 'IMG-105a', src: '/assets/breast-anatomy.svg', source: 'public', fileName: 'breast-anatomy.svg', captureTime: '2026-10-15T11:00' }
    ],
    aiState: AI_MODEL_NOT_CONNECTED,
    review: pendingReview
  },
  {
    id: 'DEMO-S106',
    patientId: 'DEMO-P118',
    status: 'assessed',
    capturedAt: '2026-11-08T08:40',
    note: '演示采集说明：复诊对照影像。',
    images: [
      { id: 'IMG-106a', src: '/assets/breast-anatomy.svg', source: 'public', fileName: 'breast-anatomy.svg', captureTime: '2026-11-08T08:40' },
      { id: 'IMG-106b', src: '/assets/breast-anatomy.svg', source: 'public', fileName: 'breast-anatomy.svg', captureTime: '2026-11-08T08:44' }
    ],
    aiState: AI_MODEL_NOT_CONNECTED,
    review: pendingReview
  }
]
