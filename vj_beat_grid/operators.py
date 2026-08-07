# SPDX-License-Identifier: GPL-3.0-or-later
import json

import bpy

from . import core


# --- Blender-version compatibility -----------------------------------------
# Blender 5.x removed the legacy Action API (action.fcurves) in favor of
# slotted actions (layers -> strips -> channelbags). Probed live on 5.1.1.
# (FModifierFunctionGenerator.function_type is NOT a 5.x rename — 3.6.0 already
# uses that name, so no shim is needed for it.)

def _action_fcurves(action):
    """Every F-Curve in an action, across the legacy and slotted APIs."""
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
    ad = getattr(id_data, "animation_data", None)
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


# --- context helpers ---------------------------------------------------------

def _is_fcurve_editor(context):
    """True only in the *Graph* Editor.

    The Drivers Editor shares area.type 'GRAPH_EDITOR' and Blender draws the
    same GRAPH_MT_channel menu there, so branching on area.type alone would let
    us attach generators to driver F-Curves and silently discard the drivers.
    """
    area = getattr(context, "area", None)
    if not area or area.type != "GRAPH_EDITOR":
        return False
    return getattr(context.space_data, "mode", "FCURVES") != "DRIVERS"


def _in_drivers_editor(context):
    area = getattr(context, "area", None)
    return (area is not None and area.type == "GRAPH_EDITOR"
            and getattr(context.space_data, "mode", "FCURVES") == "DRIVERS")


def _selected_fcurves(context):
    return list(getattr(context, "selected_editable_fcurves", None) or [])


def _has_button_target(context):
    return getattr(context, "property", None) is not None


# --- scene-scoped action walk ------------------------------------------------

def _scene_animdata(scene):
    """AnimData blocks reachable from this scene.

    Re-sync must not reach into other scenes: it retunes with *this* scene's
    BPM/fps/frame_start, which is wrong for anything living elsewhere in the file.
    """
    seen = set()
    out = []

    def add(id_data):
        if id_data is None:
            return
        key = id_data.as_pointer()
        if key in seen:
            return
        seen.add(key)
        ad = getattr(id_data, "animation_data", None)
        if ad:
            out.append(ad)

    add(scene)
    add(scene.world)
    add(getattr(scene, "node_tree", None))
    for obj in scene.objects:
        add(obj)
        data = getattr(obj, "data", None)
        add(data)
        add(getattr(data, "shape_keys", None))
        for slot in getattr(obj, "material_slots", ()):
            mat = slot.material
            if mat is not None:
                add(mat)
                add(getattr(mat, "node_tree", None))
    return out


def _animdata_actions(ad):
    """The action(s) an AnimData block plays, including NLA strips."""
    acts = []
    if ad.action:
        acts.append(ad.action)
    for track in getattr(ad, "nla_tracks", ()):
        for strip in track.strips:
            if strip.action:
                acts.append(strip.action)
    return acts


def _writable(action):
    """Linked library data is read-only: writes appear to work in-session and
    silently revert on reload."""
    return action.library is None and not action.is_library_indirect


def _scene_tagged_modifiers(scene):
    """(fcurve, modifier, tag) for every BPM modifier reachable from the scene."""
    found = []
    seen_actions = set()
    for ad in _scene_animdata(scene):
        for act in _animdata_actions(ad):
            key = act.as_pointer()
            if key in seen_actions:
                continue
            seen_actions.add(key)
            if not _writable(act):
                continue
            for fc in _action_fcurves(act):
                for mod in fc.modifiers:
                    tag = core.parse_tag(mod.name)
                    if tag is not None:
                        found.append((fc, mod, tag))
    return found


def _resync_motion(scene):
    """Retune every BPM modifier in this scene to the current BPM/fps.

    Phase is recomputed from the offset stored in the tag rather than
    reverse-engineered from radians, so moving frame_start no longer corrupts it.
    """
    g = scene.bpm_grid
    start = scene.frame_start
    fpb = core.frames_per_beat(g.bpm, g.fps)
    count = 0
    for fc, mod, tag in _scene_tagged_modifiers(scene):
        if tag.kind == "Osc" and mod.type == "FNGENERATOR":
            mult = core.phase_multiplier(g.bpm, g.fps, tag.cycle)
            mod.phase_multiplier = mult
            mod.phase_offset = core.phase_offset(tag.offset_beats, tag.cycle, mult, start)
        elif tag.kind == "Spin" and mod.type == "GENERATOR":
            upt = core.units_per_turn(fc.data_path)
            c0, slope = core.spin_coefficients(g.bpm, g.fps, tag.cycle, start, upt)
            mod.coefficients = (c0 + slope * tag.offset_beats * fpb, slope)
        elif tag.kind == "Step" and mod.type == "STEPPED":
            mod.frame_step = core.stepped_frame_step(fpb, tag.cycle)
            mod.frame_offset = start
        else:
            continue
        count += 1
    return count


