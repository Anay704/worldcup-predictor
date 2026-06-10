import { usePoll, pct } from '../api.js'
import { Flag, ProbBar, Skeleton, ErrorNote } from '../components/ui.jsx'

const NUMERIC_STATS = ['Possession', 'Total Shots', 'Shots on Target',
  'Shots on Goal', 'Corner Kicks', 'Fouls', 'Saves']

function StatusChip({ m }) {
  if (m.state === 'in') {
    return (
      <span className="chip accent" style={{ gap: 7 }}>
        <span style={{
          width: 7, height: 7, borderRadius: '50%', background: 'currentColor',
          animation: 'pulse 1.2s ease-in-out infinite',
        }} />
        LIVE {m.display_clock}
      </span>
    )
  }
  if (m.state === 'post') return <span className="chip">FULL TIME</span>
  const kickoff = new Date(m.date)
  return (
    <span className="chip cyan">
      {kickoff.toLocaleString('en-US', { weekday: 'short', hour: 'numeric', minute: '2-digit' })}
    </span>
  )
}

function OddsDelta({ pre, live, side, team }) {
  const a = pre[side]
  const b = live[side]
  const up = b > a + 0.001
  const down = b < a - 0.001
  return (
    <div style={{ textAlign: 'center' }}>
      <div style={{ fontSize: 11.5, color: 'var(--text-faint)', marginBottom: 2 }}>{team}</div>
      <div className="num" style={{ fontSize: 19, fontWeight: 700, color: up ? 'var(--accent)' : down ? 'var(--rose)' : 'var(--text)' }}>
        {pct(b, 1)}
        {(up || down) && (
          <span style={{ fontSize: 12, marginLeft: 3 }}>{up ? '▲' : '▼'}</span>
        )}
      </div>
      <div className="num" style={{ fontSize: 11, color: 'var(--text-faint)' }}>pre {pct(a)}</div>
    </div>
  )
}

function StatRow({ s }) {
  const h = parseFloat(s.home)
  const a = parseFloat(s.away)
  const numeric = !Number.isNaN(h) && !Number.isNaN(a) && h + a > 0
  return (
    <div style={{ display: 'grid', gridTemplateColumns: '60px 1fr 60px', gap: 10, alignItems: 'center', fontSize: 13 }}>
      <span className="num" style={{ textAlign: 'right', fontWeight: 600 }}>{s.home ?? '–'}</span>
      <div>
        <div style={{ textAlign: 'center', fontSize: 11, color: 'var(--text-faint)', marginBottom: 3 }}>{s.label}</div>
        {numeric && (
          <div style={{ display: 'flex', height: 4, borderRadius: 99, overflow: 'hidden', background: 'var(--panel-strong)' }}>
            <div style={{ width: `${(h / (h + a)) * 100}%`, background: 'var(--accent)' }} />
            <div style={{ width: `${(a / (h + a)) * 100}%`, background: 'var(--cyan)' }} />
          </div>
        )}
      </div>
      <span className="num" style={{ fontWeight: 600 }}>{s.away ?? '–'}</span>
    </div>
  )
}

function LiveCard({ m }) {
  const probs = m.state === 'in' && m.live ? m.live : m.pre
  const ordered = m.stats?.length
    ? [...m.stats].sort((x, y) => {
        const xi = NUMERIC_STATS.indexOf(x.label); const yi = NUMERIC_STATS.indexOf(y.label)
        return (xi === -1 ? 99 : xi) - (yi === -1 ? 99 : yi)
      }).slice(0, 8)
    : []
  return (
    <div className="card fade-in" style={{ padding: '22px 26px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <span style={{ fontSize: 11.5, letterSpacing: '0.1em', textTransform: 'uppercase', color: 'var(--text-faint)', fontWeight: 600 }}>
          {m.group ? `Group ${m.group}` : 'Knockout'} · Match {m.match}
        </span>
        <StatusChip m={m} />
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr auto 1fr', gap: 16, alignItems: 'center', marginBottom: 18 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, justifyContent: 'flex-end' }}>
          <span style={{ fontWeight: 700, fontSize: 19, fontFamily: 'var(--font-display)', textAlign: 'right' }}>{m.home}</span>
          <Flag team={m.home} size={34} />
        </div>
        <div className="num" style={{ fontSize: 38, fontWeight: 700, letterSpacing: '0.05em', minWidth: 110, textAlign: 'center' }}>
          {m.state === 'pre' ? 'v' : `${m.score_home} – ${m.score_away}`}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <Flag team={m.away} size={34} />
          <span style={{ fontWeight: 700, fontSize: 19, fontFamily: 'var(--font-display)' }}>{m.away}</span>
        </div>
      </div>

      {probs && (
        <>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', maxWidth: 420, margin: '0 auto 10px' }}>
            {m.state === 'in' && m.live ? (
              <>
                <OddsDelta pre={m.pre} live={m.live} side="p_home" team={m.home} />
                <OddsDelta pre={m.pre} live={m.live} side="p_draw" team="Draw" />
                <OddsDelta pre={m.pre} live={m.live} side="p_away" team={m.away} />
              </>
            ) : (
              [['p_home', m.home], ['p_draw', 'Draw'], ['p_away', m.away]].map(([k, label]) => (
                <div key={k} style={{ textAlign: 'center' }}>
                  <div style={{ fontSize: 11.5, color: 'var(--text-faint)', marginBottom: 2 }}>{label}</div>
                  <div className="num" style={{ fontSize: 19, fontWeight: 700 }}>{pct(m.pre[k], 1)}</div>
                </div>
              ))
            )}
          </div>
          <div style={{ maxWidth: 420, margin: '0 auto 18px' }}>
            <ProbBar h={probs.p_home} d={probs.p_draw} a={probs.p_away} />
          </div>
        </>
      )}

      {ordered.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10, maxWidth: 520, margin: '0 auto' }}>
          {ordered.map((s) => <StatRow key={s.label} s={s} />)}
        </div>
      )}

      {m.state === 'pre' && m.motm && (
        <div style={{ textAlign: 'center', marginTop: 6 }}>
          <span className="chip" title="goal-involvement heuristic">MOTM pick · {m.motm.player}</span>
        </div>
      )}
    </div>
  )
}

export default function Live() {
  const { data, error, loading } = usePoll('/api/live', 45000)
  if (error) return <ErrorNote error={error} />

  const meta = data?.sim_meta
  return (
    <>
      <h1 className="page-title">Matchday live</h1>
      <p className="page-sub">
        Scores and win probabilities update as matches happen — in-play odds condition the
        pre-match model on the current scoreline and clock. When a match goes final, the
        entire tournament simulation re-runs automatically.
      </p>
      <div style={{ display: 'flex', gap: 8, marginBottom: 24, flexWrap: 'wrap' }}>
        {meta && (
          <span className="chip">
            {meta.conditioned_matches} result{meta.conditioned_matches === 1 ? '' : 's'} baked into the model
          </span>
        )}
        {meta && <span className="chip">sim updated {new Date(meta.generated).toLocaleString()}</span>}
        {data?.resim_running && <span className="chip accent">re-simulating now…</span>}
      </div>

      {loading && <Skeleton h={300} />}
      {data?.matches.length === 0 && (
        <div className="card"><p style={{ margin: 0, color: 'var(--text-dim)' }}>
          No matches in today's window. Check the Matches page for the full schedule.
        </p></div>
      )}
      <div style={{ display: 'grid', gap: 16 }}>
        {data?.matches.map((m) => <LiveCard key={m.id} m={m} />)}
      </div>
    </>
  )
}
