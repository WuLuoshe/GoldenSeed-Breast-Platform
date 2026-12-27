import { FolderOpen, Microscope, FileText, ClockCounterClockwise, CheckCircle, MagnifyingGlass, ChatCircleDots, Bell, Gear, Heartbeat, CalendarCheck, IdentificationCard, Stethoscope, House, BookOpen } from '@phosphor-icons/react'
export default function ImagingHeadingArt({scene}:{scene:string}) {
 const Icon=({reports:FolderOpen,viewer:Microscope,ocr:FileText,timeline:ClockCounterClockwise,messages:ChatCircleDots,notifications:Bell,account:Gear,workspace:House,profile:IdentificationCard,screening:Stethoscope,treatment:Heartbeat,followup:CalendarCheck,education:BookOpen,appointments:CalendarCheck} as const)[scene as 'reports'] || Microscope
 return <svg className="staff-art" viewBox="0 0 180 96" aria-hidden="true">
 <ellipse cx="92" cy="83" rx="64" ry="6" fill="#245caa" opacity=".1"/>
 {scene==='timeline' ? <g fill="none" stroke="#83aee2" strokeWidth="3"><path d="M20 65H158"/><circle cx="35" cy="65" r="6" fill="white"/><circle cx="90" cy="65" r="6" fill="white"/><circle cx="145" cy="65" r="6" fill="white"/></g> : scene==='reports' ? <g transform="rotate(10 100 45)"><rect x="87" y="13" width="48" height="61" rx="6" fill="white" stroke="#97b8e2"/><path d="M96 30H125M96 40H121" stroke="#97b8e2" strokeWidth="3"/></g> : scene==='ocr' ? <g fill="none" stroke="#00a58d" strokeWidth="2"><path d="M42 15H30V30M138 15H150V30M30 65V78H42M150 65V78H138"/><path d="M34 47H146" strokeDasharray="4 4"/></g> : null}
 <Icon x={scene==='reports'?30:55} y="13" size={68} color="var(--heading-art-ink, var(--staff-ink,#2867b5))" weight="duotone"/>
 {scene==='reports' && <CheckCircle x="122" y="51" size={29} color="#00a58d" weight="fill"/>}
 {scene==='ocr' && <MagnifyingGlass x="106" y="49" size={35} color="#00a58d" weight="bold"/>}
 </svg>
}
