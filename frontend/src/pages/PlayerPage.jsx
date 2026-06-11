import { useParams, useSearchParams, Link } from 'react-router-dom'
import { useApi } from '../api.js'
import { Flag, Skeleton, ErrorNote } from '../components/ui.jsx'
import { FullPitch, HeatZones } from '../components/Pitch.jsx'

function Avatar({ photo, name, size = 110 }) {
  if (photo) {
    return <img src={photo} alt={name} width={size} height={size}
      style={{ borderRadius: 22, objectFit: 'cover', objectPosition: 'top', background: '#141a24', border: '1px solid var(--border-strong)' }} />
  }
  const initials = name.split(' ').map((w) => w[0]).slice(0, 2).join('')
  return (
    <div style={{
      width: size, height: size, borderRadius: 22, display: 'grid', placeItems: 'center',
      background: 'linear-gradient(140deg, #1a2330, #0c1017)', border: '1px solid var(--border-strong)',
      fontFamily: 'var(--font-display)', fontSize: size / 3, fontWeight: 700, color: 'var(--text-dim)',
    }}>{initials}</div>
  )
}

function Delta({ now, prev }) {
  if (now == null || prev == null) return null
  if (now > prev) return <span style={{ color: 'var(--accent)', fontSize: 12 }}>▲</span>
  if (now < prev) return <span style={{ color: 'var(--rose)', fontSize: 12 }}>▼</span>
  return <span style={{ color: 'var(--text-faint)', fontSize: 12 }}>—</span>
}

