import { useMemo, useState } from 'react'
import { useApi } from '../api.js'
import { Flag, Skeleton, ErrorNote } from '../components/ui.jsx'
import { Pitch, ShotDots, DangerGrid, FullPitch, HeatZones } from '../components/Pitch.jsx'

const WC_TEAMS_HINT = 'International tournament shots (WC 18/22, Euro 20/24, Copa 24, AFCON 23)'

function StatBlock({ label, value, accent }) {
  return (
    <div>
      <div className="num" style={{ fontSize: 24, fontWeight: 600, color: accent ? 'var(--accent)' : 'var(--text)' }}>{value}</div>
      <div style={{ fontSize: 11.5, color: 'var(--text-faint)' }}>{label}</div>
    </div>
  )
}

export default function XGLab() {
  const teams = useApi('/api/teams')
  const zones = useApi('/api/danger-zones')
  const [team, setTeam] = useState('Spain')
  const [player, setPlayer] = useState('all')
  const [mode, setMode] = useState('shots')
  const shots = useApi(team ? `/api/team/${encodeURIComponent(team)}/shots` : null)
  const playerHeat = useApi(
    mode === 'heat' && player !== 'all'
      ? `/api/players/${encodeURIComponent(player)}/heatmap?team=${encodeURIComponent(team)}`
      : null,
  )

  const players = useMemo(() => {
    if (!shots.data) return []
    const c = new Map()
    shots.data.forEach((s) => c.set(s.player, (c.get(s.player) || 0) + 1))
    return [...c.entries()].sort((a, b) => b[1] - a[1]).map(([p]) => p)
  }, [shots.data])

  const visible = useMemo(() => {
    if (!shots.data) return []
    return shots.data.filter((s) => player === 'all' || s.player === player)
  }, [shots.data, player])

  const agg = useMemo(() => {
    const xg = visible.reduce((t, s) => t + s.xg, 0)
    const goals = visible.reduce((t, s) => t + s.goal, 0)
    return { n: visible.length, xg, goals, diff: goals - xg }
  }, [visible])

  if (teams.error) return <ErrorNote error={teams.error} />

  return (
    <>
      <h1 className="page-title">xG Lab</h1>
      <p className="page-sub">
        Every shot, scored by our expected-goals model (validated against StatsBomb's
        professional xG — see Model page). Dot size = chance quality; lime = goal.
        Switch to heat to see where goals actually come from.
      </p>

      <div style={{ display: 'flex', gap: 12, marginBottom: 20, flexWrap: 'wrap', alignItems: 'center' }}>
        <select className="select" value={team} aria-label="select team"
          onChange={(e) => { setTeam(e.target.value); setPlayer('all') }}>
          {teams.data && Object.keys(teams.data).sort().map((t) => <option key={t}>{t}</option>)}
        </select>
        <select className="select" value={player} aria-label="select player" onChange={(e) => setPlayer(e.target.value)}>
          <option value="all">All players</option>
          {players.map((p) => <option key={p}>{p}</option>)}
        </select>
        <div className="seg-control" role="group" aria-label="view mode">
          <button className={mode === 'shots' ? 'on' : ''} onClick={() => setMode('shots')}>Shots</button>
          <button className={mode === 'heat' ? 'on' : ''} onClick={() => setMode('heat')}>Heatmap</button>
        </div>
      </div>

      <div className="bento bento-12">
        <div className="card fade-in" style={{ gridColumn: 'span 8' }}>
          <div className="card-label" style={{ display: 'flex', justifyContent: 'space-between' }}>
            <span style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
              {mode === 'shots'
                ? <><Flag team={team} size={16} /> {team} — {player === 'all' ? 'all players' : player}</>
                : player === 'all'
                  ? 'League-wide danger zones'
                  : <><Flag team={team} size={16} /> {player} — action heatmap</>}
            </span>
            <span style={{ color: 'var(--text-faint)', textTransform: 'none', letterSpacing: 0 }}>
              {mode === 'heat' && player !== 'all' && playerHeat.data
                ? playerHeat.data.source_note
                : WC_TEAMS_HINT}
            </span>
          </div>
          {mode === 'shots'
            ? (shots.loading ? <Skeleton h={430} /> : <Pitch>{<ShotDots shots={visible} />}</Pitch>)
            : player === 'all'
              ? (zones.data ? <Pitch><DangerGrid cells={zones.data} /></Pitch> : <Skeleton h={430} />)
              : (playerHeat.data
                ? <FullPitch><HeatZones grid={playerHeat.data.grid} /></FullPitch>
                : <Skeleton h={430} />)}
        </div>

        <div style={{ gridColumn: 'span 4', display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="card fade-in">
            <div className="card-label">Selection</div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
              <StatBlock label="shots" value={agg.n} />
              <StatBlock label="goals" value={agg.goals} />
              <StatBlock label="expected goals" value={agg.xg.toFixed(1)} />
              <StatBlock label="goals − xG" accent value={`${agg.diff >= 0 ? '+' : ''}${agg.diff.toFixed(1)}`} />
            </div>
            <p style={{ fontSize: 12, color: 'var(--text-faint)', margin: '14px 0 0' }}>
              Select a player and switch to Heatmap for their full-pitch
              action map, or open their profile from the team page.
            </p>
          </div>
        </div>
      </div>
    </>
  )
}
