import { eventLabels, natureLabels, stageLabels } from './breastApi'
import type { Workflow, WorkflowEvent } from './breastApi'
import { doctorPending, doctorSchedule } from './doctorWorklist'
import type { DoctorRecord } from './doctorWorklist'
import { followupStatus } from './followupModel'

export type Metric = { key: string; label: string; count: number; unit?:string; parts?:Metric[] }
export const planLabels = {
  open: '待反馈', review: '已反馈待复评', done: '已完成', past: '已过期未反馈', undated: '日期待确认'
}
export function planStats(events: WorkflowEvent[], now = Date.now()) {
  const { plans, past } = followupStatus(events, now)
  const late = new Set(past.map(p => p.id))
  const reviews = new Set(events.filter(e => e.kind === 'task_complete').map(e => e.detail.related_id))
  const feedback = events.filter(e => e.kind === 'feedback')
  const linked = new Map<string, boolean>()
  for (const f of feedback) {
    const id = f.detail.related_id
    if (id) linked.set(id, (linked.get(id) ?? true) && reviews.has(f.id))
  }
  const states = new Map<string, keyof typeof planLabels>()
  for (const p of plans) {
    states.set(p.id, linked.has(p.id) ? linked.get(p.id) ? 'done' : 'review'
      : late.has(p.id) ? 'past' : Number.isFinite(Date.parse(p.scheduledAt || '')) ? 'open' : 'undated')
  }
  return { states, feedback: feedback.length }
}

export function planSummary(states: string[]) {
  const items = distribution(states, planLabels, true).filter(i => i.key !== 'undated' || i.count)
  const submitted = states.filter(s => s === 'review' || s === 'done').length
  return { items, rate: states.length ? Math.round(submitted * 100 / states.length) : null, submitted }
}

export function distribution(keys: string[], labels: Record<string,string>, includeZero = false): Metric[] {
  const counts = new Map<string, number>()
  for (const key of keys) counts.set(key, (counts.get(key) ?? 0) + 1)
  return [...new Set([...Object.keys(labels), ...counts.keys()])]
    .map(key => ({key, label: Object.hasOwn(labels,key) ? labels[key] : '其他记录', count: counts.get(key) ?? 0}))
    .filter(item => includeZero || item.count)
}

export function timelineStats(kinds: string[]) {
  return distribution(kinds, {...eventLabels, encounter:'检查登记'})
}

export function materials(w: Workflow) {
  const count = (kind: string) => w.events.filter(e => e.kind === kind).length
  const items = [
    {key:'symptom', label:'症状自述', count:count('symptom')},
    {key:'encounter', label:'检查登记', count:w.timeline.encounters.length},
    {key:'document', label:'检查资料', count:count('document')}
  ]
  const missing = items.filter(item => !item.count)
  return {items, missing, filled:items.length - missing.length}
}

export type ChartView = 'arcs' | 'columns' | 'bars' | 'ring' | 'table'
const ageBands = { young:'＜30', thirties:'30–39', forties:'40–49', fifties:'50–59', older:'≥60' }
function ageBand(age: number) {
  if (!Number.isFinite(age) || age < 0) return 'unknown'
  if (age < 30) return 'young'
  if (age < 40) return 'thirties'
  if (age < 50) return 'forties'
  return age < 60 ? 'fifties' : 'older'
}

