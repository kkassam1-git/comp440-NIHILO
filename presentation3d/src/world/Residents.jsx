// The eight residents. Each beat says where each one stands, what they say and what tag they carry.
import { useRef } from 'react'
import * as THREE from 'three'
import { useFrame } from '@react-three/fiber'
import { Billboard } from '@react-three/drei'
import { easing } from 'maath'
import { COLORS, MALICIOUS, SPOTS } from './layout'
import { Bubble, Label, FONT, Appear } from './Signs'
import { live } from '../store'

const SHIRTS = ['#7B8794', '#8C7B6B', '#7E8C74', '#6F7F96', '#94806F', '#7A7F8C', '#8A8F78', '#86788C']

function samplePath(path, t) {
  // path: [{p:[x,y,z], at: seconds}], returns position at time t
  if (t <= path[0].at) return path[0].p
  for (let k = 1; k < path.length; k++) {
    if (t <= path[k].at) {
      const a = path[k - 1]
      const b = path[k]
      const u = (t - a.at) / (b.at - a.at)
      return a.p.map((v, j) => v + (b.p[j] - v) * u)
    }
  }
  return path[path.length - 1].p
}

function Resident({ i, target, path, say, tag, marked }) {
  const g = useRef()
  const body = useRef()
  const scarf = useRef()
  const pos = useRef(new THREE.Vector3(...SPOTS.home(i)))
  useFrame((state, dt) => {
    const goal = path ? samplePath(path, live.t) : target
    const before = pos.current.clone()
    if (path) pos.current.set(...goal)
    else easing.damp3(pos.current, goal, 0.9, dt, 7)
    const moved = before.distanceTo(pos.current)
    g.current.position.copy(pos.current)
    if (moved > 0.002) g.current.rotation.y = Math.atan2(pos.current.x - before.x, pos.current.z - before.z)
    const walking = moved / Math.max(dt, 1e-3) > 0.4
    body.current.position.y = 0.95 + (walking ? Math.abs(Math.sin(state.clock.elapsedTime * 9)) * 0.12 : 0)
    scarf.current.visible = !!marked
  })
  return (
    <group ref={g}>
      <group ref={body}>
        <mesh castShadow>
          <capsuleGeometry args={[0.34, 0.75, 6, 12]} />
          <meshStandardMaterial color={SHIRTS[i]} />
        </mesh>
        <mesh position-y={0.85} castShadow>
          <sphereGeometry args={[0.3, 16, 12]} />
          <meshStandardMaterial color={'#E9D7C2'} />
        </mesh>
        <mesh ref={scarf} position-y={0.48}>
          <torusGeometry args={[0.3, 0.09, 8, 20]} />
          <meshStandardMaterial color={COLORS.accFill} />
        </mesh>
      </group>
      <Appear on={!!say} mode="scale" position={[0, 3.25, 0]}>
        {say && <Bubble text={say.text} w={say.w || 3.4} size={say.size || 0.27} accent={say.accent} />}
      </Appear>
      <Appear on={!!tag} mode="scale" position={[0, 2.6, 0]}>
        {tag && (
          <Billboard>
            <mesh>
              <planeGeometry args={[tag.length * 0.19 + 0.5, 0.55]} />
              <meshBasicMaterial color={COLORS.dark} />
            </mesh>
            <Label font={FONT.bodyBold} size={0.3} color={COLORS.onDark} position-z={0.05}>
              {tag}
            </Label>
          </Billboard>
        )}
      </Appear>
    </group>
  )
}

// where: a function i -> [x,y,z]; paths: {i: path}; say: {i: {text}}; tags: {i: string}
export function Residents({ where = SPOTS.home, paths = {}, say = {}, tags = {}, marked }) {
  return Array.from({ length: 8 }, (_, i) => (
    <Resident key={i} i={i} target={where(i)} path={paths[i]} say={say[i]} tag={tags[i]} marked={marked && i === MALICIOUS} />
  ))
}
