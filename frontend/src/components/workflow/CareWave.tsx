export default function CareWave() {
  return (
    <svg className="care-wave" aria-hidden="true" viewBox="0 0 640 160" preserveAspectRatio="none">
      {Array.from({ length: 35 }, (_, i) => (
        <path
          key={i}
          d={`M0 ${169+i} C200 ${40+i*4} 245 ${180-i*5} 415 ${100-i*2} S585 ${i*4-60} 660 ${20+i*3}`}
          fill="none" stroke={i < 17 ? '#4186df' : '#27b4aa'} opacity=".19"
        />
      ))}
    </svg>
  )
}
