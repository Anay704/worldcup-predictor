import { useEffect, useState } from 'react'

const cache = new Map()

export function useApi(path) {
  const [data, setData] = useState(cache.get(path) ?? null)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (!path) return
    if (cache.has(path)) { setData(cache.get(path)); return }
    let alive = true
    setData(null)
    setError(null)
    fetch(path)
      .then((r) => {
        if (!r.ok) throw new Error(`${r.status} ${r.statusText}`)
        return r.json()
      })
      .then((d) => { if (alive) { cache.set(path, d); setData(d) } })
      .catch((e) => { if (alive) setError(e) })
    return () => { alive = false }
  }, [path])

  return { data, error, loading: data === null && !error }
}

export function usePoll(path, intervalMs = 45000) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    let alive = true
    const tick = () =>
      fetch(path)
        .then((r) => {
          if (!r.ok) throw new Error(`${r.status} ${r.statusText}`)
          return r.json()
        })
        .then((d) => { if (alive) { setData(d); setError(null) } })
        .catch((e) => { if (alive) setError(e) })
    tick()
    const id = setInterval(tick, intervalMs)
    return () => { alive = false; clearInterval(id) }
  }, [path, intervalMs])

  return { data, error, loading: data === null && !error }
}

export const pct = (p, digits = 0) => `${(p * 100).toFixed(digits)}%`
export const FOLLOW_KEY = 'wc26.followedTeam'