function SeasonGrid({ d }) {
  const fb = d.fbref
  if (fb?.seasons?.length) {
    const cur = fb.seasons[fb.seasons.length - 1]
    const prev = fb.seasons[fb.seasons.length - 2] || {}
    const rows = [
      ['Goals', 'goals'], ['Assists', 'assists'], ['xG', 'xg'],
      ['xA', 'xg_assist'], ['Prog. carries', 'progressive_carries'],
      ['Key passes', 'key_passes'], ['Minutes', 'minutes'],
    ]
    return (
      <table className="data">
        <thead><tr><th /><th style={{ textAlign: 'right' }}>{prev.season ?? 'last'}</th><th style={{ textAlign: 'right' }}>{cur.season} </th><th /></tr></thead>
        <tbody>
          {rows.map(([label, k]) => (
            <tr key={k}>
              <td style={{ fontWeight: 550 }}>{label}</td>
              <td className="num" style={{ textAlign: 'right', color: 'var(--text-dim)' }}>{prev[k] ?? '–'}</td>
              <td className="num" style={{ textAlign: 'right', fontWeight: 700 }}>{cur[k] ?? '–'}</td>
              <td style={{ width: 20 }}><Delta now={cur[k]} prev={prev[k]} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    )
  }
  const career = d.career || []
  if (career.length) {
    const cur = career[career.length - 1]
    const prev = career[career.length - 2] || {}
    return (
      <>
        <table className="data">
          <thead><tr><th /><th style={{ textAlign: 'right' }}>{prev.season ?? 'last'}</th><th style={{ textAlign: 'right' }}>{cur.season}</th><th /></tr></thead>
          <tbody>
            <tr><td style={{ fontWeight: 550 }}>Club</td>
              <td style={{ textAlign: 'right', color: 'var(--text-dim)', fontSize: 12.5 }}>{prev.club ?? '–'}</td>
              <td style={{ textAlign: 'right', fontSize: 12.5 }}>{cur.club}</td><td /></tr>
            <tr><td style={{ fontWeight: 550 }}>Appearances</td>
              <td className="num" style={{ textAlign: 'right', color: 'var(--text-dim)' }}>{prev.apps ?? '–'}</td>
              <td className="num" style={{ textAlign: 'right', fontWeight: 700 }}>{cur.apps}</td>
              <td style={{ width: 20 }}><Delta now={cur.apps} prev={prev.apps} /></td></tr>
            <tr><td style={{ fontWeight: 550 }}>Goals</td>
              <td className="num" style={{ textAlign: 'right', color: 'var(--text-dim)' }}>{prev.goals ?? '–'}</td>
              <td className="num" style={{ textAlign: 'right', fontWeight: 700 }}>{cur.goals}</td>
              <td style={{ width: 20 }}><Delta now={cur.goals} prev={prev.goals} /></td></tr>
          </tbody>
        </table>
        <p style={{ fontSize: 11.5, color: 'var(--text-faint)', margin: '10px 0 0' }}>
          Club totals from Wikipedia. Detailed advanced stats unavailable for this player.
        </p>
      </>
    )
  }
  return <p style={{ color: 'var(--text-faint)', fontSize: 13.5, margin: 0 }}>No detailed stats available.</p>
}

function FormDots({ matches }) {
  if (!matches?.length) return <p style={{ color: 'var(--text-faint)', fontSize: 13, margin: 0 }}>No recent matches.</p>
  const color = { W: '#a3e635', D: '#eab308', L: '#fb7185' }
  return (
    <div style={{ display: 'flex', gap: 10 }}>
      {matches.map((m, i) => (
        <div key={i} title={`${m.date} vs ${m.opponent} ${m.score} (${m.result})${m.scored ? ' — scored' : ''}`}
          style={{ textAlign: 'center', cursor: 'default' }}>
          <div style={{
            width: 30, height: 30, borderRadius: '50%', display: 'grid', placeItems: 'center',
            background: color[m.result], color: '#0b0f07', fontWeight: 700, fontSize: 12,
            fontFamily: 'var(--font-mono)',
            boxShadow: m.scored ? '0 0 0 2.5px var(--accent)' : 'none',
          }}>{m.result}</div>
          <div style={{ fontSize: 9.5, color: 'var(--text-faint)', marginTop: 4, maxWidth: 52, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
            {m.opponent}
          </div>
        </div>
      ))}
    </div>
  )
}

export default function PlayerPage() {
  const { name } = useParams()
  const [params] = useSearchParams()
  const team = params.get('team') || ''
  const q = team ? `?team=${encodeURIComponent(team)}` : ''
  const stats = useApi(`/api/players/${encodeURIComponent(name)}/stats${q}`)
  const heat = useApi(`/api/players/${encodeURIComponent(name)}/heatmap${q}`)

  if (stats.error) return <ErrorNote error={stats.error} />
  if (stats.loading) {
    return (
      <div style={{ display: 'grid', gap: 16 }}>
        <Skeleton h={150} /><Skeleton h={300} /><Skeleton h={420} />
      </div>
    )
  }
  const d = stats.data

  return (
    <>
      <div style={{ marginBottom: 18 }} className="fade-in">
        <Link to={d.team ? `/team/${encodeURIComponent(d.team)}` : '/teams'}
          style={{ fontSize: 13, color: 'var(--accent)', fontWeight: 600 }}>
          ← Back to {d.team || 'teams'}
        </Link>
      </div>

      <header className="fade-in" style={{ display: 'flex', gap: 22, alignItems: 'center', flexWrap: 'wrap', marginBottom: 26 }}>
        <Avatar photo={d.photo} name={d.name} />
        <div style={{ flex: 1, minWidth: 240 }}>
          <h1 className="page-title" style={{ marginBottom: 4, display: 'flex', alignItems: 'center', gap: 12 }}>
            {d.name}
            {d.number != null && <span className="num" style={{ color: 'var(--text-faint)', fontSize: 22 }}>#{d.number}</span>}
          </h1>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <span className="chip"><Flag team={d.team} size={14} /> {d.team}</span>
            {d.position && <span className="chip cyan">{d.position}</span>}
            {d.club && <span className="chip">{d.club}</span>}
            {d.age != null && <span className="chip">age {d.age}</span>}
            <span className="chip accent">{d.caps} caps · {d.nt_goals} NT goals</span>
          </div>
        </div>
      </header>

      <div className="bento bento-12">
        <div className="card fade-in" style={{ gridColumn: 'span 5' }}>
          <div className="card-label">Season comparison</div>
          <SeasonGrid d={d} />
          {d.tournament && (
            <div style={{ marginTop: 16 }}>
              <div className="card-label" style={{ marginBottom: 8 }}>Major tournaments (our xG model)</div>
              <div style={{ display: 'flex', gap: 24 }}>
                {[['shots', d.tournament.shots], ['goals', d.tournament.goals], ['xG', d.tournament.xg]].map(([l, v]) => (
                  <div key={l}>
                    <div className="num" style={{ fontSize: 22, fontWeight: 600, color: l === 'xG' ? 'var(--cyan)' : 'var(--text)' }}>{v}</div>
                    <div style={{ fontSize: 11, color: 'var(--text-faint)' }}>{l}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
          <div style={{ marginTop: 18 }}>
            <div className="card-label" style={{ marginBottom: 10 }}>Last 5 — national team</div>
            <FormDots matches={d.recent_team_matches} />
          </div>
        </div>

        <div className="card fade-in" style={{ gridColumn: 'span 7' }}>
          <div className="card-label" style={{ display: 'flex', justifyContent: 'space-between' }}>
            <span>Action heatmap</span>
            {heat.data && (
              <span style={{ textTransform: 'none', letterSpacing: 0, color: heat.data.source === 'statsbomb' ? 'var(--accent)' : 'var(--amber)' }}>
                {heat.data.source_note}
              </span>
            )}
          </div>
          {heat.data
            ? <FullPitch><HeatZones grid={heat.data.grid} /></FullPitch>
            : <Skeleton h={400} />}
          <p style={{ fontSize: 11.5, color: 'var(--text-faint)', margin: '8px 0 0' }}>
            Attacking left → right · passes, carries, receipts, dribbles and shots
          </p>
        </div>

        <div className="card fade-in" style={{ gridColumn: 'span 12' }}>
          <div className="card-label">Career — season by season</div>
          {d.career?.length ? (
            <div style={{ maxHeight: 320, overflow: 'auto' }}>
              <table className="data">
                <thead><tr><th>Season</th><th>Club</th><th style={{ textAlign: 'right' }}>Apps</th><th style={{ textAlign: 'right' }}>Goals</th></tr></thead>
                <tbody>
                  {[...d.career].reverse().map((c, i) => (
                    <tr key={i}>
                      <td className="num">{c.season}</td>
                      <td style={{ fontWeight: 550 }}>{c.club}</td>
                      <td className="num" style={{ textAlign: 'right' }}>{c.apps}</td>
                      <td className="num" style={{ textAlign: 'right', color: c.goals > 0 ? 'var(--accent)' : 'inherit' }}>{c.goals}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p style={{ color: 'var(--text-faint)', fontSize: 13.5, margin: 0 }}>No career data available for this player.</p>
          )}
        </div>
      </div>
    </>
  )
}
