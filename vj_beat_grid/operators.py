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


# --- oscillators ------------------------------------------------------------

def apply_oscillator_to_fcurve(fc, g, scene, midpoint):
    """Add (or replace) our FNGENERATOR on fc using panel settings g.
    Returns the modifier."""
    remove_oscillators_from_fcurve(fc)
    cycle = float(g.osc_beats_per_cycle)
    mod = fc.modifiers.new("FNGENERATOR")
    mod.name = core.encode_osc_name(cycle)
    _set_waveform(mod, g.osc_waveform)
    mod.use_additive = False
    mod.amplitude = g.osc_amplitude
    mod.value_offset = midpoint if g.osc_use_current_midpoint else 0.0
    mod.phase_multiplier = core.phase_multiplier(g.bpm, g.fps, cycle)
    mod.phase_offset = core.phase_offset(
        g.osc_offset_beats, cycle, mod.phase_multiplier, scene.frame_start)
    return mod


def remove_oscillators_from_fcurve(fc):
    """Remove all our tagged modifiers from fc. Returns count removed."""
    ours = [m for m in fc.modifiers if core.parse_osc_name(m.name) is not None]
    for m in ours:
        fc.modifiers.remove(m)
    return len(ours)


def _resolve_button_target(context):
    """From a right-clicked property button, return (id_data, full_path, index)
    or None. Handles context.property returning either the owning ID or a
    sub-struct, and either a bare identifier or a full-from-ID data path."""
    prop = getattr(context, "property", None)
    if not prop:
        return None
    ptr, path, index = prop
    if isinstance(ptr, bpy.types.ID):
        return ptr, path, index
    id_data = ptr.id_data
    if id_data is None:
        return None
    try:
        full_path = ptr.path_from_id(path)
    except ValueError:
        full_path = path  # path was already full-from-ID
    return id_data, full_path, index


def _button_target_fcurves(context, create=False):
    """F-Curves for the right-clicked property. With create=True, inserts a
    baseline keyframe first when the property has no animation."""
    target = _resolve_button_target(context)
    if target is None:
        return None, []
    id_data, path, index = target

    def _find():
        return [fc for fc in _datablock_fcurves(id_data)
                if fc.data_path == path and (index < 0 or fc.array_index == index)]

    found = _find()
    if not found and create:
        try:
            id_data.keyframe_insert(data_path=path, index=index)
        except (RuntimeError, TypeError):
            return (id_data, path, index), []
        found = _find()
    return (id_data, path, index), found


def _current_value(id_data, path, index):
    try:
        val = id_data.path_resolve(path)
    except ValueError:
        return 0.0
    if index >= 0:
        try:
            return float(val[index])
        except TypeError:
            pass
    try:
        return float(val)
    except TypeError:
        return 0.0


class VJBG_OT_add_oscillator(bpy.types.Operator):
    """Add a BPM-locked oscillator (Built-in Function modifier) to this
    property / the selected F-Curves"""
    bl_idname = "bpm_grid.add_oscillator"
    bl_label = "Add BPM Oscillator"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        g = scene.bpm_grid
        area = context.area.type if context.area else ""
        applied = 0
        if area == "GRAPH_EDITOR":
            fcurves = list(context.selected_editable_fcurves or [])
            if not fcurves:
                self.report({"INFO"}, "No F-Curves selected in the Graph Editor")
                return {"CANCELLED"}
            frame = scene.frame_current
            for fc in fcurves:
                apply_oscillator_to_fcurve(fc, g, scene, midpoint=fc.evaluate(frame))
                applied += 1
        else:
            target, fcurves = _button_target_fcurves(context, create=True)
            if target is None:
                self.report({"ERROR"}, "No property under the cursor")
                return {"CANCELLED"}
            if not fcurves:
                self.report({"ERROR"}, "Property is not animatable")
                return {"CANCELLED"}
            id_data, path, index = target
            for fc in fcurves:
                mid = _current_value(id_data, path, fc.array_index if index < 0 else index)
                apply_oscillator_to_fcurve(fc, g, scene, midpoint=mid)
                applied += 1
        self.report({"INFO"}, f"BPM oscillator on {applied} channel(s)")
        return {"FINISHED"}


class VJBG_OT_remove_oscillator(bpy.types.Operator):
    """Remove BPM oscillator(s) from this property / the selected F-Curves"""
    bl_idname = "bpm_grid.remove_oscillator"
    bl_label = "Remove BPM Oscillator"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        area = context.area.type if context.area else ""
        if area == "GRAPH_EDITOR":
            fcurves = list(context.selected_editable_fcurves or [])
        else:
            _target, fcurves = _button_target_fcurves(context, create=False)
        removed = sum(remove_oscillators_from_fcurve(fc) for fc in fcurves)
        if not removed:
            self.report({"INFO"}, "No BPM oscillators found here")
            return {"CANCELLED"}
        self.report({"INFO"}, f"Removed {removed} BPM oscillator(s)")
        return {"FINISHED"}


def menu_button_context(self, context):
    if getattr(context, "property", None):
        layout = self.layout
        layout.separator()
        layout.operator(VJBG_OT_add_oscillator.bl_idname, icon="FCURVE")
        layout.operator(VJBG_OT_remove_oscillator.bl_idname)


def menu_graph_channel(self, context):
    layout = self.layout
    layout.separator()
    layout.operator(VJBG_OT_add_oscillator.bl_idname, icon="FCURVE")
    layout.operator(VJBG_OT_remove_oscillator.bl_idname)


CLASSES = (VJBG_OT_generate, VJBG_OT_clear_markers,
           VJBG_OT_add_oscillator, VJBG_OT_remove_oscillator)
