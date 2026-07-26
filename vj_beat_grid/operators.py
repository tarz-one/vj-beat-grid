import json

import bpy

from . import core


# --- Blender-version compatibility -----------------------------------------
# Blender 5.x removed the legacy Action API (action.fcurves) in favor of
# slotted actions (layers -> strips -> channelbags). Probed live on 5.1.1;
# the hasattr branches keep 3.6-4.x working per bl_info's minimum.

def _action_fcurves(action):
    """All F-Curves of an action, across the legacy and slotted APIs."""
    if hasattr(action, "fcurves"):  # Blender <= 4.x
        return list(action.fcurves)
    out = []
    for layer in action.layers:
        for strip in layer.strips:
            if strip.type == "KEYFRAME":
                for cb in strip.channelbags:
                    out.extend(cb.fcurves)
    return out


def _datablock_fcurves(id_data):
    """F-Curves animating id_data (restricted to its assigned slot on 5.x)."""
    ad = id_data.animation_data
    if not ad or not ad.action:
        return []
    act = ad.action
    if hasattr(act, "fcurves"):  # Blender <= 4.x
        return list(act.fcurves)
    slot = ad.action_slot
    if slot is None:
        return []
    out = []
    for layer in act.layers:
        for strip in layer.strips:
            if strip.type == "KEYFRAME":
                cb = strip.channelbag(slot)
                if cb:
                    out.extend(cb.fcurves)
    return out


def _set_waveform(mod, waveform):
    # 5.x renamed FModifierFunctionGenerator.function -> function_type
    setattr(mod, "function_type" if hasattr(mod, "function_type") else "function",
            waveform)


# --- markers ----------------------------------------------------------------

def _tracked_markers(scene):
    raw = scene.bpm_grid.generated_markers
    return json.loads(raw) if raw else []


def _remove_tracked(scene):
    tracked = {(name, frame) for name, frame in _tracked_markers(scene)}
    if tracked:
        for m in list(scene.timeline_markers):
            if (m.name, m.frame) in tracked:
                scene.timeline_markers.remove(m)
    scene.bpm_grid.generated_markers = ""


def _resync_oscillators(scene):
    """Recompute phase multiplier/offset of every tagged modifier for the
    scene's current bpm/fps. Preserves each modifier's user phase offset:
    user_off = old_offset + old_mult * start; new_offset = user_off - new_mult * start.
    Amplitude and midpoint are user choices — untouched. Returns count."""
    g = scene.bpm_grid
    start = scene.frame_start
    n = 0
    for action in bpy.data.actions:
        for fc in _action_fcurves(action):
            for mod in fc.modifiers:
                cycle = core.parse_osc_name(mod.name)
                if cycle is None or mod.type != "FNGENERATOR":
                    continue
                user_off = mod.phase_offset + mod.phase_multiplier * start
                mod.phase_multiplier = core.phase_multiplier(g.bpm, g.fps, cycle)
                mod.phase_offset = user_off - mod.phase_multiplier * start
                n += 1
    return n


class VJBG_OT_generate(bpy.types.Operator):
    """Set scene fps + loop-exact frame range, generate beat/bar markers, and
    re-sync all BPM oscillators to the current BPM"""
    bl_idname = "bpm_grid.generate"
    bl_label = "Generate Beat Grid"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        g = scene.bpm_grid
        fpb = core.frames_per_beat(g.bpm, g.fps)
        total = core.total_frames(g.beats, fpb)

        scene.render.fps = g.fps
        scene.render.fps_base = 1.0
        start = scene.frame_start
        scene.frame_end = start + total - 1

        _remove_tracked(scene)
        created = []
        bars_only = g.marker_density == "BARS_ONLY"
        for n in core.beat_indices(g.beats, g.beats_per_bar, bars_only):
            name = core.marker_label(n, g.beats_per_bar)
            frame = core.beat_frame(start, n, fpb)
            scene.timeline_markers.new(name, frame=frame)
            created.append([name, frame])
        g.generated_markers = json.dumps(created)

        synced = _resync_oscillators(scene)

        if not core.is_loop_exact(g.beats, fpb):
            self.report({"WARNING"},
                        f"Loop inexact: {g.beats * fpb:.3f} frames — "
                        f"clip will not loop seamlessly")
        else:
            self.report({"INFO"},
                        f"{len(created)} markers, {total} frames"
                        + (f", {synced} oscillator(s) re-synced" if synced else ""))
        return {"FINISHED"}


class VJBG_OT_clear_markers(bpy.types.Operator):
    """Remove only the markers created by Generate (yours are untouched)"""
    bl_idname = "bpm_grid.clear_markers"
    bl_label = "Clear Beat Markers"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        count = len(_tracked_markers(context.scene))
        if not count:
            self.report({"INFO"}, "No generated markers to clear")
            return {"CANCELLED"}
        _remove_tracked(context.scene)
        self.report({"INFO"}, f"Removed {count} generated markers")
        return {"FINISHED"}


CLASSES = (VJBG_OT_generate, VJBG_OT_clear_markers)
