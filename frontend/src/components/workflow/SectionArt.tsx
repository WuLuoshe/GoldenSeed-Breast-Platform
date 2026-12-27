import {
  UserList, IdentificationCard, Stethoscope, CalendarDots, CalendarCheck,
  ChatTeardropDots, BellRinging, GearSix, Heartbeat, BookOpen, FolderOpen,
  Microscope, Path, Pill, ClipboardText, FirstAidKit, FileText, Clock,
  MagnifyingGlass, Users, PaperPlaneTilt, ShieldCheck, BookmarkSimple,
  Pulse, Heart, Syringe, PencilSimple, ListChecks, Printer, Archive,
  ImageSquare, NotePencil, CalendarPlus, Timer, ChatCircleText,
  Books, UserCircle, Hospital, HandHeart, ChartLineUp, FileMagnifyingGlass,
  Stack, Dna, Scan, TestTube, Eye, Envelope, FileArrowUp, CheckCircle,
  House, type Icon
} from '@phosphor-icons/react'

const scenes: Record<string, [Icon, Icon]> = {
  pathology:[Microscope, PencilSimple], wholeSlide:[Stack, Scan],
  transfer:[HandHeart, Path], carePlan:[CalendarPlus, Pill],
  pending:[ClipboardText, Timer], completed:[ShieldCheck, CheckCircle],
  locked:[Clock, ShieldCheck], assessment:[Stethoscope, ClipboardText],
  evidence:[Books, ShieldCheck], contact:[ChatCircleText, PaperPlaneTilt],
  workspace:[House, Pulse], patients:[Users, IdentificationCard],
  profile:[IdentificationCard, Heart], screening:[Stethoscope, MagnifyingGlass],
  reports:[FolderOpen, FileText], treatment:[FirstAidKit, Pill],
  followup:[HandHeart, CalendarCheck], timeline:[Path, Clock],
  appointments:[CalendarDots, Hospital], messages:[ChatTeardropDots, PaperPlaneTilt],
  education:[BookOpen, BookmarkSimple], notifications:[BellRinging, ListChecks],
  account:[UserCircle, GearSix], imaging:[Microscope, ImageSquare],
  queue:[UserList, Clock], history:[Archive, Eye], schedule:[CalendarPlus, Timer],
  labs:[TestTube, ClipboardText], therapy:[Syringe, NotePencil],
  subtype:[Dna, MagnifyingGlass], files:[Stack, FileArrowUp],
  print:[Printer, FileText], feedback:[ChatCircleText, Heartbeat],
  review:[FileMagnifyingGlass, CheckCircle], planning:[CalendarCheck, PencilSimple],
  symptoms:[Heartbeat, NotePencil], upload:[ImageSquare, Scan],
  inbox:[Envelope, Clock], privacy:[ShieldCheck, UserCircle],
  comparison:[Books, ChartLineUp]
}

export default function SectionArt({scene}:{scene:string}) {
  const pair = scenes[scene]
  if (!pair) return null
  const [Main, Badge] = pair
  return <svg aria-hidden="true" focusable="false" className="section-art" viewBox="0 0 174 84">
    <g stroke="white" fill="none" strokeWidth="1.4">
      <ellipse cx="87" cy="42" rx="83" ry="22" transform="rotate(-12 87 42)" />
      <ellipse cx="87" cy="42" rx="72" ry="34" strokeDasharray="2 5" />
    </g>
    <g style={{ filter:'drop-shadow(0 4px 3px #425d9c26)' }}>
      <rect x="61" y="16" width="64" height="56" rx="13" fill="var(--staff-secondary, #7096d8)" transform="rotate(10 93 44)" />
      <g transform="rotate(-7 80 40)">
        <rect x="46" y="9" width="68" height="59" rx="13" stroke="white" strokeWidth="2" fill="#f4f9ff"/>
        <Main x="58" y="17" size={44} weight="duotone" color="var(--staff-ink, #4168b2)"/>
      </g>
      <circle cx="119" cy="56" r="18" fill="var(--staff-secondary, #7096d8)" stroke="white" strokeWidth="2"/>
      <Badge x="108" y="45" size={22} weight="bold" color="white"/>
    </g>
  </svg>
}
