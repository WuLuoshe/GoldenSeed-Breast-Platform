import { Panel } from '../../components/patient/PatientUi'
import { useWorkflow } from '../../layouts/PatientLayout'

export default function Education() {
  const { favorite, setFavorite } = useWorkflow()
  return (
    <Panel title="乳腺健康知识与资料">
      <div className="pt-stack">
        {[
          '认识检查与医生诊断',
          '了解病理与 ER / PR / HER2 / Ki-67',
          '良性观察与复查沟通',
          '治疗期间的信息记录',
          '随访与康复的准备'
        ].map((title, index) => (
          <article className="bw-event" key={title}>
            <h3>{title}</h3>
            <p>
              {
                [
                  '检查资料、辅助提示与医生核实结论在档案中分别展示。请在复诊时向医生说明症状持续时间和变化。',
                  '本平台展示后端登记的受体、增殖指数和分子分型。字段的临床意义及治疗安排需由主管医生结合完整资料解读。',
                  '按已保存的医生计划准备资料，记录新的症状及上次检查信息。',
                  '在诊疗记录中查看授权医生维护的计划。患者可记录自己的身体感受，向团队反馈问题。',
                  '提前整理报告与问题，按随访计划记录症状、疼痛与活动变化。个人复查安排以主管团队为准。'
                ][index]
              }
            </p>
            <button
              className="pt-text-button"
              onClick={() => {
                const next = favorite.includes(title)
                  ? favorite.filter((item) => item !== title)
                  : [...favorite, title]
                setFavorite(next)
                localStorage.setItem(
                  'breastcare.article-favorites',
                  JSON.stringify(next)
                )
              }}
            >
              {favorite.includes(title) ? '已收藏 · 取消收藏' : '收藏资料'}
            </button>
          </article>
        ))}
      </div>
      <p className="pt-caption">以上为平台使用和医患沟通说明，不包含个体诊疗建议。</p>
    </Panel>
  )
}
