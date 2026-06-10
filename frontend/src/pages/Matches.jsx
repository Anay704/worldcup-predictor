import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useApi, pct } from '../api.js'
import { Flag, ProbBar, Skeleton, ErrorNote } from '../components/ui.jsx'

const fmtDate = (d) =>
  new Date(d + 'T12:00:00Z').toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' })

function FixtureRow({ f }) {
  const fav = f.p_home > f.p_away ? f.home : f.away
  return (
    <div className="card hoverable" style={{ padding: '16px 20px' }}>
      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(180px, 1.2fr) 2fr auto', gap: 18, alignItems: 'center' }}>
        <div>
          <Link to={`/team/${encodeURIComponent(f.home)}`} style={{ display: 'flex', alignItems: 'center', gap: 9, fontWeight: 650, fontSize: 15, marginBottom: 6 }}>
            <Flag team={f.home} size={20} /> {f.home}
            {fav === f.home && <span className="chip accent" style={{ fontSize: 10, padding: '1px 6px' }}>FAV</span>}
          </Link>
          <Link to={`/team/${encodeURIComponent(f.away)}`} style={{ display: 'flex', alignItems: 'center', gap: 9, fontWeight: 650, fontSize: 15 }}>
            <Flag team={f.away} size={20} /> {f.away}
            {fav === f.away && <span className="chip accent" style={{ fontSize: 10, padding: '1px 6px' }}>FAV</span>}
          </Link>
          <div style={{ fontSize: 11.5, color: 'var(--text-faint)', marginTop: 7 }}>
            {f.group ? `Group ${f.group}` : 'Knockout'} · {f.venue}
          </div>
        </div>
        <div>
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, color: 'var(--text-dim)', marginBottom: 5 }}>
            <span className="num">{f.home.split(' ')[0]} {pct(f.p_home)}</span>
            <span className="num">draw {pct(f.p_draw)}</span>
            <span className="num">{f.away.split(' ')[0]} {pct(f.p_away)}</span>
          </div>
          <ProbBar h={f.p_home} d={f.p_draw} a={f.p_away} />
          <div style={{ display: 'flex', gap: 8, marginTop: 9, flexWrap: 'wrap' }}>
            {f.final && <span className="chip accent">FT {f.score}</span>}
            <span className="chip">odds {f.odds_home} · {f.odds_draw} · {f.odds_away}</span>
            <span className="chip cyan">xG {f.xg_home} – {f.xg_away}</span>
            {!f.final && <span className="chip">likely {f.top_scores[0].score}</span>}
            {f.motm && (
              <span className="chip" title="goal-involvement heuristic, not a trained model">
                MOTM pick · {f.motm.player}
              </span>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

export default function Matches() {
  const { data, error, loading } = useApi('/api/fixtures')
  const [group, setGroup] = useState('all')
  const [q, setQ] = useState('')

  const byDate = useMemo(() => {
    if (!data) return []
    const filtered = data.filter(
      (f) =>
        (group === 'all' || f.group === group) &&
        (!q || `${f.home} ${f.away}`.toLowerCase().includes(q.toLowerCase())),
    )
    const m = new Map()
    filtered.forEach((f) => {
      if (!m.has(f.date)) m.set(f.date, [])
      m.get(f.date).push(f)
    })
    return [...m.entries()]
  }, [data, group, q])

  if (error) return <ErrorNote error={error} />

  return (
    <>
      <h1 className="page-title">Group-stage matches</h1>
      <p className="page-sub">
        All 72 fixtures with model win/draw/loss probabilities, fair (margin-free) odds,
        expected goals and likeliest scorelines.
      </p>
      <div style={{ display: 'flex', gap: 12, marginBottom: 26, flexWrap: 'wrap' }}>
        <input className="input" placeholder="Search team…" value={q}
          aria-label="search team" onChange={(e) => setQ(e.target.value)} />
        <select className="select" value={group} aria-label="filter by group"
          onChange={(e) => setGroup(e.target.value)}>
          <option value="all">All groups</option>
          {'ABCDEFGHIJKL'.split('').map((g) => <option key={g} value={g}>Group {g}</option>)}
        </select>
      </div>
      {loading && <Skeleton h={400} />}
      {byDate.map(([date, fixtures]) => (
        <section key={date} style={{ marginBottom: 30 }} className="fade-in">
          <h3 style={{ fontSize: 14, color: 'var(--text-dim)', fontWeight: 600, margin: '0 0 12px', letterSpacing: '0.04em' }}>
            {fmtDate(date)}
          </h3>
          <div style={{ display: 'grid', gap: 12 }}>
            {fixtures.map((f) => <FixtureRow key={f.match} f={f} />)}
          </div>
        </section>
      ))}
    </>
  )
}