# --- markers -----------------------------------------------------------------

def _read_pairs(raw):
    """Tolerant registry reader — accepts rows with extra trailing fields."""
    if not raw:
        return []
    try:
        rows = json.loads(raw)
    except (ValueError, TypeError):
        return []
    out = []
    for row in rows:
        try:
            out.append((row[0], int(row[1])))
        except (TypeError, IndexError, ValueError):
            continue
    return out


def _tracked_markers(scene):
    return _read_pairs(scene.bpm_grid.generated_markers)


def _foreign_markers(scene):
    return _read_pairs(scene.bpm_grid.foreign_markers)


def _snapshot_foreign(scene):
    """Record every marker that is not ours, so regeneration can never eat one
    (a hand-placed marker legitimately named '1.1' at frame 1, for instance)."""
    tracked = set(_tracked_markers(scene))
    foreign = [[m.name, m.frame] for m in scene.timeline_markers
               if (m.name, m.frame) not in tracked]
    scene.bpm_grid.foreign_markers = json.dumps(foreign)


def _remove_tracked(scene):
    """Remove our markers only: exact (name, frame) matches, plus orphans that
    kept our name after being dragged.

    The foreign snapshot is honoured by COUNT, not by pair. If the user already
    had a marker named '1.1' at frame 1 and Generate then made its own, both
    match the same pair — protecting the pair outright would strand our
    duplicate forever, so we keep exactly as many as were there before.
    """
    tracked = set(_tracked_markers(scene))
    our_names = {name for name, _ in tracked}
    budget = {}
    for pair in _foreign_markers(scene):
        budget[pair] = budget.get(pair, 0) + 1

    removed = 0
    for m in list(scene.timeline_markers):
        pair = (m.name, m.frame)
        if budget.get(pair):
            budget[pair] -= 1      # this one was the user's; keep it
            continue
        if pair in tracked or m.name in our_names:
            scene.timeline_markers.remove(m)
            removed += 1
    scene.bpm_grid.generated_markers = ""
    return removed


# --- shared target resolution -------------------------------------------------

def _resolve_button_target(context):
    """From a right-clicked property button, return (id_data, full_path, index)."""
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


def _is_driven(id_data, path, index):
    ad = getattr(id_data, "animation_data", None)
    if not ad:
        return False
    return any(d.data_path == path and (index < 0 or d.array_index == index)
               for d in ad.drivers)


def _find_fcurves(id_data, path, index):
    return [fc for fc in _datablock_fcurves(id_data)
            if fc.data_path == path and (index < 0 or fc.array_index == index)]


def _button_target_fcurves(context, create=False):
    """F-Curves for the right-clicked property. Returns (target, fcurves, error)."""
    target = _resolve_button_target(context)
    if target is None:
        return None, [], "No property under the cursor"
    id_data, path, index = target
    if _is_driven(id_data, path, index):
        return target, [], ("This property is driven — remove the driver first, "
                            "or drive it from a BPM-locked channel instead")
    found = _find_fcurves(id_data, path, index)
    if not found and create:
        try:
            id_data.keyframe_insert(data_path=path, index=index)
        except (RuntimeError, TypeError):
            return target, [], "Property is not animatable"
        found = _find_fcurves(id_data, path, index)
        if not found:
            return target, [], "Property is not animatable"
    return target, found, None


def _prop_rna(id_data, path):
    """RNA definition of the target property, for unit awareness."""
    try:
        if "." in path:
            owner_path, prop_name = path.rsplit(".", 1)
            owner = id_data.path_resolve(owner_path)
        else:
            owner, prop_name = id_data, path
        return owner.bl_rna.properties.get(prop_name)
    except (ValueError, AttributeError, TypeError):
        return None


