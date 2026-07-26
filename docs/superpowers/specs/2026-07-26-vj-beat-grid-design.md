# VJ Beat Grid — Blender Add-on Design Spec

**Date:** 2026-07-26
**Status:** Approved design, pending spec review
**Author:** Bryan + Claude (brainstorming session)

## Purpose

Auto-setup for BPM-synced VJ visuals in Blender. Enter BPM / fps / length-in-beats
in a sidebar panel and the add-on configures the scene so all animation lands on the
musical grid: scene fps, loop-exact frame range, beat/bar timeline markers, and
one-click BPM-locked oscillators on arbitrary properties. Clips rendered from such a
scene play back beat-perfectly in Resolume (or similar) under BPM-sync / tempo-tap.

## Ground truth

Math is taken from Bryan's library summary
`/Users/tarz/yt-library/library/gYHcXPa8-Zs/summary.md` ("Framerate, BPM, and
Duration for VJ assets", YOVOZOL). UI shape informed by
`/Users/tarz/yt-library/library/ymfAsbPAmrY/summary.md` ("Blender Plugin BPM Marker
Tool", Abaddon) — reference only, not copied.

### Locked formulas

| Quantity | Formula | Reference case (100 BPM, 30 fps) |
|---|---|---|
| Frames per beat | `fpb = (60 / bpm) × fps` | 18.0 |
| Total loop frames | `total = round(beats × fpb)` | 64 beats → 1152 |
| Frame range | `start … start + total − 1` | 1 … 1152 |
| Beat n frame | `start + round(n × fpb)` | n=4 → 73 |
| Loop-exact test | `beats × fpb` integral (ε = 1e-6) | true |
| Oscillator phase multiplier | `m = 2π × (1/fps) × (bpm/60) ÷ beats_per_cycle` | cycle=1 → 2π/18 ≈ 0.3490659 |
| Oscillator phase offset | `2π × offset_beats ÷ beats_per_cycle − m × frame_start` | zero phase on the downbeat |

Key properties of these choices:

- **Loop convention:** the frame range holds exactly `beats × fpb` frames; the first
  frame of the next cycle is one frame past `frame_end` and is identical to
  `frame_start`. This is the correct-by-construction form of the video's
  "first frame = last frame" rule — seamless loop, no duplicated frame.
- **No cumulative rounding drift:** each beat frame rounds `n × fpb` independently;
  error is ≤ 0.5 frame per marker and never accumulates (contrast: adding a rounded
  per-beat delta repeatedly).
- **Fractional fpb is allowed** (e.g. 128 BPM @ 30 fps = 14.0625) and the loop can
  still be exact when the total is integral (64 × 14.0625 = 900). The UI warns only
  when the *total* is fractional, because that is when the loop breaks.
- **Grid-anchored oscillators:** subtracting `m × frame_start` from the phase offset
  makes every oscillator hit zero phase exactly on the first downbeat, not
  `frame_start` frames after it.
- Powers-of-2 cycle lengths combined with powers-of-2 beat counts guarantee whole
  oscillation cycles over the loop.

## Decisions made with Bryan (2026-07-26)

1. **Oscillator entry points: both** — right-click on any animatable property field
   *and* a Graph Editor menu entry for selected F-Curves.
2. **Marker naming: DAW-style `bar.beat`** (`1.1, 1.2 … 2.1`) with a density
   dropdown (Every Beat / Bars Only).
3. **Architecture: small package** with a bpy-free math core.
4. Defaults 100 BPM / 30 fps / 64 beats / 4 beats-per-bar (from the ground-truth
   video's standard). Integer fps only in v1.
5. Classic `bl_info` add-on (installable via Edit ▸ Preferences ▸ Add-ons);
   Extension manifest can be added later without restructuring.

## Package layout

```
vj_beat_grid/
  __init__.py     # bl_info, register()/unregister(), menu appends
  core.py         # pure math — NO bpy import, pytest-able standalone
  operators.py    # bpm_grid.* operators
  ui.py           # panels (3D View + Graph Editor sidebars), menu draw funcs
tests/
  test_core.py    # pytest, runs without Blender
```

The zip shipped to Blender contains only `vj_beat_grid/`.

## core.py API

```python
frames_per_beat(bpm: float, fps: int) -> float
total_frames(beats: int, fpb: float) -> int
is_loop_exact(beats: int, fpb: float, eps: float = 1e-6) -> bool
beat_frame(start: int, n: int, fpb: float) -> int
marker_label(n: int, beats_per_bar: int) -> str        # "3.2"
beat_indices(beats: int, beats_per_bar: int, bars_only: bool) -> list[int]
phase_multiplier(bpm: float, fps: int, beats_per_cycle: float) -> float
phase_offset(offset_beats: float, beats_per_cycle: float,
             multiplier: float, frame_start: int) -> float
encode_osc_name(beats_per_cycle: float) -> str          # "BPM Osc (x1)"
parse_osc_name(name: str) -> float | None               # None = not ours
```

## Scene properties (PropertyGroup on `Scene`, saved in the .blend)

| Property | Type | Default | Notes |
|---|---|---|---|
| `bpm` | Float | 100.0 | min 1; float supports e.g. 99.5 |
| `fps` | Int | 30 | min 1; written to `render.fps`, `fps_base = 1` |
| `beats` | Int | 64 | min 1 |
| `beats_per_bar` | Int | 4 | min 1 |
| `marker_density` | Enum | EVERY_BEAT | EVERY_BEAT / BARS_ONLY |
| `osc_beats_per_cycle` | Enum | 1 | ¼, ½, 1, 2, 4, 8 |
| `osc_waveform` | Enum | SIN | SIN / COS |
| `osc_amplitude` | Float | 1.0 | |
| `osc_offset_beats` | Float | 0.0 | phase offset in beats |
| `osc_use_current_midpoint` | Bool | True | capture property's current value as `value_offset` |
| `generated_markers` | String (hidden) | "" | JSON list of `[name, frame]` pairs we created |

## Operators

### `bpm_grid.generate`
1. Set `render.fps` / `fps_base`, set `frame_end = frame_start + total − 1`
   (current `frame_start` is respected, not forced to 1).
2. Remove previously generated markers (matched by `[name, frame]` pairs from
   `generated_markers` — user-placed markers are never touched), then create markers
   at `beat_frame(n)` for `n in 0 … beats−1`, filtered by density; record them.
3. **Re-sync every tagged oscillator in the file:** walk `bpy.data.actions` →
   fcurves → modifiers whose name parses via `parse_osc_name`; recompute
   `phase_multiplier` from new bpm/fps and the cycle encoded in the modifier name.
   Preserve each modifier's user phase offset via
   `user_off = phase_offset_old + m_old × frame_start`;
   `phase_offset_new = user_off − m_new × frame_start`.
   Amplitude / midpoint are per-instance user choices — untouched.
4. If not loop-exact: `report({'WARNING'}, …)` but proceed (odd counts may be
   deliberate).

### `bpm_grid.clear_markers`
Remove only tracked markers; clear the tracking list.

### `bpm_grid.add_oscillator`
Two invocation contexts, one code path:
- **Property right-click** (append to `UI_MT_button_context_menu`): resolve the
  clicked property from `context`; if it has no F-Curve, insert a baseline keyframe
  at the current value first. Non-animatable target → `report({'ERROR'})`.
- **Graph Editor menu**: apply to all `selected_editable_fcurves`; empty selection →
  `report({'INFO'})`.

For each target F-Curve: add a `FNGENERATOR` (Built-in Function) modifier, name it
via `encode_osc_name`, set function (SIN/COS), amplitude, computed
`phase_multiplier` and `phase_offset`, `value_offset` = captured current value when
`osc_use_current_midpoint` else 0. Replaces the curve's output (non-additive).

### `bpm_grid.remove_oscillator`
Same two contexts; removes modifiers whose name parses as ours. Reports count.

## UI

Panel drawn identically in **3D View sidebar ▸ "Beat Grid" tab** and **Graph Editor
sidebar** (two thin panel classes, shared draw function):

- **Grid box:** BPM · FPS · Beats · Beats/Bar · density dropdown · live readout
  line "18.00 f/beat · 1152 frames" with an error icon + "loop inexact" note when
  `beats × fpb` is fractional · row: **Generate** | **Clear**.
- **Oscillator box:** cycle · waveform · amplitude · offset (beats) · midpoint
  toggle · hint label "Right-click a property or use Graph Editor ▸ Channel".

Menu appends: `UI_MT_button_context_menu` (Add/Remove BPM Oscillator),
`GRAPH_MT_channel` (same pair).

## bl_info

`name: "VJ Beat Grid"`, `category: "Animation"`, `blender: (3, 6, 0)` minimum;
tested live against Bryan's running Blender (version confirmed via MCP at install
time).

## Testing

### pytest (`tests/test_core.py`, no Blender required)
- `frames_per_beat(100, 30) == 18.0`; `frames_per_beat(128, 30) == 14.0625`.
- Reference grid, start=1: beats 0/1/2/4/63 → frames 1/19/37/73/1135; total 1152.
- Loop exactness: (64, 14.0625) → 900, exact; (10, 14.0625) → inexact.
- Rounding non-accumulation: for fractional fpb, `|beat_frame − ideal| ≤ 0.5` for
  all n.
- `phase_multiplier(100, 30, 1) ≈ 0.34906585`, halves at cycle=2.
- Labels: 4/4 → n=0 "1.1", n=3 "1.4", n=4 "2.1"; 3/4 → n=3 "2.1".
- `beat_indices` bars_only 4/4 → 0, 4, 8, …
- `encode_osc_name` ↔ `parse_osc_name` round-trip; foreign names → None.
- Phase offset: zero phase at `frame_start` for offset_beats=0 regardless of start.

### Live verification (Blender MCP, Bryan's running instance)
1. Build zip → `bpy.ops.preferences.addon_install(filepath=…, overwrite=True)` +
   `addon_enable`.
2. Set 100 / 30 / 64, run Generate. Assert programmatically: `render.fps == 30`,
   `frame_end == 1152` (start 1), marker count matches density, marker "2.1" at
   frame 73, all marker frames equal `core.beat_frame` output.
3. Add oscillator to default cube Z location via operator; assert modifier type
   `FNGENERATOR`, phase multiplier ≈ 0.3490659, name parses.
4. Change BPM to 128, re-Generate; assert markers moved and the existing modifier's
   multiplier re-synced.
5. Screenshot timeline + Graph Editor for visual confirmation.

Iteration loop: edit source → rebuild zip → reinstall via MCP → re-run asserts.

## Error handling summary

- Property min/max prevents nonsensical inputs (bpm ≥ 1, fps ≥ 1, beats ≥ 1).
- Loop-inexact: warn, don't block (panel icon + operator report).
- Non-animatable right-click target: clean error report, no traceback.
- Empty Graph Editor selection: info report.
- Clear with nothing tracked: no-op, info report.

## Out of scope (v1) — future ideas

- Audio file import / beat detection (grid is pure math by design).
- Beat-stamp keyframing tools (insert keys on every beat/bar).
- Swing / groove offsets.
- NTSC fractional frame rates (`fps_base ≠ 1`).
- Resolume clip-naming/export helper.
