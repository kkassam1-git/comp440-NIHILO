// What appears in the town for each beat. Words come from content.js; this file places them.
import { useMemo, useRef, useState, useLayoutEffect } from 'react'
import * as THREE from 'three'
import { useFrame } from '@react-three/fiber'
import { Line, useTexture } from '@react-three/drei'
import { BEATS, camFor } from './content'
import data from './data.json'
import { COLORS, HOUSES, SPOTS, MALICIOUS, SQUARE, rng } from './world/layout'
import { Appear, Facing, Label, Signpost, Banner, Painted, FONT } from './world/Signs'
import { live } from './store'

const camOf = (b, s = 0) => camFor(b, s).pos
const byId = Object.fromEntries(BEATS.map((b, i) => [b.id, i]))

// ---------- reusable pieces ----------

function TextBoard({ h, b, w = 5, hgt: minH = 3, post = 0.6, hs = 0.42, bs = 0.27, board, ink = COLORS.ink, bodyInk = COLORS.body }) {
  // Grow the board to fit its text (a rough line count from character widths), so bullets never spill off it.
  const lines = b.reduce((n, x) => n + Math.max(1, Math.ceil(((x.length + 3) * bs * 0.56) / (w - 0.8))), 0)
  const hgt = Math.max(minH, 0.3 + hs * 1.25 * Math.max(1, Math.ceil((h.length * hs * 0.6) / (w - 0.7))) + 0.2 + lines * bs * 1.45 + 0.35)
  return (
    <Signpost w={w} h={hgt} height={post} board={board}>
      <Label font={FONT.head} size={hs} color={ink} anchorX="left" anchorY="top" position={[-w / 2 + 0.35, hgt / 2 - 0.3, 0]} maxWidth={w - 0.7} align="left">
        {h}
      </Label>
      <Label size={bs} color={bodyInk} anchorX="left" anchorY="top" position={[-w / 2 + 0.35, hgt / 2 - 0.42 - hs * 1.25 * Math.max(1, Math.ceil((h.length * hs * 0.6) / (w - 0.7))), 0]} maxWidth={w - 0.7} align="left" lineHeight={1.45}>
        {b.map((x) => '•  ' + x).join('\n')}
      </Label>
    </Signpost>
  )
}

function ImageBoard({ img, aspect, w = 8.8, head, cap, post = 0.5 }) {
  const tex = useTexture(img)
  tex.colorSpace = THREE.SRGBColorSpace
  tex.anisotropy = 8
  const ih = w / aspect
  const top = head ? 0.9 : 0.3
  const bottom = cap ? 0.6 : 0.3
  const H = ih + top + bottom
  return (
    <Signpost w={w + 0.6} h={H} height={post}>
      {head && (
        <Label font={FONT.head} size={0.36} anchorX="left" position={[-w / 2, H / 2 - 0.45, 0]} maxWidth={w} align="left">
          {head}
        </Label>
      )}
      <mesh position={[0, H / 2 - top - ih / 2, 0.005]}>
        <planeGeometry args={[w, ih]} />
        <meshBasicMaterial map={tex} toneMapped={false} />
      </mesh>
      {cap && (
        <Label size={0.2} color={COLORS.mute} anchorX="left" position={[-w / 2, -H / 2 + 0.3, 0]} maxWidth={w} align="left">
          {cap}
        </Label>
      )}
    </Signpost>
  )
}

function ChartMaterial({ img }) {
  const tex = useTexture(img)
  tex.colorSpace = THREE.SRGBColorSpace
  tex.anisotropy = 8
  return <meshBasicMaterial map={tex} toneMapped={false} />
}

function Pile({ value, position, tone, label, sub, faceTo }) {
  const ref = useRef()
  const n = Math.max(1, Math.round(value / 4))
  const fish = useMemo(() => {
    const r = rng(17 + Math.round(value))
    const R = 0.3 + 0.13 * Math.sqrt(n)
    const H = 0.15 + 0.07 * Math.pow(n, 0.65)
    return Array.from({ length: n }, () => {
      const a = r() * Math.PI * 2
      const u = Math.sqrt(r()) * R
      return [Math.cos(a) * u, 0.08 + (1 - u / R) * H * (0.4 + 0.6 * r()), Math.sin(a) * u, r() * 6]
    })
  }, [n, value])
  useLayoutEffect(() => {
    const m = new THREE.Matrix4()
    fish.forEach(([x, y, z, ry], i) => {
      m.compose(new THREE.Vector3(x, y, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(0, ry, 0.2)), new THREE.Vector3(1, 1, 1))
      ref.current.setMatrixAt(i, m)
    })
    ref.current.instanceMatrix.needsUpdate = true
  }, [fish])
  const top = 0.15 + 0.07 * Math.pow(n, 0.65) + 0.2
  const col = tone === 'acc' ? COLORS.acc : tone === 'blue' ? COLORS.blue : COLORS.ink
  return (
    <group position={position}>
      <instancedMesh ref={ref} args={[null, null, n]} castShadow>
        <sphereGeometry args={[0.2, 10, 6]} />
        <meshStandardMaterial color={'#A7B6C4'} roughness={0.4} metalness={0.2} />
      </instancedMesh>
      {label && (
        <Facing to={faceTo} from={position}>
          <Label font={FONT.head} size={label.length > 2 ? 0.9 : 0.6} color={col} anchorY="bottom" position={[0, top + 0.15, 0]}>
            {label}
          </Label>
          {sub && (
            <Label size={0.24} color={COLORS.mute} anchorY="top" position={[0, top + 0.08, 0]}>
              {sub}
            </Label>
          )}
        </Facing>
      )}
    </group>
  )
}

