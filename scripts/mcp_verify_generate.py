"""Paste into mcp__Blender__execute_blender_code — verifies Generate/Clear."""
import bpy, json
s = bpy.context.scene
g = s.bpm_grid
g.bpm, g.fps, g.beats, g.beats_per_bar = 100.0, 30, 64, 4
g.marker_density = "EVERY_BEAT"
pre_user = s.timeline_markers.new("HANDS_OFF", frame=5000)  # must survive
bpy.ops.bpm_grid.generate()
ms = {m.name: m.frame for m in s.timeline_markers}
checks = [
    ("fps", s.render.fps == 30 and abs(s.render.fps_base - 1.0) < 1e-9),
    ("range", (s.frame_start, s.frame_end) == (1, 1152)),
    ("marker 1.1", ms.get("1.1") == 1),
    ("marker 1.2", ms.get("1.2") == 19),
    ("marker 2.1", ms.get("2.1") == 73),
    ("marker 16.4", ms.get("16.4") == 1135),
    ("count 64 + user", len(s.timeline_markers) == 65),
    ("user marker intact", ms.get("HANDS_OFF") == 5000),
    ("registry", len(json.loads(g.generated_markers)) == 64),
]
# regenerate at new BPM — markers move, no duplicates, user marker still there
g.bpm = 128.0
bpy.ops.bpm_grid.generate()
ms2 = {m.name: m.frame for m in s.timeline_markers}
checks += [
    ("re-range 900", (s.frame_start, s.frame_end) == (1, 900)),
    ("re-marker 2.1", ms2.get("2.1") == 57),   # 1 + round(4*14.0625)
    ("re-marker 16.4", ms2.get("16.4") == 887),
    ("re-count", len(s.timeline_markers) == 65),
    ("user survives regen", ms2.get("HANDS_OFF") == 5000),
]
bpy.ops.bpm_grid.clear_markers()
checks += [
    ("clear leaves user marker", [m.name for m in s.timeline_markers] == ["HANDS_OFF"]),
]
s.timeline_markers.remove(pre_user)
print("\n".join(f"{'PASS' if v else 'FAIL'}: {k}" for k, v in checks))