export type Group = { view?: ChartView; title:string; items:Metric[]; note?:string; unit?:string }
export function doctorStats(mode:string, rows: DoctorRecord[], now = Date.now()) {
  const groups: Group[] = []
  const matches = new Map<string,Set<string>>()
  function add(group: Group, keys: string[][]) {
    const prefix = groups.length + ':'
    groups.push({...group, items:group.items.map(item => {
      const key = prefix + item.key
      matches.set(key,new Set(rows.filter((_,i) => keys[i].includes(item.key)).map(r=>r.id)))
      const unit = mode==='workspace' && groups.length===0 ? ({feedback:'条',reply:'人',pending:'人',docs:'份'} as Record<string,string>)[item.key] : group.unit
      if (group.view==='columns') {
        const diagnoses = rows.filter((_,i)=>keys[i].includes(item.key)).map(r=>r.record.profile.lesion_nature)
        return {...item,key,unit,parts:distribution(diagnoses,natureLabels,true)}
      }
      return {...item,key,unit}
    })})
  }
  function group(title:string, labels:Record<string,string>, get:(w:Workflow)=>string[], unit='人', note?:string, view?:ChartView) {
    const keys = rows.map(r=>get(r.record))
    add({title,view,items:distribution(keys.flat(),labels,true),unit,note},keys)
  }
  const stages = () => group('管理阶段',stageLabels,w=>[w.profile.management_stage], '人', undefined, 'arcs')
  const pending = (w: Workflow) => {
    const p = doctorPending(w)
    return [...p.feedback.map(()=>'feedback'), ...(p.awaitingReply ? ['reply'] : []),
      ...(w.profile.lesion_nature === 'pending' ? ['pending'] : [])]
  }
  switch(mode) {
    case 'workspace':
      group('待办与资料构成',{feedback:'待复评反馈',reply:'待回复患者',pending:'诊断待明确',docs:'已上传资料'},w=>[
        ...pending(w), ...w.events.filter(e=>e.kind==='document').map(()=>'docs')
      ],'项','资料按上传事件计，不代表待复核')
      group('患者年龄分布', {
        ...ageBands,
        ...(rows.some(r => ageBand(r.record.patient.age)==='unknown') ? {unknown:'未登记'} : {})
      }, w => [ageBand(w.patient.age)], '人', '按年龄段统计 · 岁', 'columns')
      group('诊疗记录构成', {
        exams:'检查与资料', care:'症状与治疗', follow:'随访与复评', contact:'沟通与就诊'
      }, w => [
        ...w.timeline.encounters.map(()=>'exams'),
        ...w.events.map(({kind})=>{
          if (['document','wsi_mark'].includes(kind)) return 'exams'
          if (['symptom','treatment'].includes(kind)) return 'care'
          if (['followup_plan','followup_cancelled','feedback','review','task_complete'].includes(kind)) return 'follow'
          if (['appointment','appointment_cancel','message'].includes(kind)) return 'contact'
          return 'other'
        })
      ], '条', '检查登记与流程事件，含取消记录', 'ring')
      break
    case 'patients':
      group('诊断状态',natureLabels,w=>[w.profile.lesion_nature])
      stages()
      break
    case 'followup': {
      const keys = rows.map(r=>[...planStats(r.record.events,now).states.values()])
      const plans = keys.flat()
      const {items, rate, submitted} = planSummary(plans)
      const backlog = rows.reduce((n,r)=>n+doctorPending(r.record).feedback.length,0)
      add({title:'随访计划',items,unit:'项',note:(rate===null?'暂无计划': '已反馈 '+submitted+'/'+plans.length+'（'+rate+'%）')+' · 待复评反馈 '+backlog+' 条'},keys)
      break
    }
    case 'screening':
      group('检查资料覆盖',{both:'两项均有',visit:'仅检查登记',file:'仅上传资料',none:'两项均无'},w=>{
        const [,visit,file] = materials(w).items
        return [visit.count ? file.count ? 'both':'visit' : file.count ? 'file':'none']
      }, '人', undefined, 'bars')
      group('诊断状态',natureLabels,w=>[w.profile.lesion_nature])
      break
    case 'treatment':
      stages()
      group('观察与治疗阶段',{missing:'暂无治疗记录',recorded:'已有治疗记录'},w=>
        ['stage2_benign','stage2_malignant'].includes(w.profile.management_stage)
          ? [w.events.some(e=>e.kind==='treatment')?'recorded':'missing'] : [])
      break
    case 'appointments':
      group('日程构成',{appointment:'就诊意向',followup_plan:'随访安排'},w=>doctorSchedule(w).map(e=>e.kind),'项','不含已取消安排 · 仅记录意向与安排，未接入医院挂号')
      break
    case 'messages':
      group('沟通状态',{waiting:'待回复',replied:'已回复',initiated:'仅医方留言',empty:'暂无留言'},w=>{
        const messages=w.events.filter(e=>e.kind==='message')
        return [!messages.length?'empty':doctorPending(w).awaitingReply?'waiting':
          messages.some(e=>e.role==='patient')?'replied':'initiated']
      })
      break
  }
  return {groups,matches}
}