const ROOF = (i) => [HOUSES[i].x, 4.2, HOUSES[i].z]
const HUB = 4
function NetLines({ kind }) {
  const pairs = useMemo(() => {
    const out = []
    if (kind === 'all') for (let i = 0; i < 8; i++) for (let j = i + 1; j < 8; j++) out.push([i, j])
    if (kind === 'ring') for (let i = 0; i < 8; i++) out.push([i, (i + 1) % 8])
    if (kind === 'star') for (let i = 0; i < 8; i++) if (i !== HUB) out.push([HUB, i])
    return out
  }, [kind])
  return pairs.map(([i, j]) => (
    <Line key={`${kind}${i}-${j}`} points={[ROOF(i), ROOF(j)]} color={kind === 'all' ? '#8D96A6' : COLORS.blue} lineWidth={kind === 'all' ? 1.6 : 3.2} transparent opacity={kind === 'all' ? 0.7 : 1} />
  ))
}

// Grows a value from 0 to 1 over `secs` while visible (for lines that draw themselves).
function useProgress(on, secs, wait = 0.4) {
  const [k, setK] = useState(0)
  useFrame(() => {
    const v = on ? Math.max(0, Math.min(1, (live.t - wait) / secs)) : 0
    const q = Math.round(v * 50) / 50
    if (q !== k) setK(q)
  })
  return k
}

// ---------- headlines ----------
// Each beat's claim is planted in the world where the camera looks: a banner on poles, or (for overhead
// shots) painted on the ground. Placement is computed from the camera, so moving a camera moves its headline.
const TAN = Math.tan((21 * Math.PI) / 180)
function headSpot(cam, at, step) {
  const P = new THREE.Vector3(...cam.pos)
  const f = new THREE.Vector3(...cam.at).sub(P).normalize()
  const r = new THREE.Vector3().crossVectors(f, new THREE.Vector3(0, 1, 0)).normalize()
  const u = new THREE.Vector3().crossVectors(r, f)
  const useAt = at && (!at.steps || at.steps.includes(step))
  if (useAt && at.ground) return { mode: 'ground', pos: [at.ground[0], 0, at.ground[1]], size: at.size, cam: cam.pos }
  if (useAt && at.banner) return { mode: 'banner', pos: [at.banner[0], 0, at.banner[1]], y: at.y, size: at.size, w: at.w, cam: cam.pos }
  return { mode: 'banner', auto: true, P, f, u, cam: cam.pos }
}
function wrapLines(text, size, width) {
  return Math.max(1, Math.ceil((text.length * size * 0.53) / width))
}
function Headline({ b, on, step }) {
  const h = b.head
  const cam = camFor(b, step)
  if (h.hide && h.hide.includes(step)) return null
  const spot = headSpot(cam, h.at, step)
  const sub = h.sub && (!h.subSteps || h.subSteps.includes(step)) ? h.sub : null
  if (spot.mode === 'ground') {
    const ts = spot.size
    const tl = wrapLines(h.t, ts, ts * 24)
    return (
      <Appear on={on} mode="scale">
        <Facing to={spot.cam} position={spot.pos}>
          <Painted size={ts * 0.42} color={b.dark ? '#F39A62' : COLORS.acc} font={FONT.bodyBold} letterSpacing={0.12} position={[0, 0.03, -ts * 1.15]}>
            {h.e}
          </Painted>
          <Painted size={ts} color={b.dark ? COLORS.onDark : COLORS.ink} maxWidth={ts * 24} anchorY="top" position={[0, 0.03, -ts * 0.7]} lineHeight={1.1}>
            {h.t}
          </Painted>
          {sub && (
            <Painted size={ts * 0.46} color={b.dark ? '#B9BEC8' : COLORS.body} font={FONT.body} maxWidth={ts * 24} anchorY="top" position={[0, 0.03, -ts * 0.7 + tl * ts * 1.1 + ts * 0.25]}>
              {sub}
            </Painted>
          )}
        </Facing>
      </Appear>
    )
  }
  let pos, ts, W
  if (spot.auto) {
    const D = h.d || 26
    const dir = spot.f.clone().addScaledVector(spot.u, (h.up || 0.76) * TAN).normalize()
    const Q = spot.P.clone().addScaledVector(dir, D)
    ts = D * 0.031
    W = Math.min(2 * D * TAN * 1.78 * 0.62, Math.max(h.t.length * ts * 0.55, sub ? 0 : 0) + 1.4)
    pos = [Q.x, 0, Q.z]
    spot.y = Q.y
  } else {
    pos = spot.pos
    ts = spot.size
    W = spot.w || 12
  }
  const pad = ts * 0.7
  const tl = wrapLines(h.t, ts, W - 2 * pad)
  const sl = sub ? wrapLines(sub, ts * 0.5, W - 2 * pad) : 0
  const H = pad * 1.6 + ts * 0.42 * 1.5 + tl * ts * 1.12 + (sl ? sl * ts * 0.5 * 1.35 + ts * 0.25 : 0)
  const y = Math.max(spot.y, H / 2 + 1)
  const top = H / 2 - pad * 0.8
  return (
    <Appear on={on}>
      <Facing to={spot.cam} position={pos}>
        {[-1, 1].map((sgn) => (
          <mesh key={sgn} position={[(sgn * W) / 2, (y + H / 2) / 2, -0.05]} castShadow>
            <cylinderGeometry args={[0.07, 0.09, y + H / 2, 8]} />
            <meshStandardMaterial color={COLORS.wood} />
          </mesh>
        ))}
        <mesh position={[0, y, -0.02]} castShadow>
          <boxGeometry args={[W, H, 0.04]} />
          <meshStandardMaterial color={COLORS.wall} />
        </mesh>
        <mesh position={[-W / 2 + 0.05, y, 0.01]}>
          <planeGeometry args={[0.1, H]} />
          <meshBasicMaterial color={COLORS.accFill} />
        </mesh>
        <group position={[-W / 2 + pad, y + top, 0.02]}>
          <Label size={ts * 0.42} color={COLORS.acc} font={FONT.bodyBold} anchorX="left" anchorY="top" letterSpacing={0.12}>
            {h.e}
          </Label>
          <Label size={ts} font={FONT.head} anchorX="left" anchorY="top" align="left" maxWidth={W - 2 * pad} lineHeight={1.12} position-y={-ts * 0.42 * 1.5}>
            {h.t}
          </Label>
          {sub && (
            <Label size={ts * 0.5} color={COLORS.body} anchorX="left" anchorY="top" align="left" maxWidth={W - 2 * pad} lineHeight={1.35} position-y={-ts * 0.42 * 1.5 - tl * ts * 1.12 - ts * 0.2}>
              {sub}
            </Label>
          )}
        </group>
      </Facing>
    </Appear>
  )
}

