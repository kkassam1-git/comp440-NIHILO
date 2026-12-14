// Speaker view: open with "p" from the show window. Stays in sync both ways.
import { useEffect, useState } from 'react'
import { BEATS } from './content'
import { useDeck } from './store'
import { step, useDeckSync } from './App'
import notes from './notes.json'

function fmt(s) {
  const m = Math.floor(s / 60)
  return `${m}:${String(Math.floor(s % 60)).padStart(2, '0')}`
}

export default function Presenter() {
  useDeckSync()
  const { beat, step: st } = useDeck()
  const [start, setStart] = useState(() => Date.now())
  const [now, setNow] = useState(Date.now())
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 500)
    new BroadcastChannel('nihilo-deck').postMessage('hello')
    return () => clearInterval(id)
  }, [])
  const b = BEATS[beat]
  const next = BEATS[beat + 1]
  const n = b.steps || 1
  return (
    <div className="presenter">
      <div className="pv-top">
        <div>
          <div className="pv-who">{b.speaker}</div>
          <div className="pv-title">
            {beat + 1}. {b.title}
            {n > 1 && <span className="pv-step"> · click {st + 1} of {n}</span>}
          </div>
        </div>
        <div className="pv-clock">
          <div className="pv-time">{fmt((now - start) / 1000)}</div>
          <button onClick={() => setStart(Date.now())}>reset</button>
        </div>
      </div>
      <p className="pv-notes">{notes[b.id]}</p>
      {b.clicks && n > 1 && <p className="pv-clicks">Clicks: {b.clicks}</p>}
      <div className="pv-bottom">
        <button onClick={() => step(-1)}>← back</button>
        <div className="pv-next">Next: {next ? `${next.speaker} · ${next.title}` : 'end'}</div>
        <button onClick={() => step(1)}>next →</button>
      </div>
    </div>
  )
}