def _amplitude_scale(id_data, path, fallback_data_path=""):
    """Amplitude is written in the channel's native units. Rotation channels are
    radians while the UI field the user read was degrees, so 1.0 would mean 57.3°."""
    rna = _prop_rna(id_data, path) if id_data is not None else None
    if rna is not None and getattr(rna, "unit", "NONE") == "ROTATION":
        return core.TAU / 360.0
    if core.is_rotation_path(fallback_data_path or path or ""):
        return core.TAU / 360.0
    return 1.0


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


# --- modifier application -----------------------------------------------------

def remove_motion_from_fcurve(fc, kinds=None):
    """Remove our tagged modifiers from fc. Returns count removed."""
    ours = []
    for m in fc.modifiers:
        tag = core.parse_tag(m.name)
        if tag is not None and (kinds is None or tag.kind in kinds):
            ours.append(m)
    for m in ours:
        fc.modifiers.remove(m)
    return len(ours)


def apply_oscillator_to_fcurve(fc, g, scene, midpoint=None, offset_beats=None,
                               amp_scale=1.0):
    """Add (or replace) our Built-in Function modifier on fc.

    midpoint is sampled *after* removing any existing oscillator — sampling
    before would capture midpoint + amplitude*sin(phase) and ratchet the
    channel a little further from home on every re-apply.
    """
    remove_motion_from_fcurve(fc, kinds={"Osc"})
    if midpoint is None:
        midpoint = fc.evaluate(scene.frame_current)
    cycle = core.parse_ratio(g.osc_beats_per_cycle)
    offset = g.osc_offset_beats if offset_beats is None else offset_beats
    mod = fc.modifiers.new("FNGENERATOR")
    mod.name = core.encode_tag("Osc", cycle, offset)
    mod.function_type = g.osc_waveform
    mod.use_additive = g.osc_additive
    mod.amplitude = g.osc_amplitude * amp_scale
    # In additive mode the curve's own keyframes supply the base value.
    mod.value_offset = 0.0 if g.osc_additive else (
        midpoint if g.osc_use_current_midpoint else 0.0)
    mod.phase_multiplier = core.phase_multiplier(g.bpm, g.fps, cycle)
    mod.phase_offset = core.phase_offset(offset, cycle, mod.phase_multiplier,
                                         scene.frame_start)
    return mod


def apply_spin_to_fcurve(fc, g, scene, offset_beats=None):
    """Add a never-reversing BPM-locked spin (linear Generator, additive)."""
    remove_motion_from_fcurve(fc, kinds={"Spin"})
    cycle = core.parse_ratio(g.spin_beats_per_turn)
    offset = g.spin_offset_beats if offset_beats is None else offset_beats
    upt = core.units_per_turn(fc.data_path)
    fpb = core.frames_per_beat(g.bpm, g.fps)
    c0, slope = core.spin_coefficients(g.bpm, g.fps, cycle, scene.frame_start, upt)
    if g.spin_reverse:
        c0, slope = -c0, -slope
    mod = fc.modifiers.new("GENERATOR")
    mod.name = core.encode_tag("Spin", cycle, offset)
    mod.mode = "POLYNOMIAL"
    mod.poly_order = 1
    mod.coefficients = (c0 + slope * offset * fpb, slope)
    mod.use_additive = True
    return mod


def apply_step_to_fcurve(fc, g, scene):
    """Quantize a channel to the beat grid (Stepped modifier, phase-aligned)."""
    remove_motion_from_fcurve(fc, kinds={"Step"})
    division = core.parse_ratio(g.quantize_division)
    fpb = core.frames_per_beat(g.bpm, g.fps)
    mod = fc.modifiers.new("STEPPED")
    mod.name = core.encode_tag("Step", division)
    mod.frame_step = core.stepped_frame_step(fpb, division)
    mod.frame_offset = scene.frame_start
    return mod


# --- operators: grid ----------------------------------------------------------