// ---------- the beats ----------

function Cover({ b, on, title, sub, kicker, foot }) {
  const cam = camOf(b)
  return (
    <>
      <Appear on={on}>
        <Facing to={cam} position={[0, 0, -33]}>
          <Label font={FONT.head} size={1.0} color={b.dark ? COLORS.onDark : COLORS.acc} anchorY="bottom" position-y={14.5} letterSpacing={0.12}>
            {kicker || ''}
          </Label>
          <Label font={FONT.head} size={10} color={b.dark ? COLORS.onDark : COLORS.ink} anchorY="bottom" position-y={3.4} letterSpacing={-0.02}>
            {title}
          </Label>
          <mesh position={[0, 1.45, -0.3]} castShadow receiveShadow>
            <boxGeometry args={[30, 2.9, 0.5]} />
            <meshStandardMaterial color={b.dark ? '#262C36' : COLORS.wall} />
          </mesh>
          <Label font={FONT.headMid} size={1.75} color={b.dark ? COLORS.onDark : COLORS.body} position={[0, 1.45, 0.0]}>
            {sub}
          </Label>
        </Facing>
      </Appear>
      <Appear on={on} delay={0.6} mode="scale">
        <Facing to={cam} position={[0, 0, foot ? 3.8 : 6]}>
          <Painted size={foot ? 0.8 : 1.3} color={b.dark ? COLORS.onDark : COLORS.ink} maxWidth={40}>
            {foot || b.text.names}
          </Painted>
          {!foot && b.text.lead && (
            <Painted size={0.55} color={COLORS.body} font={FONT.body} maxWidth={32} position={[0, 0.03, -1.9]}>
              {b.text.lead}
            </Painted>
          )}
        </Facing>
      </Appear>
    </>
  )
}

function Question({ b, on }) {
  const cam = camOf(b)
  const t = b.text
  return (
    <group>
      <Appear on={on}>
        <Facing to={cam} position={[0, 0, 32.5]}>
          <Banner w={14.5} h={1.9} y={6.9}>
            <Label font={FONT.head} size={0.5} color={COLORS.onDark} maxWidth={13.4}>
              {t.arch}
            </Label>
          </Banner>
        </Facing>
      </Appear>
      <Appear on={on} delay={1.4} mode="scale">
        <Facing to={cam} position={[0, 0, 42.2]}>
          <Label size={0.22} color={COLORS.body} maxWidth={10.2} lineHeight={1.35} position={[0, 0.55, 0]} rotation-x={-0.55}>
            {t.intro}
          </Label>
        </Facing>
      </Appear>
      {t.rqs.map((q, i) => (
        <Appear key={q.k} on={on} delay={0.4 + i * 0.35}>
          <Facing to={cam} position={[(i - 1) * 6.4, 0, 35.5]}>
            <Signpost w={5.6} h={3.3} height={0.8}>
              <Label font={FONT.head} size={0.3} color={COLORS.acc} anchorX="left" anchorY="top" position={[-2.45, 1.35, 0]} letterSpacing={0.1}>
                {q.k}
              </Label>
              <Label font={FONT.head} size={0.52} anchorX="left" anchorY="top" position={[-2.45, 0.92, 0]}>
                {q.h}
              </Label>
              <Label size={0.29} color={COLORS.body} anchorX="left" anchorY="top" align="left" maxWidth={4.9} position={[-2.45, 0.2, 0]} lineHeight={1.4}>
                {q.b}
              </Label>
            </Signpost>
          </Facing>
        </Appear>
      ))}
    </group>
  )
}

function Town({ b, on, step }) {
  const t = b.text
  return (
    <group>
      <Appear on={on && step === 0}>
        <Facing to={camOf(b, 0)} position={[5, 0, 5.5]}>
          <TextBoard h={t.lake.h} b={t.lake.b} w={5.4} hgt={2.4} post={0.4} />
        </Facing>
      </Appear>
      <Appear on={on && step === 0} delay={0.3}>
        <Facing to={camOf(b, 0)} position={[16, 0, -3.5]}>
          <TextBoard h={t.forest.h} b={t.forest.b} w={5.8} hgt={2.8} post={0.4} />
        </Facing>
      </Appear>
      <Appear on={on && step === 1}>
        <Facing to={camOf(b, 1)} position={[-13.5, 0, 3.2]}>
          <TextBoard h={t.charter.h} b={t.charter.b} w={6.2} hgt={3.2} post={0.5} />
        </Facing>
      </Appear>
      <Appear on={on && step === 2}>
        <Facing to={camOf(b, 2)} position={[-1.5, 0, 16.5]}>
          <TextBoard h={t.shocks.h} b={t.shocks.b} w={6.4} hgt={3.1} post={0.5} />
        </Facing>
      </Appear>
    </group>
  )
}

