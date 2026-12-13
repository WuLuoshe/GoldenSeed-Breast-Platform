import WorkflowLayout from './WorkflowLayout'
import { doctorTabs } from './workflowConfig'

export default function DoctorLayout() {
  return <WorkflowLayout base="/doctor/" navigation={doctorTabs} />
}
