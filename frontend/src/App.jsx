import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom'
import Dashboard from './pages/Dashboard.jsx'
import Live from './pages/Live.jsx'
import Matches from './pages/Matches.jsx'
import Bracket from './pages/Bracket.jsx'
import XGLab from './pages/XGLab.jsx'
import Teams from './pages/Teams.jsx'
import Team from './pages/Team.jsx'
import PlayerPage from './pages/PlayerPage.jsx'
import Model from './pages/Model.jsx'

const links = [
  ['/', 'Overview'],
  ['/live', 'Live'],
  ['/matches', 'Matches'],
  ['/bracket', 'Bracket'],
  ['/xg', 'xG Lab'],
  ['/teams', 'Teams'],
  ['/model', 'Model'],
]

export default function App() {
  return (
    <BrowserRouter>
      <nav className="nav" aria-label="primary">
        <span className="brand"><span className="dot" aria-hidden="true" />WC26</span>
        {links.map(([to, label]) => (
          <NavLink key={to} to={to} end={to === '/'}
            className={({ isActive }) => `link${isActive ? ' active' : ''}`}>
            {label}
          </NavLink>
        ))}
      </nav>
      <main className="shell">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/live" element={<Live />} />
          <Route path="/matches" element={<Matches />} />
          <Route path="/bracket" element={<Bracket />} />
          <Route path="/xg" element={<XGLab />} />
          <Route path="/teams" element={<Teams />} />
          <Route path="/team/:name" element={<Team />} />
          <Route path="/player/:name" element={<PlayerPage />} />
          <Route path="/model" element={<Model />} />
        </Routes>
      </main>
    </BrowserRouter>
  )
}
