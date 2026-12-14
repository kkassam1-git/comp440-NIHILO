// In-world text: things painted, carved or hung in the town. Nothing here floats on a card.
import { useRef, useLayoutEffect } from 'react'
import { useFrame } from '@react-three/fiber'
import { Text, Billboard, RoundedBox } from '@react-three/drei'
import { easing } from 'maath'
import { COLORS } from './layout'

export const FONT = {
  head: '/fonts/space-grotesk-latin-700-normal.woff',
  headMid: '/fonts/space-grotesk-latin-500-normal.woff',
  body: '/fonts/inter-latin-400-normal.woff',
  bodyBold: '/fonts/inter-latin-600-normal.woff',
}

// Rises out of the ground (or unfolds) when `on`, sinks away when off.
export function Appear({ on, delay = 0, children, mode = 'rise', ...props }) {
  const g = useRef()
  const since = useRef(0)
  useFrame((state, dt) => {
    if (!g.current) return
    since.current = on ? since.current + dt : 0
    const target = on && since.current > delay ? 1 : 0
    easing.damp(g.current.userData, 'k', target, target ? 0.35 : 0.18, dt)
    const k = g.current.userData.k ?? 0
    g.current.visible = k > 0.005
    if (mode === 'rise') g.current.scale.set(1, Math.max(k, 0.0001), 1)
    else g.current.scale.setScalar(Math.max(k, 0.0001))
  })
  useLayoutEffect(() => {
    g.current.userData.k = 0
    g.current.visible = false
  }, [])
  return (
    <group ref={g} {...props}>
      {children}
    </group>
  )
}

// Turns a group (yaw only) to face a point, so a sign is planted facing where the camera will be.
// `position` is in world coordinates (use it only at the top level of a scene).
// `from` overrides the point used for the angle (pass the parent's world position when nested).
export function Facing({ to, position = [0, 0, 0], from, children, ...props }) {
  const o = from || position
  const ry = to ? Math.atan2(to[0] - o[0], to[2] - o[2]) : 0
  return (
    <group position={position} rotation-y={ry} {...props}>
      {children}
    </group>
  )
}

export function Label({ children, size = 0.5, color = COLORS.ink, font = FONT.body, maxWidth, align = 'center', anchorX = 'center', anchorY = 'middle', lineHeight = 1.25, outline, ...props }) {
  return (
    <Text
      font={font}
      fontSize={size}
      color={color}
      maxWidth={maxWidth}
      textAlign={align}
      anchorX={anchorX}
      anchorY={anchorY}
      lineHeight={lineHeight}
      outlineWidth={outline ? size * 0.06 : 0}
      outlineColor={outline || '#000'}
      {...props}
    >
      {children}
    </Text>
  )
}

// A wooden signpost with a painted board. `lines` = [{t, size, color, font}]
export function Signpost({ w = 4, h = 2.4, height = 2.2, children, board = COLORS.wall, posts = true }) {
  return (
    <group>
      {posts && (
        <>
          <mesh position={[-w / 2 + 0.25, (height + h) / 2, -0.06]} castShadow>
            <boxGeometry args={[0.16, height + h, 0.16]} />
            <meshStandardMaterial color={COLORS.wood} />
          </mesh>
          <mesh position={[w / 2 - 0.25, (height + h) / 2, -0.06]} castShadow>
            <boxGeometry args={[0.16, height + h, 0.16]} />
            <meshStandardMaterial color={COLORS.wood} />
          </mesh>
        </>
      )}
      <mesh position={[0, height + h / 2, 0]} castShadow receiveShadow>
        <boxGeometry args={[w, h, 0.1]} />
        <meshStandardMaterial color={board} />
      </mesh>
      <group position={[0, height + h / 2, 0.06]}>{children}</group>
    </group>
  )
}

// Cloth banner hung between two tall poles.
export function Banner({ w = 10, h = 1.6, y = 5, color = COLORS.dark, children }) {
  return (
    <group>
      {[-1, 1].map((s) => (
        <mesh key={s} position={[(s * w) / 2, y / 2 + h / 2, 0]} castShadow>
          <cylinderGeometry args={[0.08, 0.1, y + h, 8]} />
          <meshStandardMaterial color={COLORS.wood} />
        </mesh>
      ))}
      <mesh position={[0, y, 0]} castShadow>
        <planeGeometry args={[w - 0.2, h]} />
        <meshStandardMaterial color={color} side={2} />
      </mesh>
      <group position={[0, y, 0.02]}>{children}</group>
    </group>
  )
}

// Text painted flat on the ground.
export function Painted({ children, size = 1, color = COLORS.ink, font = FONT.head, rotation = 0, ...props }) {
  return (
    <Label size={size} color={color} font={font} rotation={[-Math.PI / 2, 0, rotation]} position-y={0.03} {...props}>
      {children}
    </Label>
  )
}

// Speech bubble above a resident: faces the camera (it's speech, not a sign).
export function Bubble({ text, w = 3.2, size = 0.26, color = COLORS.wall, ink = COLORS.ink, accent }) {
  const lines = Math.ceil((text.length * size * 0.5) / (w - 0.4)) || 1
  const h = lines * size * 1.3 + 0.45
  return (
    <Billboard>
      <group position={[0, h / 2, 0]}>
        <RoundedBox args={[w, h, 0.06]} radius={0.14} smoothness={3}>
          <meshStandardMaterial color={color} />
        </RoundedBox>
        {accent && (
          <mesh position={[-w / 2 + 0.06, 0, 0.04]}>
            <planeGeometry args={[0.08, h - 0.24]} />
            <meshBasicMaterial color={accent} />
          </mesh>
        )}
        <mesh position={[0, -h / 2 - 0.12, 0]} rotation={[0, 0, Math.PI / 4]}>
          <boxGeometry args={[0.28, 0.28, 0.05]} />
          <meshStandardMaterial color={color} />
        </mesh>
        <Label size={size} color={ink} maxWidth={w - 0.4} position={[0, 0, 0.05]} lineHeight={1.3}>
          {text}
        </Label>
      </group>
    </Billboard>
  )
}
