import { HealthProgress } from '../../components/RecordStats'
import { UploadSimple } from '@phosphor-icons/react'
import { Empty, Panel } from '../../components/patient/PatientUi'
import { useWorkflow } from '../../layouts/PatientLayout'

export default function Reports() {
  const { session, data, patientBase, patientRole, reading, busy, eventForm, uploadFile, upload, events, eventCard } = useWorkflow()
  return (
    <>
      {session.role === 'screener' && <Panel title="信息核对"><p>上传前请核对患者姓名、患者编号，以及原始报告中的检查日期和检查部位。</p><dl className="pt-details"><div><dt>患者姓名</dt><dd>{data.patient.name}</dd></div><div><dt>患者编号</dt><dd>{data.patient.id}</dd></div></dl><p>资料将归入当前患者档案。阅片标注和报告处理可从左侧导航继续。</p></Panel>}
      {patientRole && <HealthProgress data={data} base={patientBase} />}
      <Panel title={patientRole ? "检查报告" : session.role === "screener" ? "资料接收" : "检查资料与病理报告"}>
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
      <Panel title={patientRole ? "已存资料" : "已归档资料"}>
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
      <Panel title={patientRole ? "打印报告" : "报告打印"}>
        <p>当前页可打印并保存为 PDF。</p>
        <button className="button button-secondary" onClick={() => window.print()}>
          打印报告列表
        </button>
      </Panel>
    </>
  )
}
