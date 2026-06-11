import { useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import {
  LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, ReferenceLine,
} from 'recharts'
import { useApi, pct, FOLLOW_KEY } from '../api.js'
import { Flag, HBar, ProbBar, Skeleton, ErrorNote } from '../components/ui.jsx'

const STAGES = [
  ['p_r32', 'Reach knockouts'], ['p_r16', 'Round of 16'], ['p_qf', 'Quarter-final'],
  ['p_sf', 'Semi-final'], ['p_final', 'Final'], ['p_champion', 'Champions'],
]

function FormChips({ history }) {
  const recent = history.slice(-10)
  const color = { W: 'var(--win)', D: '#424c5c', L: 'var(--loss)' }
  return (
    <div style={{ display: 'flex', gap: 5 }}>
      {recent.map((m, i) => (
        <span key={i} title={`${m.date} vs ${m.opponent} ${m.score} (${m.tournament})`}
          style={{
            width: 24, height: 24, borderRadius: 7, display: 'grid', placeItems: 'center',
            background: color[m.result], color: m.result === 'D' ? 'var(--text)' : '#0b0f07',
            fontSize: 11, fontWeight: 700, fontFamily: 'var(--font-mono)', cursor: 'default',
          }}>
          {m.result}
        </span>
      ))}
    </div>
  )
}

function News({ name, kind = 'news' }) {
  const { data, error } = useApi(`/api/team/${encodeURIComponent(name)}/${kind}`)
  if (error) return <p style={{ color: 'var(--text-faint)', fontSize: 13 }}>News unavailable right now.</p>
  if (!data) return <Skeleton h={180} />
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      {data.slice(0, 8).map((n, i) => (
        <a key={i} href={n.link} target="_blank" rel="noreferrer"
          style={{ display: 'block', paddingBottom: 11, borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
          <div style={{ fontSize: 13.5, fontWeight: 550, lineHeight: 1.4 }}>{n.title}</div>
          <div style={{ fontSize: 11.5, color: 'var(--text-faint)', marginTop: 3 }}>
            {n.source} · {n.published ? new Date(n.published).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) : ''}
          </div>
        </a>
      ))}
    </div>
  )
}

export default function Team() {
  const { name } = useParams()
  const { data, error, loading } = useApi(`/api/team/${encodeURIComponent(name)}`)
  const [followed, setFollowed] = useState(localStorage.getItem(FOLLOW_KEY) === name)

  if (error) return <ErrorNote error={error} />
  if (loading) return <Skeleton h={500} />
  const { simulation: s, history, fixtures, shooters } = data
  const elo = history.map((h) => ({ date: h.date.slice(2, 7), elo: h.elo }))

  const toggleFollow = () => {
    if (followed) localStorage.removeItem(FOLLOW_KEY)
    else localStorage.setItem(FOLLOW_KEY, name)
    setFollowed(!followed)
  }

  return (
    <>
      <header style={{ display: 'flex', alignItems: 'center', gap: 18, margin: '6px 0 28px', flexWrap: 'wrap' }} className="fade-in">
        <Flag team={name} size={52} />
        <div style={{ flex: 1 }}>
          <h1 className="page-title" style={{ marginBottom: 2 }}>{name}</h1>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <span className="chip">Group {s.group}</span>
            <span className="chip accent">Elo {s.elo}</span>
            <span className="chip">exp. group points {s.exp_points}</span>
          </div>
        </div>
        <button onClick={toggleFollow}
          style={{
            cursor: 'pointer', border: '1px solid', borderRadius: 12, padding: '10px 20px',
            fontWeight: 650, fontSize: 13.5, transition: 'all 0.2s',
            background: followed ? 'var(--accent)' : 'transparent',
            color: followed ? '#0b0f07' : 'var(--accent)',
            borderColor: followed ? 'var(--accent)' : 'rgba(163,230,53,0.4)',
          }}>
          {followed ? 'Following ✓' : 'Follow team'}
        </button>
      </header>

      <div className="bento bento-12">
        <div className="card fade-in" style={{ gridColumn: 'span 4' }}>
          <div className="card-label">Tournament odds</div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {STAGES.map(([k, label]) => (
              <div key={k}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12.5, marginBottom: 4 }}>
                  <span style={{ color: 'var(--text-dim)' }}>{label}</span>
                  <span className="num" style={{ color: k === 'p_champion' ? 'var(--accent)' : 'var(--text)' }}>{pct(s[k], 1)}</span>
                </div>
                <HBar value={s[k]} height={6} color={k === 'p_champion' ? 'var(--accent)' : 'var(--cyan)'} />
              </div>
            ))}
          </div>
          <div style={{ marginTop: 18 }}>
            <div className="card-label" style={{ marginBottom: 8 }}>Last 10</div>
            <FormChips history={history} />
          </div>
        </div>

        <div className="card fade-in" style={{ gridColumn: 'span 8' }}>
          <div className="card-label">Elo rating since 2022</div>
          <ResponsiveContainer width="100%" height={250}>
            <LineChart data={elo} margin={{ top: 6, right: 8, bottom: 0, left: -18 }}>
              <XAxis dataKey="date" tick={{ fill: '#5d6878', fontSize: 11 }} tickLine={false} axisLine={{ stroke: 'rgba(255,255,255,0.08)' }} interval="preserveStartEnd" />
              <YAxis domain={['dataMin - 30', 'dataMax + 30']} tick={{ fill: '#5d6878', fontSize: 11 }} tickLine={false} axisLine={false} />
              <Tooltip contentStyle={{ background: '#0c1017', border: '1px solid rgba(255,255,255,0.12)', borderRadius: 10, fontSize: 12.5 }} labelStyle={{ color: '#98a2b3' }} />
              <ReferenceLine y={s.elo} stroke="rgba(163,230,53,0.25)" strokeDasharray="4 4" />
              <Line type="monotone" dataKey="elo" stroke="#a3e635" strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
            </LineChart>
          </ResponsiveContainer>

          <div className="card-label" style={{ margin: '18px 0 10px' }}>Group fixtures</div>
          <div style={{ display: 'grid', gap: 10 }}>
            {fixtures.map((f) => (
              <div key={f.match} style={{ display: 'grid', gridTemplateColumns: '120px 1fr 130px', gap: 12, alignItems: 'center', fontSize: 13 }}>
                <span className="num" style={{ color: 'var(--text-faint)', fontSize: 11.5 }}>{f.date}</span>
                <span style={{ display: 'flex', gap: 8, alignItems: 'center', fontWeight: 600 }}>
                  <Flag team={f.home} size={16} /> {f.home} <span style={{ color: 'var(--text-faint)' }}>v</span> <Flag team={f.away} size={16} /> {f.away}
                </span>
                <ProbBar h={f.p_home} d={f.p_draw} a={f.p_away} height={6} />
              </div>
            ))}
          </div>
        </div>

        <div className="card fade-in" style={{ gridColumn: 'span 6' }}>
          <div className="card-label">Shooters — international tournaments</div>
          {shooters.length === 0
            ? <p style={{ color: 'var(--text-faint)', fontSize: 13 }}>No tournament shot data for this team yet (first WC appearance or no recent major tournament).</p>
            : (
              <table className="data">
                <thead><tr><th>Player</th><th style={{ textAlign: 'right' }}>Shots</th><th style={{ textAlign: 'right' }}>Goals</th><th style={{ textAlign: 'right' }}>xG</th></tr></thead>
                <tbody>
                  {shooters.slice(0, 8).map((p) => (
                    <tr key={p.player}>
                      <td style={{ fontWeight: 550 }}>{p.player}</td>
                      <td className="num" style={{ textAlign: 'right' }}>{p.shots}</td>
                      <td className="num" style={{ textAlign: 'right' }}>{p.goals}</td>
                      <td className="num" style={{ textAlign: 'right', color: 'var(--cyan)' }}>{p.xg.toFixed(1)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          <Link to="/xg" style={{ display: 'inline-block', marginTop: 12, fontSize: 13, color: 'var(--accent)', fontWeight: 600 }}>
            Shot map in xG Lab →
          </Link>
        </div>

        <div className="card fade-in" style={{ gridColumn: 'span 6' }}>
          <div className="card-label">Latest news</div>
          <News name={name} />
        </div>

        {data.squad?.length > 0 && (
          <div className="card fade-in" style={{ gridColumn: 'span 7' }}>
            <div className="card-label">Confirmed 26-man squad</div>
            {['Goalkeeper', 'Defender', 'Midfielder', 'Attacker'].map((pos) => {
              const group = data.squad.filter((p) => p.position === pos)
              if (!group.length) return null
              return (
                <div key={pos} style={{ marginBottom: 14 }}>
                  <div style={{ fontSize: 10.5, fontWeight: 700, letterSpacing: '0.12em', textTransform: 'uppercase', color: 'var(--text-faint)', marginBottom: 8 }}>
                    {pos}s
                  </div>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 7 }}>
                    {group.map((p) => (
                      <Link key={p.name}
                        to={`/player/${encodeURIComponent(p.name)}?team=${encodeURIComponent(name)}`}
                        title={`${p.club ?? ''} · ${p.caps ?? 0} caps — view profile`}
                        style={{
                          display: 'inline-flex', alignItems: 'center', gap: 7,
                          padding: '4px 11px 4px 5px', borderRadius: 99, fontSize: 12.5,
                          background: 'var(--panel-strong)', border: '1px solid var(--border)',
                          cursor: 'pointer', transition: 'border-color 0.18s',
                        }}>
                        {p.photo && (
                          <img src={p.photo} alt="" width={22} height={22} loading="lazy"
                            style={{ borderRadius: '50%', objectFit: 'cover', objectPosition: 'top', background: '#1a2230' }} />
                        )}
                        <span className="num" style={{ color: 'var(--text-faint)', fontSize: 10.5 }}>{p.number ?? '–'}</span>
                        <span style={{ fontWeight: 550 }}>{p.name}</span>
                      </Link>
                    ))}
                  </div>
                </div>
              )
            })}
          </div>
        )}

        <div className="card fade-in" style={{ gridColumn: 'span 5' }}>
          <div className="card-label" style={{ color: 'var(--amber)' }}>
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true" style={{ color: 'var(--amber)' }}><path d="M12 9v4m0 4h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/></svg>
            Injury watch
          </div>
          <News name={name} kind="injuries" />
        </div>
      </div>
    </>
  )
}