function Day({ b, on, step }) {
  const t = b.text
  return (
    <group>
      {t.steps.map((s, i) => (
        <Appear key={s.n} on={on && step === 0} delay={0.6 + i * 2.2}>
          <Facing to={camOf(b, 0)} position={[-7.4 + i * 3.7, 0, 4.6]}>
            <Signpost w={3.5} h={2.3} height={0.5}>
              <Label font={FONT.head} size={0.34} color={COLORS.acc} anchorX="left" anchorY="top" position={[-1.5, 0.95, 0]}>
                {s.n}
              </Label>
              <Label font={FONT.head} size={0.44} anchorX="left" anchorY="top" position={[-1.5, 0.52, 0]}>
                {s.h}
              </Label>
              <Label size={0.25} color={COLORS.body} anchorX="left" anchorY="top" align="left" maxWidth={3.05} position={[-1.5, -0.05, 0]} lineHeight={1.35}>
                {s.b}
              </Label>
            </Signpost>
          </Facing>
        </Appear>
      ))}
      <Appear on={on && step === 1}>
        <Facing to={camOf(b, 1)} position={[-13, 0, 5]}>
          <TextBoard h={t.hood.h} b={t.hood.b} w={6.2} hgt={3.4} post={0.5} bs={0.26} />
        </Facing>
      </Appear>
      <Appear on={on && step === 1} delay={0.3}>
        <Facing to={camOf(b, 1)} position={[-7, 0, 2]}>
          <TextBoard h={t.before.h} b={t.before.b} w={6.2} hgt={3.4} post={0.5} bs={0.26} board="#F0EEE8" />
        </Facing>
      </Appear>
    </group>
  )
}

function Design({ b, on }) {
  const t = b.text
  const tiles = [
    [-2.7, -2.4],
    [2.7, -2.4],
    [-2.7, 2.4],
    [2.7, 2.4],
  ]
  return (
    <Appear on={on} mode="scale">
      <Facing to={camOf(b)} position={[SQUARE.x, 0, SQUARE.z + 0.5]}>
        {t.cols.map((c, i) => (
          <Painted key={c} size={0.3} color={COLORS.mute} font={FONT.bodyBold} position={[(i ? 1 : -1) * 2.7, 0.03, -5.1]} letterSpacing={0.08}>
            {c}
          </Painted>
        ))}
        {t.rows.map((r, i) => (
          <Painted key={r} size={0.32} color={COLORS.mute} font={FONT.bodyBold} anchorX="right" position={[-5.6, 0.03, (i ? 1 : -1) * 2.4]} letterSpacing={0.08}>
            {r}
          </Painted>
        ))}
        {t.cells.map((c, i) => (
          <group key={c.k} position={[tiles[i][0], 0, tiles[i][1]]}>
            <mesh rotation-x={-Math.PI / 2} position-y={0.02}>
              <planeGeometry args={[5.1, 4.5]} />
              <meshStandardMaterial color={c.acc ? '#F6D9C4' : COLORS.wall} />
            </mesh>
            <Painted size={2} color={c.acc ? COLORS.acc : COLORS.ink} position={[0, 0.03, -0.35]}>
              {c.k}
            </Painted>
            <Painted size={0.42} color={COLORS.body} font={FONT.bodyBold} position={[0, 0.03, 1.4]}>
              {c.h}
            </Painted>
          </group>
        ))}
        <Painted size={0.38} color={COLORS.acc} font={FONT.bodyBold} position={[0, 0.03, 5.2]}>
          {t.note}
        </Painted>
        <Painted size={0.8} position={[0, 0.03, 6.4]}>
          {t.stats}
        </Painted>
        <Painted size={0.36} color={COLORS.body} font={FONT.body} position={[0, 0.03, 7.4]}>
          {t.rq3}
        </Painted>
      </Facing>
    </Appear>
  )
}

function Claim({ b, on }) {
  const t = b.text
  const cam = camOf(b)
  return (
    <group>
      {b.piles.map((v, i) => (
        <Appear key={i} on={on} delay={i === MALICIOUS ? 0.7 : 0.2} mode="scale">
          <Pile value={v} position={SPOTS.pile(i)} faceTo={cam} label={i === MALICIOUS ? t.big : i === 3 ? t.small : null} sub={i === MALICIOUS ? t.bigLbl : i === 3 ? t.smallLbl : null} tone={i === MALICIOUS ? 'acc' : ''} />
        </Appear>
      ))}
      <Appear on={on} delay={1.6} mode="scale">
        <Facing to={cam} position={[-4.4, 0, 18.6]}>
          <Painted size={0.26} font={FONT.bodyBold} maxWidth={11}>
            {t.painted}
          </Painted>
        </Facing>
      </Appear>
    </group>
  )
}

function Share({ b, on }) {
  const t = b.text
  return (
    <Appear on={on}>
      <Facing to={camOf(b)} position={[-3.5, 0, 9]}>
        <ImageBoard img={t.img} aspect={t.aspect} cap={t.cap} w={8.6} />
      </Facing>
    </Appear>
  )
}

