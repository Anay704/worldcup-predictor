const FLAG_CODES = {
  Mexico: 'mx', 'South Africa': 'za', 'South Korea': 'kr',
  'Czech Republic': 'cz', Canada: 'ca', 'Bosnia and Herzegovina': 'ba',
  Qatar: 'qa', Switzerland: 'ch', Haiti: 'ht', Scotland: 'gb-sct',
  Brazil: 'br', Morocco: 'ma', 'United States': 'us', Paraguay: 'py',
  Australia: 'au', Turkey: 'tr', 'Ivory Coast': 'ci', Ecuador: 'ec',
  Germany: 'de', 'Curaçao': 'cw', Netherlands: 'nl', Japan: 'jp',
  Sweden: 'se', Tunisia: 'tn', Iran: 'ir', 'New Zealand': 'nz',
  Belgium: 'be', Egypt: 'eg', 'Saudi Arabia': 'sa', Uruguay: 'uy',
  Spain: 'es', 'Cape Verde': 'cv', France: 'fr', Senegal: 'sn',
  Iraq: 'iq', Norway: 'no', Argentina: 'ar', Algeria: 'dz',
  Austria: 'at', Jordan: 'jo', Portugal: 'pt', 'DR Congo': 'cd',
  Uzbekistan: 'uz', Colombia: 'co', Ghana: 'gh', Panama: 'pa',
  England: 'gb-eng', Croatia: 'hr',
}

export function Flag({ team, size = 20 }) {
  const code = FLAG_CODES[team]
  if (!code) return null
  return (
    <img
      className="flag"
      src={`https://flagcdn.com/w40/${code}.png`}
      srcSet={`https://flagcdn.com/w80/${code}.png 2x`}
      width={size}
      height={Math.round(size * 0.75)}
      alt={`${team} flag`}
      loading="lazy"
      style={{ objectFit: 'cover' }}
    />
  )
}

export function ProbBar({ h, d, a, height = 7 }) {
  return (
    <div className="probbar" style={{ height }} role="img"
      aria-label={`home ${(h * 100).toFixed(0)}%, draw ${(d * 100).toFixed(0)}%, away ${(a * 100).toFixed(0)}%`}>
      <div className="seg-h" style={{ width: `${h * 100}%` }} />
      <div className="seg-d" style={{ width: `${d * 100}%` }} />
      <div className="seg-a" style={{ width: `${a * 100}%` }} />
    </div>
  )
}

export function HBar({ value, max = 1, color = 'var(--accent)', height = 8 }) {
  return (
    <div style={{ background: 'var(--panel-strong)', borderRadius: 99, height, overflow: 'hidden' }}>
      <div
        style={{
          width: `${Math.min(100, (value / max) * 100)}%`,
          background: color, height: '100%', borderRadius: 99,
          transition: 'width 0.6s cubic-bezier(0.2, 0.7, 0.3, 1)',
        }}
      />
    </div>
  )
}

export function Skeleton({ h = 120 }) {
  return <div className="skeleton" style={{ height: h }} />
}

export function ErrorNote({ error }) {
  return (
    <div className="card" style={{ borderColor: 'rgba(251,113,133,0.4)' }}>
      <strong style={{ color: 'var(--rose)' }}>Backend unreachable.</strong>{' '}
      <span style={{ color: 'var(--text-dim)' }}>
        Start it with{' '}
        <code className="num" style={{ fontSize: 12 }}>
          .venv/bin/uvicorn backend.api.main:app --port 8000
        </code>{' '}
        — {String(error)}
      </span>
    </div>
  )
}
