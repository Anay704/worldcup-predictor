import { Link } from 'react-router-dom'
import { useApi, usePoll, pct, FOLLOW_KEY } from '../api.js'
import { Flag, HBar, ProbBar, Skeleton, ErrorNote } from '../components/ui.jsx'
import { Pitch, DangerGrid } from '../components/Pitch.jsx'

function LiveStrip() {
  const { data } = usePoll('/api/live', 60000)
  if (!data?.matches?.length) return null
  const anyLive = data.matches.some((m) => m.state === 'in')
  const meta = data.sim_meta
  return (
    <div className="fade-in" style={{ margin: '0 0 22px' }}>
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'stretch' }}>
        {data.matches.map((m) => {
          const probs = m.state === 'in' && m.live ? m.live : m.pre
          return (
            <Link key={m.id} to="/live" className="card hoverable"
              style={{ padding: '12px 16px', minWidth: 250, flex: '1 1 250px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                <span style={{ fontSize: 10.5, letterSpacing: '0.1em', color: 'var(--text-faint)', fontWeight: 700 }}>
                  {m.group ? `GROUP ${m.group}` : 'KNOCKOUT'}
                </span>
                {m.state === 'in' ? (
                  <span className="chip accent" style={{ fontSize: 10, padding: '1px 8px', gap: 5 }}>
                    <span style={{ width: 6, height: 6, borderRadius: '50%', background: 'currentColor', animation: 'pulse 1.2s infinite' }} />
                    {m.display_clock}
                  </span>
                ) : m.state === 'post' ? (
                  <span className="chip" style={{ fontSize: 10, padding: '1px 8px' }}>FT</span>
                ) : (
                  <span className="chip cyan" style={{ fontSize: 10, padding: '1px 8px' }}>
                    {new Date(m.date).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })}
                  </span>
                )}
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginBottom: 8 }}>
                <span style={{ display: 'flex', gap: 7, alignItems: 'center', fontWeight: 650, fontSize: 13.5 }}>
                  <Flag team={m.home} size={17} />{m.home}
                </span>
                <span className="num" style={{ fontWeight: 700, fontSize: 15 }}>
                  {m.state === 'pre' ? 'v' : `${m.score_home}–${m.score_away}`}
                </span>
                <span style={{ display: 'flex', gap: 7, alignItems: 'center', fontWeight: 650, fontSize: 13.5 }}>
                  {m.away}<Flag team={m.away} size={17} />
                </span>
              </div>
              {probs && <ProbBar h={probs.p_home} d={probs.p_draw} a={probs.p_away} height={5} />}
            </Link>
          )
        })}
      </div>
      {(meta?.conditioned_matches > 0 || anyLive || data.resim_running) && (
        <div style={{ display: 'flex', gap: 8, marginTop: 10 }}>
          {meta?.conditioned_matches > 0 && (
            <span className="chip">{meta.conditioned_matches} results baked into the model</span>
          )}
          {data.resim_running && <span className="chip accent">re-simulating…</span>}
        </div>
      )}
    </div>
  )
}

const KICKOFF = new Date('2026-06-11T19:00:00Z')

function Hero() {
  const days = Math.max(0, Math.ceil((KICKOFF - Date.now()) / 86400000))
  return (
    <header style={{ margin: '18px 0 34px' }} className="fade-in">
      <div style={{ display: 'flex', gap: 8, marginBottom: 18, flexWrap: 'wrap' }}>
        <span className="chip accent">{days === 0 ? 'KICKOFF TODAY' : `KICKOFF IN ${days} DAY${days > 1 ? 'S' : ''}`}</span>
        <span className="chip">10,000 tournament simulations</span>
        <span className="chip">48,504 shots modeled</span>
        <span className="chip">Elo through Jun 8, 2026</span>
      </div>
      <h1 style={{ fontSize: 'clamp(34px, 5vw, 56px)', lineHeight: 1.05, maxWidth: 820 }}>
        Every match of the <span style={{ color: 'var(--accent)' }}>2026 World Cup</span>, priced by models.
      </h1>
      <p className="page-sub" style={{ marginTop: 14, fontSize: 16 }}>
        Win probabilities, fair odds, bracket paths, top-scorer races and an expected-goals
        engine benchmarked against industry xG — trained on 16 years of internationals
        and a half-century of shot data.
      </p>
    </header>
  )
}

