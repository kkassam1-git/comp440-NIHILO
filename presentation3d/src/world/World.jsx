// The town itself: ground, lake, forest, houses, town hall, jail, hatchery, dock and the lake gauge.
import { useMemo, useRef, useState, useLayoutEffect } from 'react'
import * as THREE from 'three'
import { useFrame, useThree } from '@react-three/fiber'
import { easing } from 'maath'
import { COLORS, LAKE, SQUARE, HALL, JAIL, HATCHERY, GAUGE, HOUSES, MALICIOUS, waterY, rng } from './layout'
import { Label, FONT } from './Signs'
import { live } from '../store'

function Ground() {
  const geo = useMemo(() => {
    const s = new THREE.Shape()
    s.moveTo(-160, -160)
    s.lineTo(160, -160)
    s.lineTo(160, 160)
    s.lineTo(-160, 160)
    s.lineTo(-160, -160)
    const hole = new THREE.Path()
    hole.absarc(LAKE.x, -LAKE.z, LAKE.r, 0, Math.PI * 2, true)
    s.holes.push(hole)
    return new THREE.ShapeGeometry(s, 64)
  }, [])
  return (
    <group>
      <mesh geometry={geo} rotation-x={-Math.PI / 2} receiveShadow>
        <meshStandardMaterial color={COLORS.ground} />
      </mesh>
      {/* the town square: a slightly darker paved circle */}
      <mesh rotation-x={-Math.PI / 2} position={[SQUARE.x, 0.01, SQUARE.z]} receiveShadow>
        <circleGeometry args={[7.2, 48]} />
        <meshStandardMaterial color={COLORS.path} />
      </mesh>
      {/* road from the square to the entrance and to the dock */}
      <mesh rotation-x={-Math.PI / 2} position={[0, 0.008, 28]} receiveShadow>
        <planeGeometry args={[3.2, 22]} />
        <meshStandardMaterial color={COLORS.path} />
      </mesh>
      <mesh rotation-x={-Math.PI / 2} position={[0, 0.008, 4]} receiveShadow>
        <planeGeometry args={[2.4, 8]} />
        <meshStandardMaterial color={COLORS.path} />
      </mesh>
      <mesh rotation-x={-Math.PI / 2} position={[-12, 0.008, 9]} receiveShadow>
        <planeGeometry args={[14, 2.4]} />
        <meshStandardMaterial color={COLORS.path} />
      </mesh>
    </group>
  )
}

function Lake() {
  const water = useRef()
  useFrame(() => {
    if (water.current) water.current.position.y = waterY(live.fish)
  })
  return (
    <group position={[LAKE.x, 0, LAKE.z]}>
      <mesh position-y={-LAKE.depth / 2}>
        <cylinderGeometry args={[LAKE.r, LAKE.r * 0.97, LAKE.depth, 64, 1, true]} />
        <meshStandardMaterial color={COLORS.lakeBed} side={THREE.BackSide} />
      </mesh>
      <mesh rotation-x={-Math.PI / 2} position-y={-LAKE.depth + 0.01} receiveShadow>
        <circleGeometry args={[LAKE.r, 64]} />
        <meshStandardMaterial color={'#A79F88'} />
      </mesh>
      <mesh ref={water} rotation-x={-Math.PI / 2} receiveShadow>
        <circleGeometry args={[LAKE.r - 0.05, 64]} />
        <meshStandardMaterial color={COLORS.water} transparent opacity={0.88} roughness={0.25} metalness={0.05} />
      </mesh>
    </group>
  )
}

function Forest() {
  const trunks = useRef()
  const crowns = useRef()
  const trees = useMemo(() => {
    const r = rng(7)
    const out = []
    const add = (x0, x1, z0, z1, n) => {
      for (let i = 0; i < n; i++) {
        const x = x0 + r() * (x1 - x0)
        const z = z0 + r() * (z1 - z0)
        const dl = Math.hypot(x - LAKE.x, z - LAKE.z)
        if (dl < LAKE.r + 3) continue
        if (Math.hypot(x - SQUARE.x, z - SQUARE.z) < 22) continue
        if (Math.abs(x) < 4 && z > 0) continue
        if (Math.abs(x) < 30 && z < -29 && z > -50) continue // meadow behind the title wall
        out.push([x, z, 0.8 + r() * 0.7, r()])
      }
    }
    add(19, 55, -42, 26, 260) // the town forest, east
    add(-60, 60, -75, -34, 220) // behind the lake
    add(-70, -30, -34, 40, 120) // west edge
    add(-60, 60, 42, 70, 90) // south edge
    return out
  }, [])
  useLayoutEffect(() => {
    const m = new THREE.Matrix4()
    const c = new THREE.Color()
    trees.forEach(([x, z, s, k], i) => {
      m.compose(new THREE.Vector3(x, 0.6 * s, z), new THREE.Quaternion(), new THREE.Vector3(s, s, s))
      trunks.current.setMatrixAt(i, m)
      m.compose(new THREE.Vector3(x, 2.4 * s, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(0, k * 6, 0)), new THREE.Vector3(s, s, s))
      crowns.current.setMatrixAt(i, m)
      crowns.current.setColorAt(i, c.set(k > 0.5 ? COLORS.tree : COLORS.treeDark))
    })
    trunks.current.instanceMatrix.needsUpdate = true
    crowns.current.instanceMatrix.needsUpdate = true
    crowns.current.instanceColor.needsUpdate = true
  }, [trees])
  return (
    <group>
      <instancedMesh ref={trunks} args={[null, null, trees.length]} castShadow>
        <cylinderGeometry args={[0.14, 0.2, 1.2, 6]} />
        <meshStandardMaterial color={COLORS.wood} />
      </instancedMesh>
      <instancedMesh ref={crowns} args={[null, null, trees.length]} castShadow>
        <coneGeometry args={[1.1, 2.8, 7]} />
        <meshStandardMaterial flatShading />
      </instancedMesh>
    </group>
  )
}

