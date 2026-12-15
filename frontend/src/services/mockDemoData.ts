import type {
  BreastCase,
  BreastProfile,
  Workflow,
  WorkflowEvent
} from './breastApi'

/**
 * 答辩演示兜底数据。
 * 仅在后端不可用且处于开发 / 演示环境时由 breastApi 自动启用，
 * 不影响生产环境的真实接口调用。
 */

export const MOCK_PENDING_PATIENT_ID = 'd11d9826-fc0c-40e1-90b1-942c47a493ba'
export const MOCK_MALIGNANT_PATIENT_ID =
  'e3e24fa6-495d-4fae-acc0-e2a14441cc26'
export const MOCK_BENIGN_PATIENT_ID = 'a7c41f3e-2b18-4a5d-9e77-6c0f2d8b1a44'

export const MOCK_DEMO_PATIENT_ID = MOCK_MALIGNANT_PATIENT_ID

const SESSION_KEY = 'breastcare.workflow.session'

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T
}

function daysAgo(days: number) {
  return new Date(Date.now() - days * 86_400_000).toISOString()
}

function daysLater(days: number) {
  return new Date(Date.now() + days * 86_400_000).toISOString()
}

function event(
  patientId: string,
  kind: string,
  title: string,
  notes: string,
  extra: Partial<WorkflowEvent['detail']> = {},
  created = daysAgo(1)
): WorkflowEvent {
  return {
    id: 'mock-' + kind + '-' + Math.random().toString(36).slice(2, 10),
    patient_id: patientId,
    role: 'clinician',
    kind,
    title,
    created_at: created,
    detail: { notes, ...extra }
  }
}

function profileOf(
  patientId: string,
  values: Partial<BreastProfile>
): BreastProfile {
  return {
    patient_id: patientId,
    lesion_nature: 'pending',
    management_stage: 'stage1_assessment',
    birads: null,
    er_status: null,
    er_percent: null,
    pr_status: null,
    pr_percent: null,
    her2_status: null,
    ki67_percent: null,
    molecular_subtype: null,
    pcr_response: 'not_applicable',
    recurrence_risk_score: null,
    recurrence_risk_level: null,
    clinical_summary: '',
    ...values
  }
}

const pendingProfile = profileOf(MOCK_PENDING_PATIENT_ID, {
  lesion_nature: 'pending',
  management_stage: 'stage1_assessment',
  clinical_summary:
    '右乳无痛性肿块 2 周，超声 BI-RADS 4A，已取穿刺病理，等待良恶性分流。'
})

const malignantProfile = profileOf(MOCK_MALIGNANT_PATIENT_ID, {
  lesion_nature: 'malignant',
  management_stage: 'stage3_followup',
  er_status: 'positive',
  er_percent: 80,
  pr_status: 'positive',
  pr_percent: 65,
  her2_status: '1+',
  ki67_percent: 30,
  molecular_subtype: 'Luminal B',
  pcr_response: 'non_pCR',
  recurrence_risk_score: 0.62,
  recurrence_risk_level: 'high',
  clinical_summary:
    '右乳浸润性导管癌，已行保乳手术与辅助治疗，现进入内分泌治疗与随访阶段。'
})

const benignProfile = profileOf(MOCK_BENIGN_PATIENT_ID, {
  lesion_nature: 'benign',
  management_stage: 'stage2_benign',
  er_status: 'positive',
  er_percent: 60,
  pr_status: 'positive',
  pr_percent: 50,
  her2_status: '1+',
  ki67_percent: 12,
  molecular_subtype: 'Luminal A',
  recurrence_risk_score: 0.18,
  recurrence_risk_level: 'low',
  clinical_summary: '右乳纤维腺瘤，已完成切除活检，按良性路径定期观察。'
})

export const mockCases: BreastCase[] = [
  {
    id: MOCK_PENDING_PATIENT_ID,
    age: 41,
    sex: '女',
    name: '林女士',
    attending_doctor: '曾医生',
    profile: pendingProfile
  },
  {
    id: MOCK_MALIGNANT_PATIENT_ID,
    age: 52,
    sex: '女',
    name: '陈女士',
    attending_doctor: '曾医生',
    profile: malignantProfile
  },
  {
    id: MOCK_BENIGN_PATIENT_ID,
    age: 36,
    sex: '女',
    name: '周女士',
    attending_doctor: '曾医生',
    profile: benignProfile
  }
]

