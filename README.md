# VJ Beat Grid

Blender add-on: BPM-synced scene setup for VJ loop assets. Enter BPM / fps /
beats — get a loop-exact frame range, DAW-named beat markers (`1.1 … 16.4`),
and beat-locked motion on any property.

Math per the "Framerate, BPM, and Duration for VJ assets" workflow:
`frames_per_beat = (60/BPM) × fps`; oscillator phase multiplier
`2π·(1/fps)·(bpm/60)`; loops are first-frame ≡ wrap-frame by construction.

## Install

1. `scripts/build_zip.sh` → `dist/vj_beat_grid.zip`
2. Blender ▸ Edit ▸ Preferences ▸ Add-ons ▸ Install… ▸ pick the zip ▸ enable
   **VJ Beat Grid** (category Animation).

Blender 3.6+ — the integration suite is run against 3.6.0 and 5.1.1. On 4.2+
the bundled `blender_manifest.toml` lets it install as a proper Extension.

## Use

Sidebar (N) ▸ **Beat Grid** in the 3D View or Graph Editor.

**Grid** — set BPM / FPS / Beats / Beats-per-Bar → **Generate**. Sets the scene
fps, a loop-exact frame range, and beat/bar markers. The readout shows frames,
seconds and bars, plus the playback percentage this clip needs at a given DJ
tempo (a 100 BPM clip under a 128 BPM set plays at 128%). Warnings fire when the
loop is frame-inexact, ends mid-bar, or the scene fps has drifted.

**Motion** — all of these work by right-clicking any animatable property, or on
the selected F-Curves in the Graph Editor:

| | what it does |
|---|---|
| **Add BPM Oscillator** | Built-in Function modifier, phase-locked to the grid. Cycle lengths include triplet and dotted ratios. |
| **Add BPM Spin** | Linear Generator — a continuous, never-reversing turn, one revolution every N beats, additive over existing keys. |
| **Cascade** | The oscillator applied across the selection with a phase offset per object — a wave sweeping through them. |
| **Stamp Keys on Beats** | A keyframe on every beat/bar, Constant by default: the on-beat cut. |
| **Quantize to Beat** | Stepped modifier phase-aligned to the downbeat — smooth motion snaps to the grid. |
| **Half-Time / Double-Time** | Retimes existing BPM motion in place, keeping amplitude, midpoint and phase. |

**Output** — sets alpha/RGBA, resets a frame step that would drop beats, and
names the render so the clip carries its own tempo (`logo_100bpm_64beats_30fps_####`).

### Two loop conditions, not one

A clip only loops when **both** hold, and they are independent:

1. the frame range tiles — `beats × frames_per_beat` is a whole number;
2. every motion closes a whole cycle — `beats / beats_per_cycle` is a whole number.

Condition 2 involves neither fps nor BPM, so a clip can be frame-perfect and
still jump at the seam. A quarter-cycle remainder snaps a full amplitude; a
half-cycle remainder reverses direction (with Cosine, that is a peak-to-trough
snap of twice the amplitude). Both panels flag it and suggest the nearest beat
counts that do close.

## Dev

- `.venv/bin/python -m pytest tests/ -q` — 90 pure-math tests, no Blender needed.
- `tests/blender/run.sh [/path/to/blender]` — 34 integration checks against a real
  Blender, in a throwaway add-on directory (never touches your real config).
- `scripts/mcp_*.py` — snippets for driving a running Blender over MCP.

Blender 5.x notes: the legacy `Action.fcurves` API is gone (slotted actions —
`strip.channelbag(slot).fcurves`); `operators.py` carries shims for both.
`FModifierFunctionGenerator.function_type` is *not* a 5.x rename — 3.6 already
uses that name.

## License

GPL-3.0-or-later. Blender add-ons import `bpy` and are derivative works of
Blender, so this is the compatible choice; it is also required for publication
on extensions.blender.org.
