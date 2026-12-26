import type { BreastProfile } from './breastApi'

// Patient-facing stage names describe care arrangements without assigning an identity label.
export function patientCareStage(profile: BreastProfile): string {
  switch (profile.management_stage) {
    case 'stage2_benign':
    case 'stage2_malignant': return '诊疗与复查安排'
    case 'stage3_followup': return '随访与康复'
    case 'closed': return '本轮排查结束'
    default: return '检查与评估'
  }
}
