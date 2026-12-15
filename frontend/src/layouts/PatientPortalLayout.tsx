import WorkflowLayout from './WorkflowLayout'
import { workflowTabs } from './workflowConfig'

export default function PatientPortalLayout() {
  return <WorkflowLayout base="/patient/" navigation={workflowTabs} />
}