const mockWorkflows: Record<string, Workflow> = {
  [MOCK_PENDING_PATIENT_ID]: {
    patient: {
      id: MOCK_PENDING_PATIENT_ID,
      age: 41,
      sex: '女',
      name: '林女士',
      attending_doctor: '曾医生',
      risk_factors: {
        family_history_breast_cancer: false,
        prior_benign_biopsy: false,
        hormone_therapy: false,
        palpable_mobile_lump: true
      }
    },
    profile: pendingProfile,
    events: [
      event(
        MOCK_PENDING_PATIENT_ID,
        'symptom',
        '初诊症状建档',
        '右乳外上象限无痛性肿块 2 周，可活动，无皮肤改变。',
        {},
        daysAgo(9)
      ),
      event(
        MOCK_PENDING_PATIENT_ID,
        'document',
        '超声与穿刺资料归档',
        '乳腺超声 BI-RADS 4A，已上传穿刺病理报告。',
        {},
        daysAgo(6)
      )
    ],
    timeline: {
      encounters: [
        {
          id: 'mock-encounter-pending-1',
          captured_at: daysAgo(6),
          location_code: 'BREAST-OPD',
          status: 'completed',
          images: []
        }
      ],
      followups: []
    }
  },
  [MOCK_MALIGNANT_PATIENT_ID]: {
    patient: {
      id: MOCK_MALIGNANT_PATIENT_ID,
      age: 52,
      sex: '女',
      name: '陈女士',
      attending_doctor: '曾医生',
      risk_factors: {
        family_history_breast_cancer: true,
        prior_benign_biopsy: false,
        hormone_therapy: false,
        palpable_mobile_lump: true
      }
    },
    profile: malignantProfile,
    events: [
      event(
        MOCK_MALIGNANT_PATIENT_ID,
        'symptom',
        '初诊症状建档',
        '左乳可触及质硬肿块，伴局部皮肤轻度凹陷。',
        {},
        daysAgo(120)
      ),
      event(
        MOCK_MALIGNANT_PATIENT_ID,
        'document',
        '病理报告归档',
        'ER 80%、PR 65%、HER2 1+、Ki-67 30%，分子分型 Luminal B。',
        {},
        daysAgo(112)
      ),
      event(
        MOCK_MALIGNANT_PATIENT_ID,
        'treatment',
        '手术治疗记录',
        '完成保乳手术 + 前哨淋巴结活检，术后恢复良好。',
        {},
        daysAgo(90)
      ),
      event(
        MOCK_MALIGNANT_PATIENT_ID,
        'followup_plan',
        '恶性第三阶段随访计划',
        '术后前 2 年每 3 个月复查一次；内分泌治疗每日打卡。',
        { date: daysLater(30) },
        daysAgo(14)
      ),
      event(
        MOCK_MALIGNANT_PATIENT_ID,
        'review',
        '医生复核临床档案',
        '已完成术后评估，转入第三阶段随访与康复管理。',
        {},
        daysAgo(7)
      )
    ],
    timeline: {
      encounters: [
        {
          id: 'mock-encounter-malignant-1',
          captured_at: daysAgo(112),
          location_code: 'BREAST-OPD',
          status: 'completed',
          images: []
        },
        {
          id: 'mock-encounter-malignant-2',
          captured_at: daysAgo(90),
          location_code: 'BREAST-SURGERY',
          status: 'completed',
          images: []
        }
      ],
      followups: [
        {
          id: 'mock-followup-malignant-1',
          scheduled_at: daysLater(30),
          status: 'planned',
          followup_type: 'post_treatment'
        }
      ]
    }
  },
  [MOCK_BENIGN_PATIENT_ID]: {
    patient: {
      id: MOCK_BENIGN_PATIENT_ID,
      age: 36,
      sex: '女',
      name: '周女士',
      attending_doctor: '曾医生',
      risk_factors: {
        family_history_breast_cancer: false,
        prior_benign_biopsy: false,
        hormone_therapy: true,
        palpable_mobile_lump: true
      }
    },
    profile: benignProfile,
    events: [
      event(
        MOCK_BENIGN_PATIENT_ID,
        'symptom',
        '初诊症状建档',
        '右乳发现活动性肿块 1 个月，无明显疼痛。',
        {},
        daysAgo(60)
      ),
      event(
        MOCK_BENIGN_PATIENT_ID,
        'review',
        '医生复核临床档案',
        '病理提示纤维腺瘤，转入良性观察管理。',
        {},
        daysAgo(45)
      )
    ],
    timeline: {
      encounters: [
        {
          id: 'mock-encounter-benign-1',
          captured_at: daysAgo(60),
          location_code: 'BREAST-OPD',
          status: 'completed',
          images: []
        }
      ],
      followups: [
        {
          id: 'mock-followup-benign-1',
          scheduled_at: daysLater(150),
          status: 'planned',
          followup_type: 'surveillance'
        }
      ]
    }
  }
}

