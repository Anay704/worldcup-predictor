// Attacking-half football pitch, goal at the top. StatsBomb coords:
// pitch is 120x80, attacking goal at x=120, y=40. We map (x, y) ->
// svg (sx = y, sy = 120 - x) so the half pitch is an 80x60 viewBox.
const LINE = 'rgba(255,255,255,0.18)'

export function Pitch({ children, height = 460 }) {
  return (
    <svg
      viewBox="-2 -3 84 65"
      style={{ width: '100%', height, display: 'block' }}
      role="img"
      aria-label="football pitch shot map"
    >
      <defs>
        <linearGradient id="grass" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="rgba(163,230,53,0.07)" />
          <stop offset="100%" stopColor="rgba(163,230,53,0.015)" />
        </linearGradient>
      </defs>
      <rect x="0" y="0" width="80" height="60" rx="1.5" fill="url(#grass)" stroke={LINE} strokeWidth="0.35" />
      {/* penalty box: y 18..62 -> sx 18..62, depth 18 */}
      <rect x="18" y="0" width="44" height="18" fill="none" stroke={LINE} strokeWidth="0.35" />
      {/* six yard box */}
      <rect x="30" y="0" width="20" height="6" fill="none" stroke={LINE} strokeWidth="0.35" />
      {/* goal mouth (36..44) */}
      <rect x="36" y="-2" width="8" height="2" fill="none" stroke="rgba(255,255,255,0.5)" strokeWidth="0.4" />
      {/* penalty spot + arc */}
      <circle cx="40" cy="12" r="0.5" fill={LINE} />
      <path d="M 31.9 18 A 10 10 0 0 0 48.1 18" fill="none" stroke={LINE} strokeWidth="0.35" />
      {/* halfway line + center arc */}
      <line x1="0" y1="60" x2="80" y2="60" stroke={LINE} strokeWidth="0.35" />
      <path d="M 30 60 A 10 10 0 0 1 50 60" fill="none" stroke={LINE} strokeWidth="0.35" />
      {children}
    </svg>
  )
}

export const toSvg = (x, y) => ({ sx: y, sy: 120 - x })

export function ShotDots({ shots }) {
  return (
    <g>
      {shots.map((s, i) => {
        const { sx, sy } = toSvg(s.x, s.y)
        const r = 0.55 + s.xg * 2.2
        return s.goal ? (
          <circle key={i} cx={sx} cy={sy} r={r}
            fill="rgba(163,230,53,0.85)" stroke="#0b0f07" strokeWidth="0.18">
            <title>{`${s.player} — goal, xG ${s.xg.toFixed(2)}`}</title>
          </circle>
        ) : (
          <circle key={i} cx={sx} cy={sy} r={r}
            fill="rgba(34,211,238,0.22)" stroke="rgba(34,211,238,0.55)" strokeWidth="0.16">
            <title>{`${s.player} — no goal, xG ${s.xg.toFixed(2)}`}</title>
          </circle>
        )
      })}
    </g>
  )
}

export function DangerGrid({ cells }) {
  const maxXg = Math.max(...cells.map((c) => c.xg))
  return (
    <g>
      {cells.map((c, i) => {
        // gx: (x-60)/5 -> sy = 60 - (gx+1)*5 ; gy: y/10 -> sx = gy*10
        const sx = c.gy * 10
        const sy = 60 - (c.gx + 1) * 5
        const alpha = Math.min(0.85, (c.xg / maxXg) * 0.95)
        return (
          <rect key={i} x={sx} y={sy} width="10" height="5"
            fill={`rgba(251,191,36,${alpha})`} stroke="none">
            <title>{`avg xG ${(c.xg).toFixed(3)} · ${c.shots} shots · ${(c.conversion * 100).toFixed(1)}% scored`}</title>
          </rect>
        )
      })}
    </g>
  )
}
