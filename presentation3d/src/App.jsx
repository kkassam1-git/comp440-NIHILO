import { Suspense, useEffect, useRef } from 'react'
import * as THREE from 'three'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { easing } from 'maath'
import { BEATS, camFor, totalSteps } from './content'
import { useDeck, live } from './store'
import { World, Atmosphere } from './world/World'
import { Residents } from './world/Residents'
import { Scenes } from './Scenes'
import { COLORS } from './world/layout'

// --- navigation shared by the show window and the presenter window ---
const channel = typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel('nihilo-deck') : null
let fromChannel = false

export function step(dir) {
  const { beat, step, set } = useDeck.getState()
  const n = BEATS[beat].steps || 1
  if (dir > 0) {
    if (step < n - 1) set(beat, step + 1)
    else if (beat < BEATS.length - 1) set(beat + 1, 0)
  } else {
    if (step > 0) set(beat, step - 1)
    else if (beat > 0) set(beat - 1, (BEATS[beat - 1].steps || 1) - 1)
  }
}

if (typeof window !== "undefined") window.__deck = useDeck

export function useDeckSync() {
  useEffect(() => {
    const m = /#(\d+)(?:\.(\d+))?/.exec(location.hash)
    if (m) useDeck.getState().set(Math.min(+m[1] - 1, BEATS.length - 1), +(m[2] || 0))
    const unsub = useDeck.subscribe(({ beat, step }) => {
      history.replaceState(null, '', `#${beat + 1}${step ? '.' + step : ''}`)
      if (channel && !fromChannel) channel.postMessage({ beat, step })
    })
    if (channel)
      channel.onmessage = (e) => {
        if (e.data === 'hello') {
          const { beat, step } = useDeck.getState()
          return channel.postMessage({ beat, step })
        }
        fromChannel = true
        useDeck.getState().set(e.data.beat, e.data.step)
        fromChannel = false
      }
    const key = (e) => {
      if (['ArrowRight', 'PageDown', ' ', 'Enter'].includes(e.key)) step(1)
      else if (['ArrowLeft', 'PageUp', 'Backspace'].includes(e.key)) step(-1)
      else if (e.key === 'Home') useDeck.getState().set(0)
      else if (e.key === 'End') useDeck.getState().set(BEATS.length - 1)
      else if (e.key === 'p') window.open(location.pathname + '?presenter' + location.hash, 'nihilo-presenter', 'width=1100,height=760')
      else if (e.key === 'f') document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen()
      else return
      e.preventDefault()
    }
    window.addEventListener('keydown', key)
    return () => {
      unsub()
      window.removeEventListener('keydown', key)
    }
  }, [])
}

// --- the show ---
function Director() {
  const { beat, step } = useDeck()
  const { camera } = useThree()
  const look = useRef(new THREE.Vector3(0, 0, -10))
  useEffect(() => {
    live.t = 0
  }, [beat, step])
  useFrame((state, dt) => {
    live.t += dt
    const b = BEATS[beat]
    const goal = b.lake ? b.lake(live.t, step) : 150
    if (b.lakeSnap) live.fish = goal
    else live.fish += (goal - live.fish) * Math.min(1, dt * 2.5)
    const { pos, at } = camFor(b, step)
    const drift = state.clock.elapsedTime * 0.12
    const p = [pos[0] + Math.sin(drift) * 0.35, pos[1] + Math.sin(drift * 0.7) * 0.15, pos[2] + Math.cos(drift) * 0.25]
    easing.damp3(camera.position, p, b.camSmooth ?? 0.75, dt)
    easing.damp3(look.current, at, b.camSmooth ?? 0.75, dt)
    camera.lookAt(look.current)
  })
  return null
}

function Town() {
  const { beat, step } = useDeck()
  const b = BEATS[beat]
  const r = typeof b.residents === 'function' ? b.residents(step) : b.residents || {}
  const mood = typeof b.mood === 'function' ? b.mood(step) : b.mood || {}
  return (
    <>
      <Atmosphere {...mood} />
      <World highlight={b.highlight} gauge={!b.hideGauge} />
      <Residents {...r} marked={b.highlight} />
      <Scenes beat={beat} step={step} />
    </>
  )
}

function Hud() {
  const { beat, step } = useDeck()
  const b = BEATS[beat]
  const done = BEATS.slice(0, beat).reduce((s, x) => s + (x.steps || 1), 0) + step + 1
  const night = b.dark
  return (
    <div className={'hud' + (night ? ' hud-dark' : '')}>
      <span className="hud-who">{b.speaker}</span>
      <span className="hud-pg">
        {beat + 1} / {BEATS.length}
      </span>
      <div className="hud-bar" style={{ width: `${(100 * done) / totalSteps}%` }} />
    </div>
  )
}

export default function App() {
  useDeckSync()
  return (
    <>
      <Canvas shadows dpr={[1, 2]} camera={{ fov: 42, near: 0.1, far: 400, position: [0, 14, 40] }} gl={{ antialias: true }} onClick={() => step(1)}>
        <Suspense fallback={null}>
          <Director />
          <Town />
        </Suspense>
      </Canvas>
      <Hud />
    </>
  )
}

export { COLORS }