class VJBG_OT_generate(bpy.types.Operator):
    """Set scene fps + loop-exact frame range, generate beat/bar markers, and
    re-sync this scene's BPM motion to the current BPM"""
    bl_idname = "bpm_grid.generate"
    bl_label = "Generate Beat Grid"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        g = scene.bpm_grid
        fpb = core.frames_per_beat(g.bpm, g.fps)
        total = core.total_frames(g.beats, fpb)
        warnings = []

        old_base = scene.render.fps_base
        if abs(old_base - 1.0) > 1e-6:
            warnings.append(
                f"frame rate {scene.render.fps / old_base:.3f} -> {g.fps} fps "
                "(fps_base reset to 1.0)")
        scene.render.fps = g.fps
        scene.render.fps_base = 1.0

        start = scene.frame_start
        scene.frame_end = start + total - 1
        if scene.use_preview_range:
            scene.frame_preview_start = start
            scene.frame_preview_end = scene.frame_end

        if scene.frame_step != 1:
            warnings.append(f"frame step is {scene.frame_step} — the render will "
                            "drop beats; set it to 1")

        _snapshot_foreign(scene)
        _remove_tracked(scene)
        created = []
        bars_only = g.marker_density == "BARS_ONLY"
        for n in core.beat_indices(g.beats, g.beats_per_bar, bars_only):
            name = core.marker_label(n, g.beats_per_bar)
            frame = core.beat_frame(start, n, fpb)
            scene.timeline_markers.new(name, frame=frame)
            created.append([name, frame])
        g.generated_markers = json.dumps(created)

        synced = _resync_motion(scene)

        if not core.is_loop_exact(g.beats, fpb):
            warnings.append(f"loop inexact: {g.beats * fpb:.3f} frames")
        if not core.is_bar_aligned(g.beats, g.beats_per_bar):
            warnings.append(f"ends mid-bar: {core.bars_in_loop(g.beats, g.beats_per_bar):.2f} bars")
        osc_cycle = core.parse_ratio(g.osc_beats_per_cycle)
        if not core.is_osc_loop_exact(g.beats, osc_cycle):
            warnings.append(
                f"oscillator runs {core.cycles_in_loop(g.beats, osc_cycle):.2f} "
                "cycles — it will jump at the seam")

        msg = f"{len(created)} markers, {total} frames"
        if synced:
            msg += f", {synced} BPM modifier(s) re-synced"
        if warnings:
            self.report({"WARNING"}, msg + " — " + "; ".join(warnings))
        else:
            self.report({"INFO"}, msg)
        return {"FINISHED"}


class VJBG_OT_clear_markers(bpy.types.Operator):
    """Remove only the markers created by Generate (yours are untouched)"""
    bl_idname = "bpm_grid.clear_markers"
    bl_label = "Clear Beat Markers"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return bool(context.scene and _tracked_markers(context.scene))

    def execute(self, context):
        removed = _remove_tracked(context.scene)
        self.report({"INFO"}, f"Removed {removed} generated markers")
        return {"FINISHED"}


# --- operators: motion --------------------------------------------------------

class _MotionOperatorBase:
    """Shared targeting: Graph Editor selection, or the right-clicked property."""

    @classmethod
    def poll(cls, context):
        if _in_drivers_editor(context):
            cls.poll_message_set("BPM motion cannot be applied to drivers")
            return False
        if _is_fcurve_editor(context):
            if not _selected_fcurves(context):
                cls.poll_message_set("Select F-Curves in the Graph Editor")
                return False
            return True
        if not _has_button_target(context):
            cls.poll_message_set("Right-click an animatable property")
            return False
        return True

    def _targets(self, context, create=True):
        """Returns (list of (fcurve, id_data, path, index), error)."""
        if _is_fcurve_editor(context):
            return [(fc, None, fc.data_path, fc.array_index)
                    for fc in _selected_fcurves(context)], None
        target, fcurves, err = _button_target_fcurves(context, create=create)
        if err:
            return [], err
        id_data, path, index = target
        return [(fc, id_data, path, fc.array_index if index < 0 else index)
                for fc in fcurves], None


class VJBG_OT_add_oscillator(_MotionOperatorBase, bpy.types.Operator):
    """Add a BPM-locked oscillator (Built-in Function modifier) to this
    property or the selected F-Curves"""
    bl_idname = "bpm_grid.add_oscillator"
    bl_label = "Add BPM Oscillator"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        g = scene.bpm_grid
        targets, err = self._targets(context)
        if err:
            self.report({"ERROR"}, err)
            return {"CANCELLED"}
        for fc, id_data, path, index in targets:
            amp_scale = _amplitude_scale(id_data, path, fc.data_path)
            apply_oscillator_to_fcurve(fc, g, scene, amp_scale=amp_scale)
        cycle = core.parse_ratio(g.osc_beats_per_cycle)
        msg = f"BPM oscillator on {len(targets)} channel(s)"
        if not core.is_osc_loop_exact(g.beats, cycle):
            self.report({"WARNING"}, msg + f" — {core.cycles_in_loop(g.beats, cycle):.2f} "
                        "cycles over the loop, it will jump at the seam")
        else:
            self.report({"INFO"}, msg)
        return {"FINISHED"}


