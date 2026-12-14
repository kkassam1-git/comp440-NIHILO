import { create } from 'zustand'

// Which beat (slide) and which click within it.
export const useDeck = create((set) => ({
  beat: 0,
  step: 0,
  set: (beat, step = 0) => set({ beat, step }),
}))

// Values animated every frame (not React state, to avoid re-rendering 60 times a second).
export const live = {
  t: 0, // seconds since the current beat/step started
  fish: 150, // fish in the lake right now (drives the water height)
  day: 1,
}
