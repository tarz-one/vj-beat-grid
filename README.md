# VJ Beat Grid

Blender add-on: BPM-synced scene setup for VJ loop assets. Enter BPM / fps /
beats — get a loop-exact frame range, DAW-named beat markers (`1.1 … 16.4`),
and one-click BPM-locked oscillators on any property.

Math per the "Framerate, BPM, and Duration for VJ assets" workflow:
`frames_per_beat = (60/BPM) × fps`; oscillator phase multiplier
`2π·(1/fps)·(bpm/60)`; loops are first-frame ≡ wrap-frame by construction.

## Install

1. `scripts/build_zip.sh` → `dist/vj_beat_grid.zip`
2. Blender ▸ Edit ▸ Preferences ▸ Add-ons ▸ Install… ▸ pick the zip ▸ enable
   **VJ Beat Grid** (category Animation). Blender 3.6+ (tested live on 5.1.1).

## Use

- Sidebar (N) ▸ **Beat Grid** tab in the 3D View or Graph Editor:
  set BPM / FPS / Beats / Beats-per-Bar → **Generate**.
- Right-click any animatable property → **Add BPM Oscillator**, or select
  F-Curves and use Graph Editor ▸ Channel ▸ Add BPM Oscillator.
- Re-running Generate after a BPM change re-syncs every oscillator in the file
  (phase stays zero on the downbeat).
- The loop-inexact warning appears when `beats × frames-per-beat` is not a
  whole number — the one case where the clip will not loop seamlessly.
- Clear removes only the markers Generate created; yours are never touched.

## Dev

- `.venv/bin/python -m pytest tests/ -q` — pure-math tests, no Blender needed.
- `scripts/mcp_verify_*.py`, `scripts/mcp_e2e.py` — paste into the Blender MCP
  (`execute_blender_code`) to verify against a live Blender.
- Blender 5.x notes baked into `operators.py`: legacy `action.fcurves` is gone
  (slotted actions — access via `strip.channelbag(slot).fcurves`), and the
  Built-in Function modifier field is `function_type` (was `function`).