class VJBG_OT_add_spin(_MotionOperatorBase, bpy.types.Operator):
    """Add a BPM-locked continuous spin (linear Generator modifier) — one full
    turn every N beats, riding on top of existing keyframes"""
    bl_idname = "bpm_grid.add_spin"
    bl_label = "Add BPM Spin"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        g = scene.bpm_grid
        targets, err = self._targets(context)
        if err:
            self.report({"ERROR"}, err)
            return {"CANCELLED"}
        for fc, _id_data, _path, _index in targets:
            apply_spin_to_fcurve(fc, g, scene)
        turns = core.cycles_in_loop(g.beats, core.parse_ratio(g.spin_beats_per_turn))
        msg = f"BPM spin on {len(targets)} channel(s) — {turns:.2f} turns per loop"
        if not core.is_osc_loop_exact(g.beats, core.parse_ratio(g.spin_beats_per_turn)):
            self.report({"WARNING"}, msg + ", not a whole number so it will jump")
        else:
            self.report({"INFO"}, msg)
        return {"FINISHED"}


class VJBG_OT_quantize_to_beat(_MotionOperatorBase, bpy.types.Operator):
    """Snap a channel's motion to the beat grid (Stepped modifier) so it moves
    in hard on-beat jumps instead of smoothly"""
    bl_idname = "bpm_grid.quantize_to_beat"
    bl_label = "Quantize to Beat"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        g = scene.bpm_grid
        targets, err = self._targets(context)
        if err:
            self.report({"ERROR"}, err)
            return {"CANCELLED"}
        for fc, _id_data, _path, _index in targets:
            apply_step_to_fcurve(fc, g, scene)
        self.report({"INFO"}, f"Quantized {len(targets)} channel(s) to "
                              f"1/{g.quantize_division} beat")
        return {"FINISHED"}


class VJBG_OT_stamp_beat_keys(_MotionOperatorBase, bpy.types.Operator):
    """Insert a keyframe on every beat (or bar) across the loop — the scaffold
    for hard on-beat cuts and holds"""
    bl_idname = "bpm_grid.stamp_beat_keys"
    bl_label = "Stamp Keys on Beats"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        g = scene.bpm_grid
        targets, err = self._targets(context)
        if err:
            self.report({"ERROR"}, err)
            return {"CANCELLED"}
        fpb = core.frames_per_beat(g.bpm, g.fps)
        start = scene.frame_start
        indices = core.beat_indices(g.beats, g.beats_per_bar,
                                    g.beat_key_density == "BARS_ONLY")
        stamped = 0
        for fc, _id_data, _path, _index in targets:
            for n in indices:
                frame = core.beat_frame(start, n, fpb)
                kp = fc.keyframe_points.insert(frame, fc.evaluate(frame),
                                               options={"FAST"})
                kp.interpolation = g.beat_key_interp
                stamped += 1
            fc.update()
        self.report({"INFO"}, f"{stamped} keys on {len(targets)} channel(s)")
        return {"FINISHED"}


