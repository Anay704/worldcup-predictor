import { Link } from 'react-router-dom'
import { useApi, pct } from '../api.js'
import { Flag, Skeleton, ErrorNote } from '../components/ui.jsx'

export default function Teams() {
  const { data, error, loading } = useApi('/api/teams')
  if (error) return <ErrorNote error={error} />
  if (loading) return <Skeleton h={500} />

  const byGroup = {}
  Object.entries(data).forEach(([name, t]) => {
    (byGroup[t.group] ??= []).push([name, t])
  })

  return (
    <>
      <h1 className="page-title">All 48 teams</h1>
      <p className="page-sub">Pick a team for its full profile — form, Elo history, fixtures, shooters and live news.</p>
      {Object.keys(byGroup).sort().map((g) => (
        <section key={g} style={{ marginBottom: 26 }} className="fade-in">
          <h3 style={{ fontSize: 13, color: 'var(--text-faint)', letterSpacing: '0.12em', margin: '0 0 10px' }}>GROUP {g}</h3>
          <div className="bento" style={{ gridTemplateColumns: 'repeat(auto-fill, minmax(230px, 1fr))' }}>
            {byGroup[g].sort((a, b) => b[1].p_champion - a[1].p_champion).map(([name, t]) => (
              <Link to={`/team/${encodeURIComponent(name)}`} key={name} className="card hoverable" style={{ padding: '15px 17px', display: 'flex', alignItems: 'center', gap: 12 }}>
                <Flag team={name} size={30} />
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontWeight: 650, fontSize: 14.5, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{name}</div>
                  <div className="num" style={{ fontSize: 11.5, color: 'var(--text-dim)' }}>
                    Elo {t.elo} · title {pct(t.p_champion, 1)}
                  </div>
                </div>
              </Link>
            ))}
          </div>
        </section>
      ))}
    </>
  )
}
