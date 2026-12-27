import { useState } from 'react'
import { ChartBar, ChartBarHorizontal, ChartDonut, Table, CirclesThree } from '@phosphor-icons/react'
import type { ChartView, Group } from '../services/workspaceStats'

import { chartColor, chartColors } from './chartColors'

const views = {
  arcs: { icon:CirclesThree, name:'多层环图' },
  columns: { icon:ChartBar, name:'柱状图' },
  bars: { icon:ChartBarHorizontal, name:'条形图' },
  ring: { icon:ChartDonut, name:'环形图' },
  table: { icon:Table, name:'数据表' }
}
type Props = Group & { heading?:React.ReactNode; active?:string; choose:(key:string)=>void; empty?:string }

export function Segments({heading,title,items,note,active,choose,unit='条',empty='暂无记录',view}:Props) {
  const [preferred,setView] = useState<ChartView>()
  const [hover,setHover] = useState('')
  const total = items.reduce((sum,item)=>sum+item.count,0)
  const mixed = new Set(items.map(item=>item.unit ?? unit)).size>1
  const max = Math.max(1,...items.map(item=>item.count))
  const options: ChartView[] = view==='arcs' ? ['arcs','bars','table'] : mixed ? ['bars','table'] :
    view==='columns' ? ['columns','table'] : ['ring','bars','table']
  const current = preferred && options.includes(preferred) ? preferred : view ?? (mixed || items.length>5?'bars':'ring')
  const focus = hover || active
  const shades = chartColors(items.map(item=>item.key))
  const partKeys = items[0]?.parts?.map(part=>part.key) ?? []
  const partShades = chartColors(partKeys)
  const partColor = (key:string) => partShades[partKeys.indexOf(key)] ?? chartColor(key)
  const rows = items.map(({key,label,count,parts,unit:measure=unit}, index)=>{
    const color = shades[index]
    const pct = total ? count*100/total : 0
    const value = count+measure
    const share = Math.round(pct)+'%'
    const detail = parts?.filter(p=>p.count).map(p=>p.label+' '+p.count+measure).join('，')
    const hint = label+' · '+value+(mixed?'':' / '+total+unit+'（'+share+'）')+(detail?' · '+detail:'')
    return { key,label,count,parts,color,pct,value,share,hint,
      toggle:()=>choose(key===active?'':key) }
  })
  const selected = rows.find(row=>row.key===focus && row.count)
  return <section className="rs-group" aria-label={title}>
    <div className="rs-head">
      {heading || <strong>{title}</strong>}
      {active && <button type="button" onClick={()=>choose('')}>清除筛选</button>}
      {total>0 && <div className="rs-switch" role="group" aria-label={title+'视图'}>
        {options.map(key=>{
          const {icon:Icon,name}=views[key]
          return <button key={key} type="button" aria-label={name} title={name}
            aria-pressed={current===key} onClick={()=>{setHover('');setView(key)}}><Icon size={17}/></button>
        })}
      </div>}
    </div>
    {note && <small>{note}</small>}
    {!total ? <small className="rs-empty">{empty}</small> :
      <div className={'rs-plot rs-'+current} onMouseLeave={()=>setHover('')}>
        {current==='arcs' && <div className="rs-donut">
          <svg viewBox="0 0 120 120" aria-hidden="true">
            {rows.map((row,i)=>{
              const radius = 54-i*42/rows.length
              const thickness = 33/rows.length
              return <g key={row.key}>
                <circle cx="60" cy="60" r={radius} fill="none" stroke="#eaf0f7" strokeWidth={thickness}/>
                {row.count>0 && <circle cx="60" cy="60" r={radius} pathLength="100" fill="none"
                  strokeWidth={thickness} stroke={row.color} strokeDasharray={row.pct+' 100'}
                  opacity={selected && selected.key!==row.key ? .4 : 1}
                  onMouseEnter={()=>setHover(row.key)} onMouseLeave={()=>setHover('')}
                  onClick={row.toggle}><title>{row.hint}</title></circle>}
              </g>
            })}
          </svg>
        </div>}
        {current==='ring' && <div className="rs-donut">
          <svg viewBox="0 0 120 120" aria-hidden="true">
            {rows.map((row,i)=>{
              const start = rows.slice(0,i).reduce((sum,r)=>sum+r.pct,0)
              const gap = row.count===total ? 0 : Math.min(.75,row.pct*.12)
              return row.count>0 && <circle key={row.key} cx="60" cy="60" r="48" pathLength="100"
                fill="none" stroke={row.color} strokeWidth={selected?.key===row.key?19:15}
                strokeDasharray={(row.pct-gap)+' 100'} strokeDashoffset={-start}
                opacity={selected && selected.key!==row.key ? .45:1}
                onMouseEnter={()=>setHover(row.key)} onMouseLeave={()=>setHover('')}
                onClick={row.toggle}><title>{row.hint}</title></circle>
            })}
          </svg>
          <div><b>{selected?selected.share:total}</b><small>{selected?selected.value:'合计 · '+unit}</small></div>
        </div>}
        {current==='columns' && <div className="rs-stack-key">
          {rows[0]?.parts?.map((part,i)=>rows.some(r=>r.parts?.[i]?.count) &&
            <span key={part.key}><i style={{background:partColor(part.key)}}/>{part.label}</span>)}
        </div>}
        <div className="rs-keys">
          {current==='table' && <div className="rs-table-head"><span>类别</span><span>数量</span>{!mixed && <span>占比</span>}</div>}
          {rows.map(row=><button key={row.key} type="button" title={row.hint}
            aria-label={row.hint} data-highlight={selected?.key===row.key} aria-pressed={active===row.key} disabled={!row.count}
            onMouseEnter={()=>setHover(row.key)} onMouseLeave={()=>setHover('')}
            onFocus={()=>setHover(row.key)} onBlur={()=>setHover('')} onClick={row.toggle}>
            {current==='columns' ? <>
              <span className="rs-column"><b>{row.value}</b>
                <i style={{height:row.count*100/max+'%'}}>
                  {row.parts?.map(part=>part.count>0 && <span key={part.key}
                    style={{flex:part.count,backgroundColor:partColor(part.key)}}/>)}
                </i></span>
              <span>{row.label}</span></> : <>
              <span className="rs-label"><i style={{background:row.color}}/>{row.label}</span>
              {current==='bars' && <span className="rs-lane"><span style={{width:(mixed ? 100*row.count/max : row.pct)+'%',background:row.color}}/></span>}
              <b>{row.value}</b>
              {!mixed && <small>{row.share}</small>}
            </>}
          </button>)}
        </div>
      </div>}
  </section>
}