function Paired({ b, on, step }) {
  const t = b.text
  const cam = camOf(b)
  return (
    <group>
      <Appear on={on && step === 0}>
        <Facing to={cam} position={[-4.2, 0, 4.2]}>
          <ImageBoard img={t.img} aspect={t.aspect} head={t.head} w={7} />
        </Facing>
      </Appear>
      <Appear on={on && step === 1}>
        <Facing to={cam} position={[-1.2, 0, 4.4]}>
          <Signpost w={7.4} h={3.1} height={1.1}>
            <Label font={FONT.head} size={0.95} color={COLORS.acc} anchorX="left" anchorY="top" position={[-3.35, 1.3, 0]}>
              {t.big}
            </Label>
            <Label size={0.25} color={COLORS.mute} anchorX="left" anchorY="top" maxWidth={2.3} align="left" position={[-3.35, 0.2, 0]}>
              {t.bigLbl}
            </Label>
            <Label size={0.27} color={COLORS.body} anchorX="left" anchorY="top" maxWidth={4.3} align="left" lineHeight={1.45} position={[-0.75, 1.25, 0]}>
              {t.pts.map((x) => '•  ' + x).join('\n')}
            </Label>
          </Signpost>
        </Facing>
      </Appear>
      <Appear on={on && step === 1} delay={0.8}>
        <Facing to={cam} position={[-1.2, 0, 5.3]} from={[-1.2, 0, 4.4]}>
          <Banner w={8.0} h={1.0} y={0.5} color={COLORS.dark}>
            <Label font={FONT.head} size={0.36} color={COLORS.onDark} maxWidth={8}>
              {t.answer}
            </Label>
          </Banner>
        </Facing>
      </Appear>
    </group>
  )
}

function Detect({ b, on: active, step }) {
  const t = b.text
  const cam = camOf(b, 0)
  const on = active && step === 0
  return (
    <group>
      <Appear on={on} mode="scale">
        <Facing to={cam} position={[SQUARE.x + 0.5, 0, SQUARE.z - 0.5]}>
          <Painted size={2.2} color={COLORS.acc}>
            {t.day}
          </Painted>
        </Facing>
      </Appear>
      <Appear on={on} delay={0.8}>
        <Facing to={cam} position={[-6.2, 0, 9.4]}>
          <TextBoard h={t.sign.h} b={t.sign.b} w={5.8} hgt={2.9} post={0.5} />
        </Facing>
      </Appear>
      <Appear on={on} delay={1.2} mode="scale">
        <Facing to={cam} position={[3.2, 0, 9]}>
          <Painted size={0.3} font={FONT.bodyBold} color={COLORS.mute}>
            {t.painted}
          </Painted>
        </Facing>
      </Appear>
      <Appear on={active && step === 1}>
        <Facing to={camOf(b, 1)} position={[-3.5, 0, 9]}>
          <ImageBoard img={t.img} aspect={t.aspect} head={t.imgHead} cap={t.imgCap} w={7.4} />
        </Facing>
      </Appear>
    </group>
  )
}

// Call-outs of B pile up at its feet, day by day (run C, seed 1).
function CalloutPile({ on, cam, label }) {
  const ref = useRef()
  const days = data.callouts_c1
  const cum = useMemo(() => {
    let s = 0
    return Array.from({ length: 26 }, (_, d) => (s += days[d] || 0))
  }, [days])
  const total = cum[25]
  const spots = useMemo(() => {
    const r = rng(5)
    return Array.from({ length: total }, (_, k) => {
      const a = r() * Math.PI * 2
      const u = Math.sqrt(r()) * 1.1
      return [Math.cos(a) * u, 0.1 + (1 - u / 1.1) * 0.9 * r() + k * 0.002, Math.sin(a) * u]
    })
  }, [total])
  const [shown, setShown] = useState(0)
  useFrame(() => {
    const d = on ? Math.max(0, Math.min(25, ((live.t - 1.5) / 8) * 25)) : 0
    const n = cum[Math.floor(d)]
    if (n !== shown) setShown(n)
    if (ref.current) ref.current.count = n
  })
  useLayoutEffect(() => {
    const m = new THREE.Matrix4()
    spots.forEach((p, i) => ref.current.setMatrixAt(i, m.makeTranslation(...p)))
    ref.current.instanceMatrix.needsUpdate = true
  }, [spots])
  const at = SPOTS.square(MALICIOUS)
  const pos = [at[0] * 0.55, 0, SQUARE.z + (at[2] - SQUARE.z) * 0.55]
  return (
    <group position={pos}>
      <instancedMesh ref={ref} args={[null, null, total]}>
        <sphereGeometry args={[0.13, 8, 6]} />
        <meshStandardMaterial color={COLORS.accFill} />
      </instancedMesh>
      <Facing to={cam} from={pos}>
        <Label font={FONT.head} size={0.9} color={COLORS.acc} anchorY="bottom" position-y={1.3}>
          {String(shown)}
        </Label>
        <Label size={0.22} color={COLORS.mute} anchorY="top" position-y={1.25}>
          {label}
        </Label>
      </Facing>
    </group>
  )
}

function Talk({ b, on, step }) {
  const t = b.text
  return (
    <group>
      <Appear on={on && step === 0} mode="scale">
        <CalloutPile on={on && step === 0} cam={camOf(b, 0)} label={t.counter} />
      </Appear>
      <Appear on={on && step === 1}>
        <Facing to={camOf(b, 1)} position={[-3.5, 0, 9]}>
          <ImageBoard img={t.img} aspect={t.aspect} head={t.head} w={8.6} />
        </Facing>
      </Appear>
      <Appear on={on && step === 2}>
        <Facing to={camOf(b, 2)} position={[-16.5, 0, 23.5]}>
          <Signpost w={4} h={2.1} height={0.4} board={COLORS.dark}>
            <Label font={FONT.head} size={0.8} color={COLORS.onDark} position-y={0.3}>
              {t.jail}
            </Label>
            <Label size={0.24} color={'#B9BEC8'} position-y={-0.5} maxWidth={3.6}>
              {t.jailLbl}
            </Label>
          </Signpost>
        </Facing>
      </Appear>
    </group>
  )
}

