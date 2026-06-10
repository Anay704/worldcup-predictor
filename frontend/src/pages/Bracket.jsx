import { Link } from 'react-router-dom'
import { useApi, pct } from '../api.js'
import { Flag, HBar, Skeleton, ErrorNote } from '../components/ui.jsx'

function GroupCard({ letter, names, teams }) {
  const sorted = [...names].sort((a, b) => teams[b].p_group_win - teams[a].p_group_win)
  return (
    <div className="card fade-in">
      <div className="card-label">Group {letter}</div>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 11 }}>
        {sorted.map((t) => (
          <Link to={`/team/${encodeURIComponent(t)}`} key={t}
            style={{ display: 'grid', gridTemplateColumns: '24px 1fr 90px 44px', gap: 9, alignItems: 'center' }}>
            <Flag team={t} size={21} />
            <span style={{ fontWeight: 600, fontSize: 13.5, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{t}</span>
            <HBar value={teams[t].p_r32} height={6} color={teams[t].p_r32 > 0.5 ? 'var(--accent)' : 'var(--cyan)'} />
            <span className="num" style={{ fontSize: 11.5, color: 'var(--text-dim)', textAlign: 'right' }}>{pct(teams[t].p_r32)}</span>
          </Link>
        ))}
      </div>
    </div>
  )
}

function StageHeat({ teams }) {
  const stages = [
    ['p_r32', 'R32'], ['p_r16', 'R16'], ['p_qf', 'QF'],
    ['p_sf', 'SF'], ['p_final', 'Final'], ['p_champion', 'Title'],
  ]
  const rows = Object.entries(teams).sort((a, b) => b[1].p_champion - a[1].p_champion).slice(0, 16)
  return (
    <div className="card fade-in" style={{ overflowX: 'auto' }}>
      <div className="card-label">Run-deep probabilities — top 16</div>
      <table className="data" style={{ minWidth: 560 }}>
        <thead>
          <tr><th>Team</th>{stages.map(([, s]) => <th key={s} style={{ textAlign: 'right' }}>{s}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map(([name, t]) => (
            <tr key={name} className="rowlink" onClick={() => (window.location.href = `/team/${encodeURIComponent(name)}`)}>
              <td><span style={{ display: 'flex', gap: 8, alignItems: 'center', fontWeight: 600 }}><Flag team={name} size={18} />{name}</span></td>
              {stages.map(([k]) => {
                const v = t[k]
                return (
                  <td key={k} className="num" style={{ textAlign: 'right' }}>
                    <span style={{
                      padding: '2px 7px', borderRadius: 6,
                      background: `rgba(163,230,53,${Math.min(0.55, v * 0.8)})`,
                      color: v > 0.4 ? '#0b0f07' : 'var(--text-dim)',
                      fontWeight: v > 0.4 ? 700 : 450,
                    }}>
                      {pct(v)}
                    </span>
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function KnockoutTree({ bracket }) {
  const cols = [
    ['Round of 32', bracket.r32],
    ['Round of 16', bracket.knockout.filter((m) => m.match <= 96)],
    ['Quarter-finals', bracket.knockout.filter((m) => m.match >= 97 && m.match <= 100)],
    ['Semi-finals', bracket.knockout.filter((m) => m.match === 101 || m.match === 102)],
    ['Final', bracket.knockout.filter((m) => m.match === 104)],
  ]
  const label = (s) =>
    s.startsWith('3') ? `3rd ${s.slice(1).split('').join('/')}` :
    s.startsWith('W') ? `Winner ${s.slice(1)}` :
    s.startsWith('L') ? `Loser ${s.slice(1)}` :
    s[0] === '1' ? `Winner ${s[1]}` : `Runner-up ${s[1]}`
  return (
    <div className="card fade-in" style={{ overflowX: 'auto' }}>
      <div className="card-label">Knockout path — official FIFA bracket</div>
      <div style={{ display: 'flex', gap: 18, minWidth: 1100, alignItems: 'stretch' }}>
        {cols.map(([name, matches]) => (
          <div key={name} style={{ flex: 1, display: 'flex', flexDirection: 'column' }}>
            <div style={{ fontSize: 11, fontWeight: 700, letterSpacing: '0.1em', textTransform: 'uppercase', color: 'var(--text-faint)', marginBottom: 10 }}>{name}</div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8, flex: 1, justifyContent: 'space-around' }}>
              {matches.map((m) => (
                <div key={m.match} style={{
                  border: '1px solid var(--border)', borderRadius: 10, padding: '8px 10px',
                  background: 'var(--panel)', fontSize: 12,
                }}>
                  <div style={{ color: 'var(--text-faint)', fontSize: 10, marginBottom: 3 }} className="num">
                    M{m.match} · {m.date.slice(5)}
                  </div>
                  <div style={{ fontWeight: 600 }}>{label(m.home_slot)}</div>
                  <div style={{ color: 'var(--text-dim)' }}>vs {label(m.away_slot)}</div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

export default function Bracket() {
  const { data, error, loading } = useApi('/api/bracket')
  if (error) return <ErrorNote error={error} />
  if (loading) return <Skeleton h={500} />
  const { groups, teams } = data
  return (
    <>
      <h1 className="page-title">Bracket explorer</h1>
      <p className="page-sub">
        Twelve groups, best-thirds advancement, then a 32-team knockout. Bars show each
        team's probability of reaching the knockout rounds across 10,000 simulations.
      </p>
      <div className="bento" style={{ gridTemplateColumns: 'repeat(auto-fill, minmax(255px, 1fr))', marginBottom: 16 }}>
        {Object.entries(groups).map(([g, names]) => (
          <GroupCard key={g} letter={g} names={names} teams={teams} />
        ))}
      </div>
      <div style={{ display: 'grid', gap: 16 }}>
        <StageHeat teams={teams} />
        <KnockoutTree bracket={data} />
      </div>
    </>
  )
}
