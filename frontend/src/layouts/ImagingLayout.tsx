import WorkflowLayout from './WorkflowLayout'
import { imagingTabs } from './workflowConfig'

export default function ImagingLayout() {
  return <WorkflowLayout base="/imaging/" navigation={imagingTabs} />
}