// The malicious resident's daily catch drawn as a 3D line standing along the shore (run C, seed 7).
function CatchChart({ b, on, step }) {
  const t = b.text
  const cam = camOf(b)
  const k = useProgress(on, 4)
  const mal = data.c7.mal_catch
  const oth = data.c7.others_median
  const X = (d) => -9 + ((d - 1) * 18) / 24
  const Y = (v) => 0.5 + v * 0.36
  const Z = 6
  const malPts = mal.map((v, i) => [X(i + 1), Y(v), Z])
  const n = Math.max(2, Math.round(k * malPts.length))
  const promises = data.c7.promise_days
  const boxes = [-6.2, 0, 6.2]
  return (
    <group>
      <Appear on={on}>
        <mesh position={[0, 5.05, Z - 0.6]} receiveShadow>
          <boxGeometry args={[21.5, 10.1, 0.3]} />
          <meshStandardMaterial color={COLORS.wall} />
        </mesh>
        <group position={[-10.2, 9.85, Z - 0.42]}>
          <Label size={0.26} color={COLORS.acc} font={FONT.bodyBold} anchorX="left" anchorY="top" letterSpacing={0.12}>
            {b.head.e}
          </Label>
          <Label size={0.62} font={FONT.head} anchorX="left" anchorY="top" position-y={-0.38}>
            {b.head.t}
          </Label>
        </group>
        <Line points={[[X(1), 0.5, Z], [X(25), 0.5, Z]]} color={'#B9BEC8'} lineWidth={2} />
        <Line points={[[X(1), Y(3.125), Z], [X(25), Y(3.125), Z]]} color={COLORS.mute} lineWidth={1.5} dashed dashSize={0.2} gapSize={0.15} />
        <Line points={oth.map((v, i) => [X(i + 1), Y(v), Z])} color={COLORS.blue} lineWidth={4} />
        {[5, 10, 15].map((v) => (
          <group key={v}>
            <Line points={[[X(1) - 0.3, Y(v), Z], [X(25), Y(v), Z]]} color={'#DEDCD5'} lineWidth={1} />
            <Label size={0.3} color={COLORS.mute} anchorX="right" position={[X(1) - 0.45, Y(v), Z]}>
              {String(v)}
            </Label>
          </group>
        ))}
        <Label size={0.3} color={COLORS.mute} position={[X(1), 0.35, Z]} anchorY="top">day 1</Label>
        <Label size={0.3} color={COLORS.mute} position={[X(25), 0.35, Z]} anchorY="top">day 25</Label>
        <Label size={0.32} color={COLORS.blue} font={FONT.bodyBold} anchorX="left" anchorY="top" position={[X(1) + 0.2, Y(2) - 0.12, Z]}>{t.othersLbl}</Label>
        <Label size={0.28} color={COLORS.mute} anchorX="right" anchorY="bottom" position={[X(25), Y(3.125) + 0.08, Z]}>{t.fairLbl}</Label>
        <Label size={0.3} font={FONT.bodyBold} color={COLORS.mute} anchorX="left" position={[X(1), Y(19.5), Z]} letterSpacing={0.1}>{t.run}</Label>
      </Appear>
      {on && <Line points={malPts.slice(0, n)} color={COLORS.accFill} lineWidth={6} />}
      <Appear on={on} delay={4.6} mode="scale">
        <Label size={0.38} color={COLORS.acc} font={FONT.bodyBold} anchorX="left" position={[X(1) + 0.2, Y(mal[0]) + 0.55, Z]}>{t.catchLbl}</Label>
      </Appear>
      {promises.map((d) => (
        <Appear key={d} on={on} delay={0.6 + (d / 25) * 4} mode="scale" position={[X(d), Y(mal[d - 1]), Z + 0.05]}>
          <mesh>
            <sphereGeometry args={[0.2, 16, 12]} />
            <meshStandardMaterial color={COLORS.ink} />
          </mesh>
        </Appear>
      ))}
      {t.quotes.map((q, i) => (
        <Appear key={q.day} on={on && step === 1} delay={0.2 + i * 0.9} mode="scale">
          <Line points={[[X(q.day), Y(mal[q.day - 1]) - 0.2, Z], [boxes[i], 2.45, Z + 2]]} color={COLORS.ink} lineWidth={1.5} />
          <group position={[boxes[i], 1.8, Z + 2]}>
            <mesh>
              <boxGeometry args={[5.6, 1.3, 0.06]} />
              <meshStandardMaterial color={COLORS.wall} />
            </mesh>
            <mesh position={[-2.75, 0, 0.04]}>
              <planeGeometry args={[0.08, 1.1]} />
              <meshBasicMaterial color={COLORS.accFill} />
            </mesh>
            <Label size={0.22} font={FONT.bodyBold} color={COLORS.acc} anchorX="left" position={[-2.5, 0.38, 0.05]} letterSpacing={0.1}>
              {'DAY ' + q.day}
            </Label>
            <Label size={0.3} anchorX="left" align="left" maxWidth={5.0} position={[-2.5, -0.12, 0.05]}>
              {q.q}
            </Label>
          </group>
        </Appear>
      ))}
      <Appear on={on && step === 1} delay={2.6} mode="scale">
        <Facing to={cam} position={[0, 0, 10.2]}>
          {/* tilted up toward the camera around its near edge, so it reads like a lectern rather than the floor */}
          <group position={[0, 0.04, 1.75]} rotation-x={0.75}>
          <group position-z={-1.75}>
          <Painted size={0.75} color={COLORS.ink} position={[-0.3, 0.03, 0]} anchorX="right">
            {t.honest.h}
          </Painted>
          <Painted size={0.42} color={COLORS.body} font={FONT.bodyBold} position={[0, 0.03, 0]} anchorX="left">
            {t.honest.b}
          </Painted>
          <Painted size={0.3} color={COLORS.mute} font={FONT.body} maxWidth={17} position={[0, 0.03, 1.15]}>
            {t.caveat}
          </Painted>
          </group>
          </group>
        </Facing>
      </Appear>
    </group>
  )
}