class VJBG_OT_cascade_oscillator(bpy.types.Operator):
    """Apply the oscillator across the selection with a phase offset per item —
    a wave sweeping through the objects instead of everything in unison"""
    bl_idname = "bpm_grid.cascade_oscillator"
    bl_label = "Cascade BPM Oscillator"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        if _in_drivers_editor(context):
            cls.poll_message_set("BPM motion cannot be applied to drivers")
            return False
        if _is_fcurve_editor(context):
            if len(_selected_fcurves(context)) < 2:
                cls.poll_message_set("Select two or more F-Curves")
                return False
            return True
        if not _has_button_target(context):
            cls.poll_message_set("Right-click a property with objects selected")
            return False
        return len(getattr(context, "selected_objects", ()) or ()) > 1

    def _ordered_objects(self, context):
        objs = list(context.selected_objects)
        g = context.scene.bpm_grid
        active = context.active_object
        if g.cascade_order == "NAME":
            objs.sort(key=lambda o: o.name)
        elif g.cascade_order == "X":
            objs.sort(key=lambda o: o.matrix_world.translation.x)
        elif g.cascade_order == "Y":
            objs.sort(key=lambda o: o.matrix_world.translation.y)
        elif g.cascade_order == "DIST" and active is not None:
            origin = active.matrix_world.translation
            objs.sort(key=lambda o: (o.matrix_world.translation - origin).length)
        return objs

    def execute(self, context):
        scene = context.scene
        g = scene.bpm_grid

        if _is_fcurve_editor(context):
            fcurves = _selected_fcurves(context)
            offsets = core.cascade_offsets(len(fcurves), g.cascade_spread_beats,
                                           g.cascade_ring, g.cascade_reverse)
            for fc, off in zip(fcurves, offsets):
                apply_oscillator_to_fcurve(
                    fc, g, scene, offset_beats=g.osc_offset_beats + off,
                    amp_scale=_amplitude_scale(None, fc.data_path, fc.data_path))
            self.report({"INFO"}, f"Cascaded {len(fcurves)} curves over "
                                  f"{g.cascade_spread_beats:g} beats")
            return {"FINISHED"}

        target = _resolve_button_target(context)
        if target is None:
            self.report({"ERROR"}, "No property under the cursor")
            return {"CANCELLED"}
        _owner, path, index = target
        objs = self._ordered_objects(context)
        offsets = core.cascade_offsets(len(objs), g.cascade_spread_beats,
                                       g.cascade_ring, g.cascade_reverse)
        applied = 0
        skipped = 0
        for obj, off in zip(objs, offsets):
            if _is_driven(obj, path, index):
                skipped += 1
                continue
            fcurves = _find_fcurves(obj, path, index)
            if not fcurves:
                try:
                    obj.keyframe_insert(data_path=path, index=index)
                except (RuntimeError, TypeError):
                    skipped += 1
                    continue
                fcurves = _find_fcurves(obj, path, index)
            amp_scale = _amplitude_scale(obj, path)
            for fc in fcurves:
                apply_oscillator_to_fcurve(
                    fc, g, scene, offset_beats=g.osc_offset_beats + off,
                    amp_scale=amp_scale)
                applied += 1
        msg = f"Cascaded {applied} channel(s) over {g.cascade_spread_beats:g} beats"
        if skipped:
            msg += f", {skipped} object(s) skipped"
        self.report({"INFO"}, msg)
        return {"FINISHED"}


class VJBG_OT_scale_oscillator(bpy.types.Operator):
    """Halve or double the cycle length of existing BPM motion, keeping
    amplitude, midpoint and phase"""
    bl_idname = "bpm_grid.scale_oscillator"
    bl_label = "Retime BPM Motion"
    bl_options = {"REGISTER", "UNDO"}

    factor: bpy.props.FloatProperty(
        name="Cycle Factor", default=2.0,
        description="Multiplier on cycle LENGTH: 2 = half-time, 0.5 = double-time")

    @classmethod
    def poll(cls, context):
        return context.scene is not None

    def execute(self, context):
        scene = context.scene
        g = scene.bpm_grid
        fpb = core.frames_per_beat(g.bpm, g.fps)
        start = scene.frame_start
        scoped = _selected_fcurves(context) if _is_fcurve_editor(context) else None
        touched = 0
        for fc, mod, tag in _scene_tagged_modifiers(scene):
            if scoped is not None and fc not in scoped:
                continue
            new_cycle = tag.cycle * self.factor
            mod.name = core.encode_tag(tag.kind, new_cycle, tag.offset_beats)
            if tag.kind == "Osc" and mod.type == "FNGENERATOR":
                mult = core.phase_multiplier(g.bpm, g.fps, new_cycle)
                mod.phase_multiplier = mult
                mod.phase_offset = core.phase_offset(tag.offset_beats, new_cycle,
                                                     mult, start)
            elif tag.kind == "Spin" and mod.type == "GENERATOR":
                upt = core.units_per_turn(fc.data_path)
                c0, slope = core.spin_coefficients(g.bpm, g.fps, new_cycle, start, upt)
                mod.coefficients = (c0 + slope * tag.offset_beats * fpb, slope)
            elif tag.kind == "Step" and mod.type == "STEPPED":
                mod.frame_step = core.stepped_frame_step(fpb, new_cycle)
            touched += 1
        if not touched:
            self.report({"INFO"}, "No BPM motion found to retime")
            return {"CANCELLED"}
        label = "half-time" if self.factor > 1 else "double-time"
        self.report({"INFO"}, f"Retimed {touched} modifier(s) to {label}")
        return {"FINISHED"}