export function House({ i, highlight }) {
  const h = HOUSES[i]
  const roof = useRef()
  useFrame((_, dt) => {
    if (roof.current) easing.dampC(roof.current.color, highlight ? COLORS.accFill : COLORS.roof, 0.4, dt)
  })
  return (
    <group position={[h.x, 0, h.z]} rotation-y={h.ry}>
      <mesh position-y={1.2} castShadow receiveShadow>
        <boxGeometry args={[3.2, 2.4, 3]} />
        <meshStandardMaterial color={COLORS.wall} />
      </mesh>
      <mesh position-y={3.1} rotation-y={Math.PI / 4} castShadow>
        <coneGeometry args={[2.6, 1.6, 4]} />
        <meshStandardMaterial ref={roof} color={COLORS.roof} flatShading />
      </mesh>
      <mesh position={[0, 0.75, 1.51]}>
        <planeGeometry args={[0.8, 1.5]} />
        <meshStandardMaterial color={COLORS.wood} />
      </mesh>
      <mesh position={[0.95, 1.5, 1.51]}>
        <planeGeometry args={[0.6, 0.6]} />
        <meshStandardMaterial color={'#C9D6E3'} />
      </mesh>
    </group>
  )
}

function Hall() {
  return (
    <group position={[HALL.x, 0, HALL.z]} rotation-y={Math.PI / 2}>
      <mesh position-y={0.2} receiveShadow castShadow>
        <boxGeometry args={[9, 0.4, 7]} />
        <meshStandardMaterial color={COLORS.path} />
      </mesh>
      <mesh position={[0, 2.6, -0.6]} castShadow receiveShadow>
        <boxGeometry args={[8, 4.4, 5]} />
        <meshStandardMaterial color={COLORS.wall} />
      </mesh>
      <mesh position={[0, 5.6, -0.6]} rotation-z={0} castShadow>
        <cylinderGeometry args={[0.01, 4.6, 1.8, 4, 1]} />
        <meshStandardMaterial color={COLORS.roof} flatShading />
      </mesh>
      {[-3, -1, 1, 3].map((x) => (
        <mesh key={x} position={[x, 2.4, 2.4]} castShadow>
          <cylinderGeometry args={[0.22, 0.22, 4, 12]} />
          <meshStandardMaterial color={COLORS.wall} />
        </mesh>
      ))}
      <mesh position={[0, 4.6, 2.4]} castShadow>
        <boxGeometry args={[8.2, 0.4, 0.6]} />
        <meshStandardMaterial color={COLORS.wall} />
      </mesh>
      <Label font={FONT.head} size={0.34} color={COLORS.ink} position={[0, 4.6, 2.72]} letterSpacing={0.2}>
        TOWN HALL
      </Label>
    </group>
  )
}

function Jail() {
  return (
    <group position={[JAIL.x, 0, JAIL.z]} rotation-y={Math.PI / 2}>
      <mesh position-y={1.4} castShadow receiveShadow>
        <boxGeometry args={[4, 2.8, 3.4]} />
        <meshStandardMaterial color={'#B8B4AA'} />
      </mesh>
      <mesh position-y={2.95} castShadow>
        <boxGeometry args={[4.3, 0.3, 3.7]} />
        <meshStandardMaterial color={'#8E8A80'} />
      </mesh>
      {[-0.6, -0.3, 0, 0.3, 0.6].map((x) => (
        <mesh key={x} position={[x, 1.2, 1.72]}>
          <boxGeometry args={[0.07, 1.6, 0.07]} />
          <meshStandardMaterial color={COLORS.dark} />
        </mesh>
      ))}
      <mesh position={[0, 1.2, 1.7]}>
        <planeGeometry args={[1.5, 1.7]} />
        <meshStandardMaterial color={'#3A3E46'} />
      </mesh>
      <Label font={FONT.head} size={0.3} position={[0, 2.5, 1.72]} letterSpacing={0.2}>
        JAIL
      </Label>
    </group>
  )
}

