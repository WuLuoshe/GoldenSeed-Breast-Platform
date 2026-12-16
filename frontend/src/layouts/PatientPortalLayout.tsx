import WorkflowLayout from './WorkflowLayout'
import { patientTabs } from './workflowConfig'

export default function PatientPortalLayout() {
  return <WorkflowLayout base="/patient/" navigation={patientTabs} />
}
