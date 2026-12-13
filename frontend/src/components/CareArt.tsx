export default function CareArt({
  slug,
  caption
}: {
  slug: string
  caption: string
}) {
  return (
    <div className={'care-art care-art-' + slug}>
      <svg viewBox="0 0 400 225" role="img" aria-label={caption}>
        <rect width="400" height="225" fill="#edf4fc" />
        {slug === 'screening' ? (
          <>
            <path
              d="M110 20Q155 50 158 93Q179 94 192 115Q197 152 158 173L146 205H269L267 20"
              fill="#f6dce0"
              stroke="#c78f9c"
              strokeWidth="2"
            />
            <path
              d="M161 112L236 65M161 112L240 99M161 112L239 139M161 112L226 176"
              stroke="#b96e84"
              strokeWidth="3"
              fill="none"
            />
            {[
              [227, 63],
              [239, 94],
              [235, 139],
              [224, 170]
            ].map(([x, y]) => (
              <g key={x + ',' + y}>
                <circle cx={x} cy={y} r="12" fill="#e6adbd" />
                <circle cx={x + 9} cy={y - 6} r="8" fill="#ecc0cb" />
              </g>
            ))}
            <rect
              x="193"
              y="125"
              width="63"
              height="43"
              rx="8"
              fill="none"
              stroke="#165dd8"
              strokeDasharray="5 4"
            />
            <text x="25" y="205" fill="#52677e" fontSize="12">
              乳腺组织结构 · 教育示意
            </text>
          </>
        ) : slug === 'diagnosis' ? (
          <>
            <rect
              x="45"
              y="36"
              width="144"
              height="157"
              rx="10"
              fill="white"
              stroke="#c8d8e9"
            />
            <path
              d="M64 80h104M64 105h75M64 130h95M64 155h65"
              stroke="#aac2dd"
              strokeWidth="7"
            />
            <g transform="translate(224 47)">
              <rect
                width="127"
                height="133"
                rx="11"
                fill="#fff"
                stroke="#c8d8e9"
              />
              {['ER / PR', 'HER2', 'Ki-67', 'pCR'].map((label, index) => (
                <text
                  key={label}
                  x="15"
                  y={28 + index * 28}
                  fill="#295988"
                  fontSize="16"
                >
                  {label}
                </text>
              ))}
            </g>
            <text x="45" y="215" fill="#52677e" fontSize="12">
              病理报告与临床字段 · 流程示意
            </text>
          </>
        ) : (
          <>
            <path
              d="M70 64H330M70 114H330M70 164H330"
              stroke="#c8dbe9"
              strokeWidth="3"
            />
            {[70, 200, 330].map((x, index) => (
              <g key={x}>
                <circle
                  cx={x}
                  cy={64 + index * 50}
                  r="15"
                  fill="#e5f4ef"
                  stroke="#48a58c"
                  strokeWidth="2"
                />
                <path
                  d={'M' + (x - 6) + ' ' + (65 + index * 50) + 'l4 4 9-10'}
                  stroke="#34896f"
                  fill="none"
                  strokeWidth="2"
                />
              </g>
            ))}
            <text x="25" y="211" fill="#52677e" fontSize="12">
              计划 → 患者反馈 → 医生复评 → 下次安排
            </text>
          </>
        )}
      </svg>
    </div>
  )
}
