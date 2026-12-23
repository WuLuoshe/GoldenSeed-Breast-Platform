import { HealthProgress } from '../../components/RecordStats'
import { UploadSimple } from '@phosphor-icons/react'
import { Empty, Panel } from '../../components/patient/PatientUi'
import { useWorkflow } from '../../layouts/PatientLayout'

export default function Reports() {
  const { data, patientBase, patientRole, reading, busy, eventForm, uploadFile, upload, events, eventCard } = useWorkflow()
  return (
    <>
      {patientRole && <HealthProgress data={data} base={patientBase} />}
      <Panel title="检查资料与病理报告">
        <p>上传本人有权使用的仿真或公开资料。文件与当前患者档案绑定。</p>
        {eventForm(
          'document',
          '乳腺检查资料',
          <div>
            <label className="bw-file-picker">
              <UploadSimple size={21} />
              选择 PNG / JPEG / PDF，最大 512 KB
              <input
                aria-label="选择检查资料"
                type="file"
                accept="image/png,image/jpeg,application/pdf"
                disabled={busy}
                onChange={(event) => {
                  void uploadFile(event.target.files?.[0])
                  event.target.value = ''
                }}
              />
            </label>
            {reading && <p role="status">正在读取文件…</p>}
            {upload && <small>已选 {upload.filename}</small>}
            {(reading || upload) && (
              <button type="button" className="button button-secondary" disabled={busy}
                onClick={() => void uploadFile()}>移除文件</button>
            )}
          </div>
        )}
      </Panel>
      <Panel title="已归档资料">
        {events
          .filter((item) => item.kind === 'document')
          .reverse()
          .map(eventCard)}
        {!events.some((item) => item.kind === 'document') && (
          <Empty
            title="暂无检查资料"
            detail="上传后将同时显示在共享诊疗时间线上。"
          />
        )}
      </Panel>
      <Panel title="报告打印">
        <p>当前页可打印并保存为 PDF。</p>
        <button className="button button-secondary" onClick={() => window.print()}>
          打印报告列表
        </button>
      </Panel>
    </>
  )
}
