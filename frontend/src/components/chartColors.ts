// Match categories by meaning so filtering or reordering cannot change their colors.
const colors: Record<string, string> = {
  // Clinical record families
  exams: '#92aae3', care: '#efc28f', follow: '#e7a8b8', contact: '#8ccbc8',
  // Diagnostic status, including the breakdown within each age band
  pending: '#e9c583', benign: '#83bfdc', malignant: '#b3a4da', excluded: '#aec8bb',
  // Management stages
  stage1_assessment: '#87addd', stage2_benign: '#83c9be', stage2_malignant: '#8c96cd',
  stage3_followup: '#b9d68d', closed: '#b8c6d2',
  // Follow-up plan state
  open: '#acc3e5', review: '#efb282', done: '#78c1ac', past: '#dc979b', undated: '#b7c1cd',
  // Materials, treatment and inbox
  both: '#7cbfb9', visit: '#a9cbd9', file: '#d6c29a', none: '#cbd4e0',
  missing: '#eab39a', recorded: '#b0b2df',
  waiting: '#e3ab98', replied: '#a7c993', initiated: '#92b5c8', empty: '#c7ced9',
  // Worklist and timeline
  反馈复评: '#efb282', 留言回复: '#b8a3d1', 诊断评估: '#92aae3',
  feedback: '#dfa0ad', reply: '#b8a3d1', docs: '#95b3d2',
  symptom: '#e6aab6', encounter: '#84bade', document: '#a3a9dc', treatment: '#e5c489',
  wsi_mark: '#9fc4c7', followup_plan: '#84c8b2', followup_cancelled: '#bbc9c2',
  message: '#c8a6cb', appointment: '#97a8df', appointment_cancel: '#c6c6d4', task_complete: '#a5c886',
}

export function chartColor(key: string) {
  // doctorStats prefixes the metric with its group index.
  const category = key.replace(/^\d+:/, '')
  return Object.hasOwn(colors, category) ? colors[category] : '#acbccc'
}
