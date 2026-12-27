// Match categories by meaning so filtering or reordering cannot change their colors.
// One high-contrast palette for every chart: blue / green / red / yellow.
// Neutral grey is reserved for categories that mean "none / cancelled / closed".
const blue = '#1764ef'
const green = '#009e7c'
const red = '#ed4354'
const yellow = '#ffd02e'
const neutral = '#94a3b8'

const colors: Record<string, string> = {
  // Clinical record families
  exams: blue, care: yellow, follow: red, contact: green,
  // Diagnostic status, including the breakdown within each age band
  pending: yellow, benign: green, malignant: red, excluded: neutral,
  // Management stages
  stage1_assessment: blue, stage2_benign: green, stage2_malignant: red,
  stage3_followup: yellow, closed: neutral,
  // Follow-up plan state
  open: yellow, review: green, done: green, past: red, undated: neutral,
  // Materials, treatment and inbox
  both: green, visit: blue, file: yellow, none: neutral,
  missing: yellow, recorded: green,
  waiting: yellow, replied: green, initiated: blue, empty: neutral,
  // Worklist and timeline
  反馈复评: blue, 留言回复: green, 诊断评估: yellow,
  feedback: red, reply: green, docs: blue,
  symptom: yellow, encounter: blue, document: blue, treatment: yellow,
  wsi_mark: blue, followup_plan: green, followup_cancelled: neutral,
  message: green, appointment: blue, appointment_cancel: neutral, task_complete: green,
}

export function chartColor(key: string) {
  // doctorStats prefixes the metric with its group index.
  const category = key.replace(/^\d+:/, '')
  return Object.hasOwn(colors, category) ? colors[category] : neutral
}

const palette = [blue, green, red, yellow]

// Categories sharing one chart must stay distinguishable, so a repeated hue falls
// back to the next unused palette colour. Neutral keeps meaning "none / cancelled".
export function chartColors(keys: string[]): string[] {
  const used = new Set<string>()
  return keys.map(key => {
    const preferred = chartColor(key)
    if (preferred === neutral) return preferred
    const color = used.has(preferred) ? palette.find(item => !used.has(item)) ?? preferred : preferred
    used.add(color)
    return color
  })
}