export function getMockWorkflow(patientId: string): Workflow {
  const session = currentSession()
  if (session?.role === 'patient' && session.patient_id !== patientId)
    throw new Error('无权访问其他患者的模拟病例')
  if (!Object.hasOwn(mockWorkflows, patientId)) throw new Error('模拟病例不存在')
  return clone(mockWorkflows[patientId])
}

export function getMockCases(): BreastCase[] {
  const session = currentSession()
  return clone(session?.role === 'patient'
    ? mockCases.filter(item => item.id === session.patient_id)
    : mockCases)
}

export function applyMockEvent(patientId: string, payload: unknown): WorkflowEvent {
  const input = (payload || {}) as Record<string, unknown>
  const workflow = getMockWorkflow(patientId)
  const next: WorkflowEvent = {
    id: 'mock-event-' + Date.now().toString(36),
    patient_id: patientId,
    role: currentSession()?.role || 'clinician',
    kind: String(input.kind || 'message'),
    title: String(input.title || '演示记录'),
    created_at: new Date().toISOString(),
    detail: {
      notes: String(input.notes || '演示环境自动生成的记录'),
      date: input.date ? String(input.date) : undefined,
      pain: typeof input.pain === 'number' ? input.pain : undefined,
      related_id: input.related_id ? String(input.related_id) : undefined,
      filename: input.filename ? String(input.filename) : undefined,
      mime: input.mime ? String(input.mime) : undefined,
      size_bytes: input.content ? atob(String(input.content)).length : undefined
    }
  }
  workflow.events.push(next)
  mockWorkflows[patientId] = workflow
  return next
}

export function applyMockProfile(
  patientId: string,
  payload: unknown
): BreastProfile {
  const input = (payload || {}) as Partial<BreastProfile>
  const workflow = getMockWorkflow(patientId)
  if (['screener', 'patient'].includes(currentSession()?.role ?? '')) throw new Error('无权修改档案')
  workflow.profile = { ...workflow.profile, ...input, patient_id: patientId, updated_at: new Date().toISOString() }
  mockWorkflows[patientId] = workflow
  const target = mockCases.find((item) => item.id === patientId)
  if (target) target.profile = clone(workflow.profile)
  return clone(workflow.profile)
}

function currentSession() {
  try {
    return JSON.parse(sessionStorage.getItem(SESSION_KEY) || 'null') as
      | { role?: string; patient_id?: string }
      | null
  } catch {
    return null
  }
}

export function mockDemoSession(body: unknown) {
  const input = (body || {}) as { role?: string; scenario?: string }
  const role = ['clinician', 'screener', 'patient'].includes(input.role || '')
    ? input.role!
    : 'clinician'
  return {
    localDemo: true,
    access_token: 'demo-fallback-' + role,
    role,
    patient_id:
      role === 'patient'
        ? input.scenario === 'benign'
          ? MOCK_BENIGN_PATIENT_ID
          : MOCK_MALIGNANT_PATIENT_ID
        : undefined,
    demo: true
  }
}

function mockReport(text: string) {
  const evidence: Record<string, string> = {}
  for (const match of text.matchAll(/(ER|PR|HER2|Ki-?67|分子分型)\s*[:：]\s*[^，,；;\n]+/gi)) {
    const key = match[1].toLowerCase().replace('-', '')
    evidence[key] ??= match[0].slice(0, 200)
  }
  function hormone(raw = '') {
    if (raw.includes('弱阳')) return 'weak'
    if (raw.includes('阳性')) return 'positive'
    return raw.includes('阴性') ? 'negative' : 'unknown'
  }
  function percent(raw = '') {
    return raw.match(/(?:[<>]=?|[≤≥])?\s*\d+(?:\.\d+)?(?:\s*%?\s*[-~至–]\s*\d+(?:\.\d+)?)?\s*%/)?.[0].trim() ?? null
  }
  return {
    er: hormone(evidence.er), er_percent_raw: percent(evidence.er),
    pr: hormone(evidence.pr), pr_percent_raw: percent(evidence.pr),
    her2: evidence.her2?.match(/(?:[:：]\s*)([123]\+|0)/)?.[1] ?? 'unknown',
    ki67_raw: percent(evidence.ki67),
    report_molecular_subtype: /Luminal\s*A\b/i.test(evidence['分子分型'] ?? '') ? 'luminal_a' : null,
    derived_subtype: 'unknown', subtype_source: '模拟', subtype_reason: '本地仅演示文字提取，未运行分型规则。',
    pathology_type: null, histologic_grade: null, tnm_t: null, tnm_n: null, tnm_m: null,
    clinical_stage: 'unknown', evidence, simulated: true
  }
}

