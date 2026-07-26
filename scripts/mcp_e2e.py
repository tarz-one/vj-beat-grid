"""Paste into mcp__Blender__execute_blender_code — full user-story check."""
import bpy
s = bpy.context.scene
g = s.bpm_grid
# The exact workflow from the ground-truth video: 100 BPM visual standard,
# 30 fps, 64 beats, then a live tempo change to 128.
g.bpm, g.fps, g.beats, g.beats_per_bar = 100.0, 30, 64, 4
g.marker_density = "EVERY_BEAT"
bpy.ops.bpm_grid.generate()
r1 = (s.render.fps, s.frame_start, s.frame_end, len(s.timeline_markers))
g.bpm = 128.0
bpy.ops.bpm_grid.generate()
r2 = (s.render.fps, s.frame_start, s.frame_end, len(s.timeline_markers))
print("PASS: e2e" if (r1 == (30, 1, 1152, 64) and r2 == (30, 1, 900, 64))
      else f"FAIL: e2e {r1} {r2}")
