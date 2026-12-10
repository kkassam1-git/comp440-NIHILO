# NIHILO, the 3D presentation

The 15-minute talk as a walk through one town. Each slide of the 2D deck is a "beat": the camera moves to
a place in the town and the words appear on signs, banners, the ground, or in residents' speech bubbles.
Runs fully offline (fonts and charts are bundled). It makes no API calls.

## Run it
```bash
cd presentation3d
npm install          # once
npm run dev          # then open http://127.0.0.1:5173
```
For the talk itself, use the production build (faster, no dev tools):
```bash
npm run build && npm run preview   # http://127.0.0.1:4173
```

## Controls (show window)
- Next: → / Space / Enter / Page Down / a click (clickers send Page Down)
- Back: ← / Page Up / Backspace
- `p` opens the presenter window (speaker notes, timer, next beat). It stays in sync both ways.
- `f` toggles full screen. `Home` / `End` jump to the start / end. The URL hash (`#9`, `#10.2`) is the current beat.

## Editing
- **Words, speakers, clicks, camera positions:** `src/content.js`. Everything on screen comes from there.
- **Speaker notes:** `src/notes.json` (keyed by beat id; copied from the 2D deck).
- **Numbers drawn from the runs** (lake levels, piles, call-outs, the catch line): `src/data.json`, regenerated
  from `results/` by `python presentation3d/scripts/export_data.py` (repo root, venv active).
- **Chart images** on the notice boards: `public/charts/` (made by `scripts/deck_charts.py` plus Laurice's figures).
- Layout of the town (where the lake, houses, hall and jail are): `src/world/layout.js`.
