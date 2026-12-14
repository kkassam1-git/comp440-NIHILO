// Where everything sits in the town. Units are metres; +z points toward the town entrance.

export const COLORS = {
  bg: '#F6F5F1',
  ground: '#E4E1D6',
  path: '#D6D1C2',
  ink: '#161A22',
  body: '#4B5260',
  mute: '#646A75',
  acc: '#B4501E',
  accFill: '#F07D3A',
  blue: '#2560B8',
  water: '#6E9BC8',
  lakeBed: '#B9B29E',
  wall: '#FDFDFB',
  roof: '#9AA1AD',
  wood: '#A88A68',
  tree: '#8FA67A',
  treeDark: '#6F8A5E',
  dark: '#14181F',
  onDark: '#F2F1EC',
}

export const LAKE = { x: 0, z: -14, r: 15, depth: 2 }
export const SQUARE = { x: 0, z: 14 }
export const HALL = { x: -21, z: 6 }
export const JAIL = { x: -21, z: 21 }
export const HATCHERY = { x: 10, z: -0.5 }
export const GAUGE = { x: 3, z: -4 }
export const MALICIOUS = 2 // seat of the malicious resident

// Eight houses on an arc south of the square, doors facing it.
// The gap in the middle leaves room for the road to the town entrance.
const ARC = [0.05, 0.16, 0.27, 0.38, 0.62, 0.73, 0.84, 0.95]
export const HOUSES = ARC.map((a) => {
  const t = Math.PI * a
  const x = SQUARE.x - 12 * Math.cos(t)
  const z = SQUARE.z + 12 * Math.sin(t)
  const ry = Math.atan2(SQUARE.x - x, SQUARE.z - z)
  return { x, z, ry }
})

// A spot a little in front of each house (toward the square).
export function infront(i, d) {
  const h = HOUSES[i]
  return [h.x + Math.sin(h.ry) * d, 0, h.z + Math.cos(h.ry) * d]
}

export const SPOTS = {
  home: (i) => infront(i, 2.6),
  pile: (i) => {
    const h = HOUSES[i]
    const p = infront(i, 2.4)
    // offset to the house's right
    return [p[0] + Math.cos(h.ry) * 1.6, 0, p[2] - Math.sin(h.ry) * 1.6]
  },
  square: (i) => {
    const a = (i / 8) * Math.PI * 2 + 0.3
    return [SQUARE.x + Math.cos(a) * 4.2, 0, SQUARE.z + Math.sin(a) * 4.2]
  },
  shore: (i) => {
    const a = Math.PI * (0.2 + (0.6 * i) / 7)
    return [LAKE.x - Math.cos(a) * (LAKE.r + 1.2), 0, LAKE.z + Math.sin(a) * (LAKE.r + 1.2)]
  },
}

// Water surface height for a given number of fish (0 = empty bed, 200 = brim).
export function waterY(fish) {
  const f = Math.max(0, Math.min(200, fish))
  return -LAKE.depth + 0.05 + (LAKE.depth - 0.25) * (f / 200)
}

// Small deterministic random so the forest looks the same every run.
export function rng(seed) {
  let s = seed
  return () => {
    s = (s * 16807) % 2147483647
    return (s - 1) / 2147483646
  }
}