function ChampionCard({ teams }) {
  const top = Object.entries(teams).sort((a, b) => b[1].p_champion - a[1].p_champion).slice(0, 10)
  const max = top[0][1].p_champion
  return (
    <div className="card fade-in" style={{ gridColumn: 'span 5', gridRow: 'span 2' }}>
      <div className="card-label">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M5 3h14v2h3v4c0 2.8-2 5.1-4.7 5.8A7 7 0 0 1 13 18.9V21h4v2H7v-2h4v-2.1a7 7 0 0 1-4.3-4.1C4 14.1 2 11.8 2 9V5h3V3zm0 4H4v2c0 1.5.9 2.9 2.2 3.5A7 7 0 0 1 5 9V7zm15 2V7h-1v2c0 1.2-.4 2.4-1.2 3.5C19.1 11.9 20 10.5 20 9z"/></svg>
        Champion probability
      </div>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 13 }}>
        {top.map(([name, t], i) => (
          <Link to={`/team/${encodeURIComponent(name)}`} key={name}
            style={{ display: 'grid', gridTemplateColumns: '18px 26px 1fr 110px 52px', gap: 10, alignItems: 'center' }}>
            <span className="num" style={{ color: 'var(--text-faint)', fontSize: 12 }}>{i + 1}</span>
            <Flag team={name} size={24} />
            <span style={{ fontWeight: 600, fontSize: 14.5 }}>{name}</span>
            <HBar value={t.p_champion} max={max} />
            <span className="num" style={{ textAlign: 'right', color: i === 0 ? 'var(--accent)' : 'var(--text-dim)', fontSize: 13.5 }}>
              {pct(t.p_champion, 1)}
            </span>
          </Link>
        ))}
      </div>
    </div>
  )
}

