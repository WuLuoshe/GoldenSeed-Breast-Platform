import { useId } from 'react'
export default function HeadingLight() {
 const id=useId().replace(/:/g, "")
 return <svg className="heading-light" viewBox="0 0 1200 160" preserveAspectRatio="none" aria-hidden="true" focusable="false">
 <defs><linearGradient id={id+"trail"}><stop stopColor="#b0eaff" stopOpacity="0"/><stop offset=".25" stopColor="#a9edff" stopOpacity=".5"/><stop offset=".55" stopColor="#d2ffff" stopOpacity=".95"/><stop offset="1" stopColor="#c6f7ff" stopOpacity="0"/></linearGradient><filter id={id+"glow"} x="-10%" y="-100%" width="120%" height="300%"><feGaussianBlur stdDeviation="4"/></filter></defs>
 <g fill="none" stroke={`url(#${id}trail)`}><path d="M170 121 C340 157 424 155 590 112 S755 65 855 88 S1010 137 1170 68" strokeWidth="5" opacity=".24" filter={`url(#${id}glow)`}/><path d="M170 121 C340 157 424 155 590 112 S755 65 855 88 S1010 137 1170 68" strokeWidth="1.05"/><path d="M145 146 C338 116 390 96 545 101 S775 129 970 91 S1100 71 1190 88" strokeWidth=".8" opacity=".58"/></g>
 </svg>
}
