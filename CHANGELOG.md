# Changelog

All notable changes to VJ Beat Grid. Format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versioning is
[SemVer](https://semver.org/spec/v2.0.0.html).

## [0.2.0] — 2026-07-27

Follows a four-lens review (correctness, VJ workflow, Blender conventions,
musical depth) with adversarial verification of every finding.

### Added
- **Continuous spin** (`bpm_grid.add_spin`): linear Generator modifier, one turn
  every N beats, additive so it rides over existing keyframes.
- **Stamp Keys on Beats** and **Quantize to Beat** (Stepped modifier,
  phase-aligned to the downbeat) — hard on-beat cuts and holds.
- **Cascade**: one oscillator across a selection with a per-object phase offset,
  ordered by selection, name, world X/Y or distance from the active object.
- **Half-Time / Double-Time** retiming of existing motion, preserving amplitude,
  midpoint and phase.
- **Triplet and dotted cycle lengths** (1/3, 2/3, 3/4, 3/2, …) — the phase math
  already accepted any rational; only the menu was restricted.
- **Oscillator loop guard**: warns when `beats / beats_per_cycle` is not whole,
  quantifies the seam break and suggests the nearest workable beat counts.
- **Output setup**: alpha/RGBA, frame-step guard, and a self-describing filename
  (`logo_100bpm_64beats_30fps_####`).
- Readouts for clip duration, bar count, and DJ-tempo playback percentage.
- `blender_manifest.toml` (installs as an Extension on 4.2+), GPL-3.0 `LICENSE`,
  SPDX headers.
- 34-check headless integration suite (`tests/blender/run.sh`), verified against
  Blender 3.6.0 and 5.1.1; pure-math tests grew to 90.

### Fixed
- **Drivers Editor no longer clobbers drivers.** It shares `area.type
  'GRAPH_EDITOR'` and the same Channel menu, so the add-on was attaching
  non-additive generators to driver F-Curves and silently discarding them.
- **Midpoint no longer ratchets.** The current value was sampled before removing
  the existing oscillator, capturing `midpoint + amplitude·sin(phase)` and
  drifting the channel on every re-apply.
- **Re-sync is scene-scoped and skips linked data.** It walked all of
  `bpy.data.actions`, retuning other scenes with this scene's BPM and writing to
  read-only library actions.
- **Phase survives a `frame_start` move.** The offset is stored in the modifier
  tag and recomputed, rather than reverse-engineered from radians.
- **Marker Clear is collision- and orphan-safe.** A foreign-marker snapshot
  protects hand-placed markers (even one named `1.1` at frame 1), and dragged
  generated markers are still removed.
- **Rotation amplitude is converted from degrees.** Amplitude is written in the
  channel's native units, so `1.0` on Rotation Z meant 57.3°, not 1°.
- Warns before overwriting a non-1.0 `fps_base` (29.97/23.976 setups) and when
  `frame_step != 1`; reconciles the preview range; warns on mid-bar loops.
- Driven properties are refused with an explanation instead of silently getting
  a competing keyframe.
- `poll()` on every operator, so menu entries grey out with a reason.
- Register rolls back on failure; unregister no longer deletes another add-on's
  `Scene.bpm_grid`.

### Changed
- Panels use `use_property_split`, real collapsible sub-panels, and red `alert`
  warnings.
- Modifier tags carry kind, exact ratio and phase offset
  (`BPM Osc (x1/3 @0.25)`); v0.1.0 decimal names still parse.
- `use_additive` is exposed — the oscillator can layer over existing animation
  instead of replacing it.
- Corrected the README: `function_type` is not a 5.x rename (3.6 already uses
  it), so that compat shim was dead code and is gone.

## [0.1.0] — 2026-07-26

Initial release: beat/bar markers, loop-exact frame range, scene fps, and
BPM-locked Built-in Function oscillators via property right-click and the
Graph Editor Channel menu.