function ScorersCard({ scorers }) {
  return (
    <div className="card fade-in" style={{ gridColumn: 'span 4', gridRow: 'span 2' }}>
      <div className="card-label">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" strokeWidth="2"/><path d="M12 7l4.8 3.5-1.8 5.6H9l-1.8-5.6z"/></svg>
        Golden Boot race
      </div>
      <table className="data">
        <thead><tr><th>Player</th><th style={{ textAlign: 'right' }}>E[goals]</th><th style={{ textAlign: 'right' }}>Top scorer</th></tr></thead>
        <tbody>
          {scorers.slice(0, 9).map((s) => (
            <tr key={s.player + s.team}>
              <td>
                <span style={{ display: 'flex', alignItems: 'center', gap: 9 }}>
                  {s.photo ? (
                    <img src={s.photo} alt="" width={26} height={26} loading="lazy"
                      style={{ borderRadius: '50%', objectFit: 'cover', background: '#1a2230', flexShrink: 0 }} />
                  ) : (
                    <Flag team={s.team} size={18} />
                  )}
                  <span style={{ fontWeight: 550 }}>{s.player}</span>
                  <Flag team={s.team} size={14} />
                </span>
              </td>
              <td className="num" style={{ textAlign: 'right', color: 'var(--text-dim)' }}>{s.exp_goals.toFixed(1)}</td>
              <td className="num" style={{ textAlign: 'right', color: 'var(--cyan)' }}>{pct(s.p_top_scorer, 1)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function FixturesCard({ fixtures }) {
  const next = fixtures.slice(0, 6)
  return (
    <div className="card fade-in" style={{ gridColumn: 'span 3', gridRow: 'span 2' }}>
      <div className="card-label">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><rect x="3" y="4" width="18" height="17" rx="3"/><path d="M8 2v4M16 2v4M3 10h18"/></svg>
        Opening fixtures
      </div>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        {next.map((f) => (
          <div key={f.match}>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13.5, fontWeight: 600, marginBottom: 5 }}>
              <span style={{ display: 'flex', gap: 7, alignItems: 'center' }}><Flag team={f.home} size={16} />{f.home}</span>
              <span className="num" style={{ color: 'var(--text-faint)', fontSize: 11 }}>{f.date.slice(5)}</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13.5, fontWeight: 600, marginBottom: 7 }}>
              <span style={{ display: 'flex', gap: 7, alignItems: 'center' }}><Flag team={f.away} size={16} />{f.away}</span>
              <span className="num" style={{ color: 'var(--text-dim)', fontSize: 11 }}>
                {pct(f.p_home)} · {pct(f.p_draw)} · {pct(f.p_away)}
              </span>
            </div>
            <ProbBar h={f.p_home} d={f.p_draw} a={f.p_away} height={5} />
          </div>
        ))}
      </div>
      <Link to="/matches" style={{ display: 'inline-block', marginTop: 14, fontSize: 13, color: 'var(--accent)', fontWeight: 600 }}>
        All 72 group matches →
      </Link>
    </div>
  )
}

function FollowCard({ teams }) {
  const followed = localStorage.getItem(FOLLOW_KEY)
  const t = followed && teams[followed]
  if (!t) {
    return (
      <Link to="/teams" className="card hoverable fade-in" style={{ gridColumn: 'span 4', display: 'block' }}>
        <div className="card-label">Follow your team</div>
        <p style={{ margin: 0, color: 'var(--text-dim)', fontSize: 14 }}>
          Pick a team to pin its odds, news and injury updates here.
        </p>
      </Link>
    )
  }
  return (
    <Link to={`/team/${encodeURIComponent(followed)}`} className="card hoverable fade-in" style={{ gridColumn: 'span 4', display: 'block' }}>
      <div className="card-label">Following</div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
        <Flag team={followed} size={34} />
        <div>
          <div style={{ fontWeight: 700, fontSize: 17, fontFamily: 'var(--font-display)' }}>{followed}</div>
          <div style={{ fontSize: 12.5, color: 'var(--text-dim)' }}>
            Group {t.group} · win it {pct(t.p_champion, 1)} · reach KO {pct(t.p_r32)}
          </div>
        </div>
      </div>
    </Link>
  )
}

function ModelCard({ metrics }) {
  const xg = metrics?.xg
  return (
    <Link to="/model" className="card hoverable fade-in" style={{ gridColumn: 'span 4', display: 'block' }}>
      <div className="card-label">Model integrity</div>
      <div style={{ display: 'flex', gap: 22 }}>
        <div>
          <div className="num" style={{ fontSize: 22, fontWeight: 600, color: 'var(--accent)' }}>
            {xg ? xg.ours.log_loss.toFixed(4) : '—'}
          </div>
          <div style={{ fontSize: 11.5, color: 'var(--text-faint)' }}>our xG log loss</div>
        </div>
        <div>
          <div className="num" style={{ fontSize: 22, fontWeight: 600, color: 'var(--text-dim)' }}>
            {xg ? xg.statsbomb_benchmark.log_loss.toFixed(4) : '—'}
          </div>
          <div style={{ fontSize: 11.5, color: 'var(--text-faint)' }}>StatsBomb benchmark</div>
        </div>
      </div>
      <p style={{ margin: '10px 0 0', fontSize: 12.5, color: 'var(--text-dim)' }}>
        Walk-forward backtests, calibration curves and honest caveats →
      </p>
    </Link>
  )
}

function DangerCard({ zones }) {
  return (
    <Link to="/xg" className="card hoverable fade-in" style={{ gridColumn: 'span 4', display: 'block' }}>
      <div className="card-label">Danger zones — all shots</div>
      <Pitch height={210}>
        <DangerGrid cells={zones} />
      </Pitch>
    </Link>
  )
}

export default function Dashboard() {
  const teams = useApi('/api/teams')
  const scorers = useApi('/api/top-scorers')
  const fixtures = useApi('/api/fixtures')
  const metrics = useApi('/api/model/metrics')
  const zones = useApi('/api/danger-zones')

  if (teams.error) return (<><Hero /><ErrorNote error={teams.error} /></>)

  return (
    <>
      <Hero />
      <LiveStrip />
      <div className="bento bento-12">
        {teams.data ? <ChampionCard teams={teams.data} /> : <Skeleton h={420} />}
        {scorers.data ? <ScorersCard scorers={scorers.data} /> : <Skeleton h={420} />}
        {fixtures.data ? <FixturesCard fixtures={fixtures.data} /> : <Skeleton h={420} />}
        {teams.data && <FollowCard teams={teams.data} />}
        {metrics.data && <ModelCard metrics={metrics.data} />}
        {zones.data && <DangerCard zones={zones.data} />}
      </div>
    </>
  )
}