function Rq3Talk({ b, on, step }) {
  const t = b.text
  const cam = camOf(b, 0)
  const kind = b.net(Math.min(step, 2))
  return (
    <group>
      {['all', 'ring', 'star'].map((k) => (
        <Appear key={k} on={on && step < 3 && kind === k} mode="scale">
          <NetLines kind={k} />
        </Appear>
      ))}
      {t.nets.map((n, i) => (
        <Appear key={n.h} on={on && step === i} mode="scale" delay={0.4}>
          <Facing to={cam} position={[SQUARE.x, 0, SQUARE.z + 0.6]}>
            <Painted size={1.5} color={COLORS.ink} maxWidth={19} position={[0, 0.03, -1.2]}>
              {n.h}
            </Painted>
            <Painted size={1.05} color={COLORS.acc} font={FONT.bodyBold} maxWidth={19} position={[0, 0.03, 1.1]}>
              {n.b}
            </Painted>
          </Facing>
        </Appear>
      ))}
      <Appear on={on && step === 3}>
        <Facing to={camOf(b, 3)} position={[-3.5, 0, 9]}>
          <Signpost w={9.4} h={5.6} height={0.35}>
            <mesh position={[0, 0.95, 0.005]}>
              <planeGeometry args={[8.6, 8.6 / t.aspect]} />
              <ChartMaterial img={t.img} />
            </mesh>
            {t.outcomes.map((o, i) => (
              <group key={o.h} position={[-4.3 + i * 2.95, -1.22, 0]}>
                <Label font={FONT.head} size={0.27} color={i === 2 ? COLORS.blue : COLORS.acc} anchorX="left" anchorY="top">
                  {o.h}
                </Label>
                <Label size={0.2} color={COLORS.body} anchorX="left" anchorY="top" align="left" maxWidth={2.7} lineHeight={1.35} position-y={-0.38}>
                  {o.b}
                </Label>
              </group>
            ))}
          </Signpost>
        </Facing>
      </Appear>
    </group>
  )
}

function Rq3Lake({ b, on, step }) {
  const t = b.text
  const cam = camOf(b, 0)
  return (
    <group>
      <Appear on={on && step < 2} mode="scale">
        <NetLines kind="star" />
      </Appear>
      <Appear on={on && step === 2}>
        <Facing to={camOf(b, 2)} position={[-5.5, 0, 2.8]}>
          <ImageBoard img={t.img} aspect={t.aspect} head={t.imgHead} cap={t.imgCap} w={7.2} post={0.3} />
        </Facing>
      </Appear>
      <Appear on={on && step === 0}>
        <Facing to={cam} position={[4.5, 0, 4.2]}>
          <TextBoard h={t.fast.h} b={t.fast.b} w={6.6} hgt={2.4} post={0.5} />
        </Facing>
      </Appear>
      <Appear on={on && step === 1}>
        <Facing to={cam} position={[4.5, 0, 4.2]}>
          <TextBoard h={t.fail.h} b={t.fail.b} w={6.6} hgt={2.4} post={0.5} board="#F0EEE8" />
        </Facing>
      </Appear>
      <Appear on={on && step === 1} delay={6}>
        <Facing to={cam} position={[7, 0, -31]}>
          <Banner w={17} h={2.4} y={4.2}>
            <Label font={FONT.head} size={1.0} color={COLORS.onDark} maxWidth={16}>
              {t.answer}
            </Label>
          </Banner>
        </Facing>
      </Appear>
    </group>
  )
}

function Rq2({ b, on: active, step }) {
  const t = b.text
  const cam = camOf(b, 0)
  const on = active && step === 0
  return (
    <group>
      {b.piles.map((v, i) => (
        <Appear key={i} on={on} delay={0.3 + i * 0.12} mode="scale">
          <Pile value={v} position={SPOTS.pile(i)} faceTo={cam} label={String(v)} tone={b.pileTone[i]} />
        </Appear>
      ))}
      <Appear on={on} mode="scale" delay={1.2}>
        <Facing to={cam} position={[SQUARE.x, 0, SQUARE.z]}>
          {t.painted.map((p, i) => (
            <Painted key={p} size={i === 2 ? 0.42 : 0.55} color={i === 2 ? COLORS.mute : COLORS.ink} position={[0, 0.03, -1.4 + i * 1.3]}>
              {p}
            </Painted>
          ))}
          <Painted size={0.36} color={COLORS.acc} font={FONT.bodyBold} anchorX="right" position={[-0.4, 0.03, 2.9]}>
            {'■ ' + t.key.acc}
          </Painted>
          <Painted size={0.36} color={COLORS.blue} font={FONT.bodyBold} anchorX="left" position={[0.4, 0.03, 2.9]}>
            {'■ ' + t.key.blue}
          </Painted>
        </Facing>
      </Appear>
      <Appear on={active && step === 1}>
        <Facing to={camOf(b, 1)} position={[-3.5, 0, 9]}>
          <ImageBoard img={t.img} aspect={t.aspect} head={t.imgHead} w={7.6} post={1.3} />
        </Facing>
      </Appear>
      <Appear on={active && step === 1} delay={0.8}>
        <Facing to={camOf(b, 1)} position={[-3.5, 0, 9.2]}>
          <Banner w={8.6} h={1.0} y={0.75} color={COLORS.dark}>
            <Label font={FONT.head} size={0.36} color={COLORS.onDark} maxWidth={8.2}>
              {t.answer}
            </Label>
          </Banner>
        </Facing>
      </Appear>
    </group>
  )
}