function Hatchery() {
  return (
    <group position={[HATCHERY.x, 0, HATCHERY.z]} rotation-y={-0.5}>
      <mesh position-y={0.9} castShadow receiveShadow>
        <boxGeometry args={[2.6, 1.8, 2]} />
        <meshStandardMaterial color={COLORS.wood} />
      </mesh>
      <mesh position-y={2.05} rotation-y={Math.PI / 4} castShadow>
        <coneGeometry args={[2, 1, 4]} />
        <meshStandardMaterial color={'#7D6650'} flatShading />
      </mesh>
      <Label font={FONT.head} size={0.24} position={[0, 1.3, 1.02]} color={COLORS.onDark} letterSpacing={0.15}>
        HATCHERY
      </Label>
    </group>
  )
}

function Dock() {
  return (
    <group>
      <mesh position={[0, 0.12, -2.6]} castShadow receiveShadow>
        <boxGeometry args={[1.8, 0.14, 8]} />
        <meshStandardMaterial color={COLORS.wood} />
      </mesh>
      {[-5.8, -3.6, -1.4].map((z) =>
        [-0.8, 0.8].map((x) => (
          <mesh key={`${x}${z}`} position={[x, -0.9, z]}>
            <cylinderGeometry args={[0.1, 0.1, 2.1, 6]} />
            <meshStandardMaterial color={'#7D6650'} />
          </mesh>
        ))
      )}
    </group>
  )
}

// The tall marker in the water that shows how many fish are in the lake.
function Gauge() {
  const [n, setN] = useState(150)
  useFrame(() => {
    const v = live.fish < 10 ? Math.floor(live.fish * 10) / 10 : Math.round(live.fish)
    if (v !== n) setN(v)
  })
  const low = n < 10
  return (
    <group position={[GAUGE.x, 0, GAUGE.z]}>
      <mesh position-y={0.4}>
        <cylinderGeometry args={[0.09, 0.09, 4.8, 8]} />
        <meshStandardMaterial color={COLORS.ink} />
      </mesh>
      <group position={[0, 3.3, 0]} rotation-y={0.45}>
        <mesh>
          <boxGeometry args={[2.4, 1.3, 0.08]} />
          <meshStandardMaterial color={low ? COLORS.acc : COLORS.wall} />
        </mesh>
        <Label font={FONT.head} size={0.62} position={[0, 0.12, 0.05]} color={low ? COLORS.onDark : COLORS.ink}>
          {String(n)}
        </Label>
        <Label size={0.2} position={[0, -0.4, 0.05]} color={low ? COLORS.onDark : COLORS.mute} letterSpacing={0.12}>
          {low ? 'COLLAPSED' : 'FISH IN THE LAKE'}
        </Label>
      </group>
    </group>
  )
}

// Sky colour, light and fog follow the beat's mood: 0 = day, 1 = night; fog 0..1.
export function Atmosphere({ night = 0, fog = 0, dusk = 0 }) {
  const { scene } = useThree()
  const sun = useRef()
  const hemi = useRef()
  const cur = useRef({ night: 0, fog: 0, dusk: 0 })
  const day = useMemo(() => new THREE.Color(COLORS.bg), [])
  const nightC = useMemo(() => new THREE.Color(COLORS.dark), [])
  const duskC = useMemo(() => new THREE.Color('#EED9C4'), [])
  const fogC = useMemo(() => new THREE.Color('#C9C6BD'), [])
  useLayoutEffect(() => {
    scene.background = new THREE.Color(COLORS.bg)
    scene.fog = new THREE.Fog(COLORS.bg, 60, 220)
  }, [scene])
  useFrame((_, dt) => {
    const c = cur.current
    easing.damp(c, 'night', night, 0.8, dt)
    easing.damp(c, 'fog', fog, 0.8, dt)
    easing.damp(c, 'dusk', dusk, 0.8, dt)
    const col = day.clone().lerp(duskC, c.dusk).lerp(nightC, c.night).lerp(fogC, c.fog * 0.6)
    scene.background.copy(col)
    scene.fog.color.copy(col)
    scene.fog.near = THREE.MathUtils.lerp(60, 6, c.fog)
    scene.fog.far = THREE.MathUtils.lerp(220, 60, c.fog)
    if (sun.current) sun.current.intensity = THREE.MathUtils.lerp(2.2, 0.25, c.night)
    if (hemi.current) hemi.current.intensity = THREE.MathUtils.lerp(1.4, 0.35, c.night)
  })
  return (
    <>
      <hemisphereLight ref={hemi} args={['#FFFFFF', '#CFC8B5', 1.4]} />
      <directionalLight
        ref={sun}
        position={[30, 45, 25]}
        intensity={2.2}
        castShadow
        shadow-mapSize={[2048, 2048]}
        shadow-camera-left={-60}
        shadow-camera-right={60}
        shadow-camera-top={60}
        shadow-camera-bottom={-60}
        shadow-camera-far={150}
        shadow-bias={-0.0004}
      />
    </>
  )
}

export function World({ highlight, gauge = true }) {
  return (
    <group>
      <Ground />
      <Lake />
      <Forest />
      {HOUSES.map((_, i) => (
        <House key={i} i={i} highlight={highlight && i === MALICIOUS} />
      ))}
      <Hall />
      <Jail />
      <Hatchery />
      <Dock />
      {gauge && <Gauge />}
    </group>
  )
}
