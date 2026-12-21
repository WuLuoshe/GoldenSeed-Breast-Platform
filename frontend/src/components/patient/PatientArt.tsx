import { useId } from 'react'
import '../../styles/patient-illustrations.css'

function Artwork({ topic, glass, ink }: { topic: string; glass: string; ink: string }) {
  const cross = <path d="M-5-15H5V-5H15V5H5V15H-5V5H-15V-5H-5Z" fill="white" />
  const sheet = <rect x="56" y="20" width="82" height="98" rx="11" fill={glass} stroke="white" />
  const lines = <path d="M72 49H117M72 62H106M72 75H114" stroke="currentColor" strokeWidth="5" opacity=".48" />
  switch (topic) {
    case 'workspace':
      return <>
        <g transform="rotate(-10 98 70)">
          <rect x="45" y="29" width="106" height="90" rx="18" fill="#92cee9" />
          <rect x="42" y="23" width="106" height="90" rx="18" fill={glass} stroke="white" />
          <path d="M56 39H75" stroke="#79a9df" strokeWidth="4"/>
          <path d="M95 101C80 90 55 75 61 56Q72 33 95 52Q117 33 129 56C135 75 110 90 95 101" fill={ink}/>
          <path d="M62 70H81L87 60L96 81L103 67L108 70H128" stroke="white" strokeWidth="4" fill="none"/>
        </g>
        <g transform="translate(142 99)"><circle r="22" fill="#39bfba" stroke="#c3fffa" strokeWidth="2"/>{cross}</g>
      </>
    case 'messages':
      return <>
        <path d="M48 88L38 107L70 93H104Q125 93 125 72V44Q125 22 103 22H53Q31 22 31 44V68Q31 83 48 88" fill={ink}/>
        <path d="M50 45H99M50 58H81" stroke="white" strokeWidth="6"/>
        <path d="M101 53H146Q165 53 165 72V89Q165 102 153 107L159 123L133 111H101Q82 111 82 92V72Q82 53 101 53" fill={glass} stroke="white"/>
        {[104,123,142].map(x=><circle key={x} cx={x} cy="82" r="5" fill="currentColor"/>)}
      </>
    case 'notifications':
      return <g transform="rotate(-9 100 70)">
        <rect x="39" y="38" width="122" height="78" rx="12" fill={ink}/>
        <path d="M40 46L100 88L160 46V101Q160 116 145 116H55Q40 116 40 101Z" fill={glass}/>
        <path d="M41 44L100 85L159 44" fill="none" stroke="white" strokeWidth="4"/>
        <circle cx="145" cy="37" r="18" fill="#e99c50" stroke="white" strokeWidth="3"/>
        <path d="M145 27V39M145 46V47" stroke="white" strokeWidth="4"/>
      </g>
    case 'education':
      return <>
        <path d="M28 33H172V114H118L100 121L82 114H28Z" fill={ink}/>
        <path d="M100 111Q78 96 36 104V23Q75 16 100 33Q125 16 164 23V104Q122 96 100 111" fill={glass} stroke="white"/>
        <path d="M100 34V110M50 45L84 49M50 59L84 63M50 73L73 75M115 49L146 45M115 63L146 59" stroke="currentColor" strokeWidth="4" opacity=".45"/>
        <path d="M126 22L145 20V56L136 49L126 58Z" fill="#efa46a"/>
      </>
    case 'account':
      return <g transform="rotate(8 100 70)">
        <path d="M100 13Q126 29 153 31Q158 103 100 128Q42 103 47 31Q74 29 100 13" fill={ink} stroke="white" strokeWidth="3"/>
        <circle cx="100" cy="54" r="17" fill={glass}/>
        <path d="M72 91Q75 72 100 75Q125 72 128 91Q100 109 72 91" fill={glass}/>
      </g>
    case 'followup':
      return <>
        <path d="M97 122C36 106 35 80 35 49Q92 50 97 122" fill={ink}/>
        <path d="M97 122Q82 36 156 16Q168 95 97 122" fill={glass} stroke="white"/>
        <path d="M58 73L97 121L137 49" stroke="#6bcac0" strokeWidth="5" fill="none"/>
        <g transform="translate(63 31) scale(.8)">{cross}</g>
      </>
    case 'appointments':
      return <g transform="rotate(-7 100 70)">
        <rect x="39" y="30" width="118" height="85" rx="14" fill={ink}/>
        <rect x="39" y="51" width="118" height="64" rx="10" fill={glass}/>
        <path d="M64 21V40M132 21V40" stroke="white" strokeWidth="8"/>
        {[0,1,2,3,4,5].map(i=><rect key={i} x={54+i%3*21} y={66+Math.floor(i/3)*20} width="12" height="11" rx="3" fill="currentColor" opacity=".58"/>)}
        <circle cx="143" cy="95" r="26" fill="#169a95" stroke="white" strokeWidth="3"/>
        <path d="M131 95L140 104L156 86" stroke="white" strokeWidth="5" fill="none"/>
      </g>
    case 'timeline':
      return <>
        <path d="M38 51H73M22 71H60M39 91H74" stroke="currentColor" strokeWidth="7" opacity=".55"/>
        <circle cx="112" cy="71" r="54" fill={ink}/>
        <circle cx="112" cy="69" r="44" fill={glass} stroke="white" strokeWidth="2"/>
        <path d="M112 40V69L133 81" stroke="currentColor" strokeWidth="6" fill="none"/>
        <circle cx="112" cy="69" r="6" fill="#f1a863"/>
      </>
    default:
      return <g transform="rotate(-9 100 70)">
        <rect x="66" y="27" width="82" height="98" rx="12" fill={ink}/>
        {sheet}
        {topic === 'profile' ? <>
          {lines}
          <path d="M35 61H78L92 73H155V107Q155 121 141 121H49Q35 121 35 107Z" fill={ink}/>
          <g transform="translate(95 95) scale(.8)">{cross}</g>
        </> : topic === 'screening' ? <>
          {lines}
          <path d="M137 91L157 116" stroke="currentColor" strokeWidth="12"/>
          <circle cx="120" cy="75" r="27" fill={ink} stroke="white" strokeWidth="4"/>
          <g transform="translate(120 75) scale(.82)">{cross}</g>
        </> : <>
          <path d="M72 39H118M72 51H96" stroke="currentColor" strokeWidth="5" opacity=".6"/>
          <path d="M77 94V81M96 94V64M115 94V74" stroke="currentColor" strokeWidth="10"/>
          <circle cx="139" cy="98" r="21" fill="#28aaa0" stroke="white" strokeWidth="2"/>
          <path d="M129 98L136 105L150 90" stroke="white" strokeWidth="4" fill="none"/>
        </>}
      </g>
  }
}

export default function PatientArt({ topic }: { topic: string }) {
  const id = useId()
  return <svg className="portal-art" viewBox="0 0 200 140" aria-hidden="true" focusable="false" strokeLinecap="round" strokeLinejoin="round">
    <defs>
      <linearGradient id={id+'glass'} x2=".55" y2="1">
        <stop stopColor="white"/><stop offset="1" stopColor="var(--paper)"/>
      </linearGradient>
      <linearGradient id={id+'ink'} x2=".7" y2="1">
        <stop stopColor="var(--highlight)"/><stop offset="1" stopColor="currentColor"/>
      </linearGradient>
    </defs>
    <ellipse cx="100" cy="70" rx="96" ry="43" transform="rotate(-27 100 70)" fill="none" stroke="white" strokeOpacity=".6"/>
    <circle cx="34" cy="27" r="4" fill="white"/>
    <circle cx="169" cy="101" r="5" fill="var(--highlight)"/>
    <g className="portal-object"><Artwork topic={topic} glass={'url(#'+id+'glass)'} ink={'url(#'+id+'ink)'}/></g>
  </svg>
}