class VJBG_OT_remove_oscillator(bpy.types.Operator):
    """Remove BPM oscillators, spins and quantizers from this property or the
    selected F-Curves"""
    bl_idname = "bpm_grid.remove_oscillator"
    bl_label = "Remove BPM Motion"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        if _is_fcurve_editor(context):
            return bool(_selected_fcurves(context))
        return _has_button_target(context)

    def execute(self, context):
        if _is_fcurve_editor(context):
            fcurves = _selected_fcurves(context)
        else:
            _target, fcurves, err = _button_target_fcurves(context, create=False)
            if err:
                self.report({"ERROR"}, err)
                return {"CANCELLED"}
        removed = sum(remove_motion_from_fcurve(fc) for fc in fcurves)
        if not removed:
            self.report({"INFO"}, "No BPM motion found here")
            return {"CANCELLED"}
        self.report({"INFO"}, f"Removed {removed} BPM modifier(s)")
        return {"FINISHED"}


# --- operators: delivery ------------------------------------------------------

class VJBG_OT_setup_output(bpy.types.Operator):
    """Configure render output for VJ delivery: alpha, no frame skipping, and a
    filename that carries the clip's own tempo"""
    bl_idname = "bpm_grid.setup_output"
    bl_label = "Set Up VJ Output"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.scene is not None

    def execute(self, context):
        scene = context.scene
        g = scene.bpm_grid
        r = scene.render
        notes = []

        if scene.frame_step != 1:
            scene.frame_step = 1
            notes.append("frame step reset to 1")

        r.image_settings.file_format = g.delivery_format
        if g.delivery_format == "PNG":
            r.image_settings.color_mode = "RGBA"
            r.film_transparent = g.delivery_alpha
        else:
            r.image_settings.color_mode = "RGB"
            r.film_transparent = False
            if hasattr(r.image_settings, "quality"):
                r.image_settings.quality = 95

        stem = bpy.path.display_name_from_filepath(bpy.data.filepath) or g.clip_name
        base = core.clip_basename(g.clip_name or stem, g.bpm, g.fps, g.beats)
        directory = r.filepath.rsplit("/", 1)[0] if "/" in r.filepath else "//render"
        r.filepath = f"{directory}/{base}_"
        notes.append(f"output -> {r.filepath}")

        self.report({"INFO"}, "; ".join(notes))
        return {"FINISHED"}


# --- menus --------------------------------------------------------------------

def _draw_motion_ops(layout):
    layout.separator()
    layout.operator(VJBG_OT_add_oscillator.bl_idname, icon="FCURVE")
    layout.operator(VJBG_OT_add_spin.bl_idname, icon="FILE_REFRESH")
    layout.operator(VJBG_OT_cascade_oscillator.bl_idname, icon="MOD_ARRAY")
    layout.operator(VJBG_OT_stamp_beat_keys.bl_idname, icon="KEYFRAME_HLT")
    layout.operator(VJBG_OT_quantize_to_beat.bl_idname, icon="IPO_CONSTANT")
    layout.operator(VJBG_OT_remove_oscillator.bl_idname, icon="X")


def menu_button_context(self, context):
    if getattr(context, "property", None):
        _draw_motion_ops(self.layout)


def menu_graph_channel(self, context):
    # Suppressed in the Drivers Editor, which shares this menu.
    if not _in_drivers_editor(context):
        _draw_motion_ops(self.layout)


CLASSES = (
    VJBG_OT_generate,
    VJBG_OT_clear_markers,
    VJBG_OT_add_oscillator,
    VJBG_OT_add_spin,
    VJBG_OT_quantize_to_beat,
    VJBG_OT_stamp_beat_keys,
    VJBG_OT_cascade_oscillator,
    VJBG_OT_scale_oscillator,
    VJBG_OT_remove_oscillator,
    VJBG_OT_setup_output,
)