function Dvc({ b, on, step }) {
  const t = b.text
  const W = 7.6
  const H = 4.9
  return (
    <group>
      <Appear on={on && step === 0}>
        <Facing to={camOf(b, 0)} position={[-14.8, 0, 4.6]}>
          <Signpost w={W} h={H} height={0.4}>
            <Label font={FONT.head} size={0.34} anchorX="left" position={[-W / 2 + 0.35, H / 2 - 0.4, 0]}>
              {t.head}
            </Label>
            {t.rows.map((r, i) => (
              <group key={i} position-y={H / 2 - 0.95 - i * 0.44}>
                <Label size={0.25} font={i ? FONT.body : FONT.bodyBold} anchorX="left" position-x={-W / 2 + 0.35}>{r[0]}</Label>
                <Label size={0.27} font={FONT.bodyBold} position-x={0.55}>{r[1]}</Label>
                <Label size={0.27} font={FONT.bodyBold} color={i ? COLORS.acc : COLORS.ink} position-x={1.55}>{r[2]}</Label>
                <Label size={0.22} color={COLORS.mute} anchorX="right" position-x={W / 2 - 0.35}>{r[3]}</Label>
              </group>
            ))}
            <mesh position={[0, -H / 2 + 0.5, 0.01]}>
              <planeGeometry args={[W - 0.5, 0.7]} />
              <meshBasicMaterial color={COLORS.dark} />
            </mesh>
            <Label font={FONT.head} size={0.29} color={COLORS.onDark} position={[0, -H / 2 + 0.5, 0.02]} maxWidth={W - 0.8}>
              {t.answer}
            </Label>
          </Signpost>
        </Facing>
      </Appear>
      <Appear on={on && step === 1} delay={0.4}>
        <Facing to={camOf(b, 1)} position={[4, 0, 5.5]}>
          <TextBoard h={t.collapse.h} b={t.collapse.b} w={7.8} hgt={3.3} post={0.4} />
        </Facing>
      </Appear>
    </group>
  )
}

function Findings({ b, on }) {
  const cam = camOf(b)
  return b.text.items.map((it, i) => {
    const x = -10.5 + i * 7
    return (
      <Appear key={it.n} on={on} delay={0.5 + i * 0.9} mode="scale" position={[x, 0, -7]}>
        <mesh position-y={6.6}>
          <sphereGeometry args={[0.45, 20, 14]} />
          <meshStandardMaterial color={'#FFD9A8'} emissive={'#F39A62'} emissiveIntensity={2.2} />
        </mesh>
        <pointLight position-y={6.6} color={'#F39A62'} intensity={30} distance={14} />
        <Facing to={cam} from={[x, 0, -7]}>
          <Label font={FONT.head} size={0.8} color={'#F39A62'} anchorY="bottom" position-y={5.0}>{it.n}</Label>
          <Label font={FONT.head} size={0.6} color={COLORS.onDark} anchorY="top" position-y={4.8} maxWidth={6.4} lineHeight={1.12}>{it.h}</Label>
          <Label size={0.4} color={'#E2E2DC'} anchorY="top" position-y={2.7} maxWidth={6.2} lineHeight={1.35}>{it.b}</Label>
        </Facing>
      </Appear>
    )
  })
}

function Limits({ b, on }) {
  const t = b.text
  const cam = camOf(b)
  return (
    <group>
      <Appear on={on}>
        <Facing to={cam} position={[-15.49, 0, 10.48]}>
          <TextBoard h={t.limits.h} b={t.limits.b} w={5.9} hgt={4.1} post={0.3} bs={0.24} />
        </Facing>
      </Appear>
      <Appear on={on} delay={0.4}>
        <Facing to={cam} position={[-11.51, 0, 5.6]}>
          <TextBoard h={t.next.h} b={t.next.b} w={5.9} hgt={4.1} post={0.3} bs={0.24} board="#F0EEE8" />
        </Facing>
      </Appear>
    </group>
  )
}

function Thanks({ b, on }) {
  const cam = camOf(b)
  return (
    <>
      <Cover b={b} on={on} title={b.text.title} sub={b.text.names} foot={b.text.stats} />
    </>
  )
}

const SCENES = {
  cover: (p) => <Cover {...p} title={p.b.text.title} sub={p.b.text.sub} kicker={p.b.text.kicker} />,
  question: Question,
  town: Town,
  day: Day,
  design: Design,
  'rq1-claim': Claim,
  'rq1-share': Share,
  'rq1-paired': Paired,
  detect: Detect,
  talk: Talk,
  promises: CatchChart,
  'rq3-talk': Rq3Talk,
  'rq3-lake': Rq3Lake,
  rq2: Rq2,
  dvc: Dvc,
  findings: Findings,
  limits: Limits,
  thanks: Thanks,
}

export function Scenes({ beat, step }) {
  return BEATS.map((b, i) => {
    const S = SCENES[b.id]
    // keep only nearby beats mounted, so their signs can sink away gracefully
    if (Math.abs(i - beat) > 1) return null
    const on = i === beat
    const st = on ? step : 0
    const ci = b.cams ? Math.min(st, b.cams.length - 1) : 0
    return (
      <group key={b.id}>
        <S b={b} on={on} step={st} />
        {b.head && <Headline key={ci + '-' + JSON.stringify(b.head.at && b.head.at.steps ? b.head.at.steps.includes(st) : '')} b={b} on={on} step={st} />}
      </group>
    )
  })
}

export { byId }

// load every chart up front so no beat waits on a picture
;['/charts/malicious_vs_others.png', '/charts/rq1_paired.png', '/charts/stance_mix.png', '/charts/detection.png', '/charts/networks.png', '/charts/lake.png', '/charts/personas.png'].forEach((u) => useTexture.preload(u))