function mockComparison(patient_id: string, body: unknown) {
  const { baseline, post } = body as Record<string, Record<string, string | number>>
  const common = { er_status: 'ER', er_percent: 'ER(%)', pr_status: 'PR', pr_percent: 'PR(%)',
    her2_status: 'HER2', ki67_percent: 'Ki-67(%)', molecular_subtype: '分子分型',
    ct_stage: '临床 cT', cn_stage: '临床 cN', grade: '组织学分级', neoadjuvant_regimen: '新辅助方案' }
  const extra = { ypT: '术后 ypT', ypN: '术后 ypN', mp_grade: 'Miller-Payne 分级',
    rcb_grade: 'RCB 分级', response_text: '缓解评价' }
  return {
    patient_id, simulated: true,
    rows: Object.entries(common).map(([field, label]) => {
      const a = baseline[field] ?? null
      const b = post[field] ?? null
      const change = /[<>≤≥＜＞≦≧]|小于|大于|不超过|至少|至多/.test(String(a) + String(b))
        ? '含限定符，待核对' : a == null || b == null ? '一侧缺失' : String(a) === String(b) ? '不变' : '有变化'
      return { field, label, baseline: a, post: b, change, note: '' }
    }),
    post_only: Object.entries(extra).map(([field, label]) => ({ field, label, post: post[field] ?? null })),
    disclaimer: '本地模拟仅比较文字，未运行预测，不写入档案，须由医生复核。'
  }
}

/**
 * 将失败请求映射到本地演示数据。
 * 返回 undefined 表示该接口没有兜底数据，继续抛错。
 */
export function resolveMockResponse(
  path: string,
  method = 'GET',
  body?: unknown
): unknown {
  if (path === '/demo-session' && method === 'POST') return mockDemoSession(body)

  if (path === '/workflow/me') {
    const session = currentSession()
    return {
      role: session?.role || 'clinician',
      patient_id: session?.patient_id
    }
  }

  if (path === '/workflow/patients' && method === 'GET') return getMockCases()

  const detail = path.match(/^\/workflow\/patients\/([^/]+)$/)
  if (detail && method === 'GET') return getMockWorkflow(detail[1])

  const events = path.match(/^\/workflow\/patients\/([^/]+)\/events$/)
  if (events && method === 'POST') return applyMockEvent(events[1], body)

  const analysis = path.match(/^\/patients\/([^/]+)\/(breast-triage|pcr-compare)$/)
  if (method === 'POST' && (analysis || path === '/workflow/report-fields')) {
    if (currentSession()?.role === 'patient') throw new Error('无权访问工作人员接口')
    if (!analysis) return mockReport((body as { text: string }).text)
    const patient = getMockWorkflow(analysis[1])
    if (analysis[2] === 'pcr-compare') return mockComparison(patient.patient.id, body)
    return {
      patient_id: patient.patient.id, suggestion: 'indeterminate', simulated: true,
      benign_prob: 0.5, malignant_prob: 0.5, review_required: true, rule_hits: [],
      evidence: { provided: Object.keys((body as { lesion?: object })?.lesion ?? {}) },
      dataset: { source: 'synthetic_fallback', cbis_available: false, cmmd_available: false,
        note: '本地模拟未连接数据集。' },
      disclaimer: '固定演示数值，未运行模型，不构成诊断，须由医生复核。'
    }
  }

  const profile = path.match(/^\/patients\/([^/]+)\/breast-profile$/)
  if (profile && method === 'GET') return getMockWorkflow(profile[1]).profile
  if (profile && method === 'PUT') return applyMockProfile(profile[1], body)

  return undefined
}
