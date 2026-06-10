import {
  ComposedChart, Line, Scatter, XAxis, YAxis, Tooltip, ResponsiveContainer,
} from 'recharts'
import { useApi } from '../api.js'
import { Skeleton, ErrorNote } from '../components/ui.jsx'

const MODELS = [
  ['elo_baseline', 'Elo baseline'],
  ['gbm_classifier', 'Gradient boosting'],
  ['poisson_goals', 'Poisson goals'],
  ['blend', 'Blend (used live)'],
]

function FoldTable({ fold }) {
  const best = Math.min(...MODELS.map(([k]) => fold[k].log_loss))
  return (
    <div className="card fade-in">
      <div className="card-label">{fold.label} — {fold.test_n} matches</div>
      <table className="data">
        <thead>
          <tr><th>Model</th><th style={{ textAlign: 'right' }}>Log loss</th><th style={{ textAlign: 'right' }}>Brier</th><th style={{ textAlign: 'right' }}>Accuracy</th></tr>
        </thead>
        <tbody>
          {MODELS.map(([k, label]) => {
            const m = fold[k]
            const isBest = m.log_loss === best
            return (
              <tr key={k}>
                <td style={{ fontWeight: k === 'blend' ? 700 : 450 }}>{label}</td>
                <td className="num" style={{ textAlign: 'right', color: isBest ? 'var(--accent)' : 'inherit', fontWeight: isBest ? 700 : 450 }}>
                  {m.log_loss.toFixed(4)}
                </td>
                <td className="num" style={{ textAlign: 'right' }}>{m.brier.toFixed(4)}</td>
                <td className="num" style={{ textAlign: 'right' }}>{(m.accuracy * 100).toFixed(1)}%</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function Calibration({ calib, title }) {
  const data = calib.map((c) => ({ predicted: c.predicted, actual: c.actual, n: c.n }))
  return (
    <div className="card fade-in">
      <div className="card-label">{title}</div>
      <ResponsiveContainer width="100%" height={260}>
        <ComposedChart data={data} margin={{ top: 8, right: 12, bottom: 4, left: -16 }}>
          <XAxis dataKey="predicted" type="number" domain={[0, 1]} tickCount={6}
            tick={{ fill: '#5d6878', fontSize: 11 }} tickLine={false}
            axisLine={{ stroke: 'rgba(255,255,255,0.08)' }}
            label={{ value: 'predicted', position: 'insideBottom', offset: -2, fill: '#5d6878', fontSize: 11 }} />
          <YAxis type="number" domain={[0, 1]} tickCount={6}
            tick={{ fill: '#5d6878', fontSize: 11 }} tickLine={false} axisLine={false} />
          <Tooltip
            formatter={(v, k) => [typeof v === 'number' ? v.toFixed(3) : v, k]}
            contentStyle={{ background: '#0c1017', border: '1px solid rgba(255,255,255,0.12)', borderRadius: 10, fontSize: 12.5 }} />
          <Line data={[{ predicted: 0, ideal: 0 }, { predicted: 1, ideal: 1 }]} dataKey="ideal"
            stroke="rgba(255,255,255,0.22)" strokeDasharray="5 5" dot={false} isAnimationActive={false} />
          <Scatter dataKey="actual" fill="#a3e635" />
        </ComposedChart>
      </ResponsiveContainer>
      <p style={{ fontSize: 12, color: 'var(--text-faint)', margin: '4px 0 0' }}>
        Dots on the dashed line = perfectly calibrated probabilities.
      </p>
    </div>
  )
}

export default function Model() {
  const { data, error, loading } = useApi('/api/model/metrics')
  if (error) return <ErrorNote error={error} />
  if (loading) return <Skeleton h={500} />
  const { outcome_backtest: folds, xg } = data
  const lastFold = folds[folds.length - 1]

  return (
    <>
      <h1 className="page-title">Model accuracy, shown honestly</h1>
      <p className="page-sub">
        Every number below is out-of-sample: models trained strictly on data before each
        test window. No retro-fitting, no cherry-picking. The 50/50 classifier + Poisson
        blend is what powers the live predictions.
      </p>

      <div className="bento bento-3" style={{ marginBottom: 16 }}>
        {folds.map((f) => <FoldTable key={f.label} fold={f} />)}
      </div>

      <div className="bento bento-2" style={{ marginBottom: 16 }}>
        <Calibration calib={lastFold.calibration_home_win} title={`Outcome calibration — ${lastFold.label.toLowerCase()}`} />
        <Calibration calib={xg.calibration} title="xG calibration — held-out matches" />
      </div>

      <div className="bento bento-2">
        <div className="card fade-in">
          <div className="card-label">xG vs the industry benchmark</div>
          <table className="data">
            <thead><tr><th /><th style={{ textAlign: 'right' }}>Log loss</th><th style={{ textAlign: 'right' }}>AUC</th></tr></thead>
            <tbody>
              <tr>
                <td style={{ fontWeight: 700 }}>Our xG model</td>
                <td className="num" style={{ textAlign: 'right', color: 'var(--accent)' }}>{xg.ours.log_loss.toFixed(4)}</td>
                <td className="num" style={{ textAlign: 'right' }}>{xg.ours.auc.toFixed(3)}</td>
              </tr>
              <tr>
                <td>StatsBomb xG (professional)</td>
                <td className="num" style={{ textAlign: 'right' }}>{xg.statsbomb_benchmark.log_loss.toFixed(4)}</td>
                <td className="num" style={{ textAlign: 'right' }}>{xg.statsbomb_benchmark.auc.toFixed(3)}</td>
              </tr>
            </tbody>
          </table>
          <p style={{ fontSize: 13, color: 'var(--text-dim)', marginBottom: 0 }}>
            Correlation with StatsBomb xG: <span className="num" style={{ color: 'var(--cyan)' }}>{xg.correlation_with_statsbomb.toFixed(2)}</span>.
            Same held-out matches, {xg.n_test.toLocaleString()} shots.
          </p>
        </div>

        <div className="card fade-in">
          <div className="card-label">Honest caveats</div>
          <ul style={{ margin: 0, paddingLeft: 18, color: 'var(--text-dim)', fontSize: 13.5, lineHeight: 1.7 }}>
            <li>Top-scorer odds distribute simulated team goals across the confirmed 26-man squads using 3-year national-team goal shares plus position priors — club-form weighting is not yet included.</li>
            <li>Man-of-the-match has no labeled training data anywhere — treat those picks as a goal-involvement heuristic.</li>
            <li>Best-third bracket assignment uses constraint matching, which can differ from FIFA's exact allocation table in edge cases.</li>
            <li>Team form is frozen at tournament start inside the simulator; it does not update mid-sim.</li>
          </ul>
        </div>
      </div>
    </>
  )
}
