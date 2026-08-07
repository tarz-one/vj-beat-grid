# SPDX-License-Identifier: GPL-3.0-or-later
bl_info = {
    "name": "VJ Beat Grid",
    "author": "Bryan (tarz) + Claude",
    "version": (0, 2, 0),
    "blender": (3, 6, 0),
    "location": "3D View & Graph Editor sidebar ▸ Beat Grid",
    "description": "BPM-synced scene setup: beat grid markers, loop-exact "
                   "frame range, BPM-locked oscillators, spins and quantizing",
    "category": "Animation",
    "doc_url": "https://github.com/tarz-one/vj-beat-grid",
}

import bpy

if "operators" in locals():
    # Re-imported over a live session (installer overwrite or Reload Scripts):
    # rebinding via `from . import ...` would keep stale submodules cached in
    # sys.modules, so force re-execution in dependency order.
    import importlib
    core = importlib.reload(core)
    operators = importlib.reload(operators)
    ui = importlib.reload(ui)
else:
    from . import core, operators, ui


# Cycle lengths as exact musical ratios. The phase math takes any positive
# rational, so triplet and dotted feels cost nothing but menu entries.
_CYCLE_ITEMS = [
    ("1/4", "1/4 beat", "Sixteenth"),
    ("1/3", "1/3 beat (triplet)", "Eighth triplet"),
    ("3/8", "3/8 beat (dotted)", "Dotted sixteenth"),
    ("1/2", "1/2 beat", "Eighth"),
    ("2/3", "2/3 beat (triplet)", "Quarter triplet"),
    ("3/4", "3/4 beat (dotted)", "Dotted eighth"),
    ("1", "1 beat", "Quarter"),
    ("4/3", "4/3 beat (triplet)", "Half triplet"),
    ("3/2", "3/2 beat (dotted)", "Dotted quarter"),
    ("2", "2 beats", "Half"),
    ("8/3", "8/3 beat (triplet)", "Whole triplet"),
    ("3", "3 beats", "Dotted half"),
    ("4", "4 beats", "One bar in 4/4"),
    ("6", "6 beats", "Dotted whole"),
    ("8", "8 beats", "Two bars in 4/4"),
]

_DIVISION_ITEMS = [
    ("1", "1 / beat", "Hold for a whole beat"),
    ("2", "2 / beat", "Eighths"),
    ("3", "3 / beat", "Triplets"),
    ("4", "4 / beat", "Sixteenths"),
    ("8", "8 / beat", "Thirty-seconds"),
]


class VJBGSettings(bpy.types.PropertyGroup):
    # --- grid ---
    bpm: bpy.props.FloatProperty(
        name="BPM", default=100.0, min=1.0, soft_max=300.0, precision=2,
        description="Visual BPM of the loop. The ground-truth workflow authors "
                    "every clip at one standard (100) so live tempo is just a "
                    "playback percentage")
    fps: bpy.props.IntProperty(
        name="FPS", default=30, min=1, soft_max=120,
        description="Scene frame rate to apply (integer rates only)")
    beats: bpy.props.IntProperty(
        name="Beats", default=64, min=1, soft_max=512,
        description="Loop length in beats (powers of 2 recommended)")
    beats_per_bar: bpy.props.IntProperty(
        name="Beats/Bar", default=4, min=1, soft_max=16,
        description="Time signature numerator for bar.beat marker names")
    marker_density: bpy.props.EnumProperty(
        name="Marker Density",
        items=[("EVERY_BEAT", "Every Beat", "Marker on every beat"),
               ("BARS_ONLY", "Bars Only", "Marker on bar downbeats only")],
        default="EVERY_BEAT")
    dj_bpm: bpy.props.FloatProperty(
        name="DJ Tempo", default=128.0, min=1.0, soft_max=300.0, precision=1,
        description="Live tempo to check against — shows the playback percentage "
                    "this clip needs in Resolume")

    # --- oscillator ---
    osc_beats_per_cycle: bpy.props.EnumProperty(
        name="Cycle", items=_CYCLE_ITEMS, default="1",
        description="Length of one full oscillation, in beats")
    osc_waveform: bpy.props.EnumProperty(
        name="Waveform",
        items=[("SIN", "Zero on beat (Sine)",
                "Starts at the midpoint moving up on the downbeat"),
               ("COS", "Peak on beat (Cosine)",
                "Starts at maximum on the downbeat")],
        default="SIN")
    osc_amplitude: bpy.props.FloatProperty(
        name="Amplitude", default=1.0, precision=3,
        description="Swing either side of the midpoint, in the property's own "
                    "units (degrees for rotation)")
    osc_offset_beats: bpy.props.FloatProperty(
        name="Offset (beats)", default=0.0, precision=3,
        description="Phase offset in beats")
    osc_use_current_midpoint: bpy.props.BoolProperty(
        name="Oscillate around current value", default=True,
        description="Use the property's current value as the oscillation midpoint")
    osc_additive: bpy.props.BoolProperty(
        name="Add to existing animation", default=False,
        description="Layer the wave on top of the channel's keyframes instead of "
                    "replacing them")

    # --- spin ---
    spin_beats_per_turn: bpy.props.EnumProperty(
        name="Beats / Turn", items=_CYCLE_ITEMS, default="4",
        description="Beats for one full revolution")
    spin_offset_beats: bpy.props.FloatProperty(
        name="Spin Offset (beats)", default=0.0, precision=3)
    spin_reverse: bpy.props.BoolProperty(
        name="Reverse", default=False, description="Spin the other way")

    # --- beat keys / quantize ---
    beat_key_density: bpy.props.EnumProperty(
        name="Stamp On",
        items=[("EVERY_BEAT", "Every Beat", "A key on every beat"),
               ("BARS_ONLY", "Bars Only", "A key on every downbeat")],
        default="EVERY_BEAT")
    beat_key_interp: bpy.props.EnumProperty(
        name="Interpolation",
        items=[("CONSTANT", "Hold (on-beat cut)", "Value snaps and holds — the classic cut"),
               ("LINEAR", "Linear", "Straight ramp between beats"),
               ("BEZIER", "Bezier", "Smooth ease between beats")],
        default="CONSTANT")
    quantize_division: bpy.props.EnumProperty(
        name="Quantize", items=_DIVISION_ITEMS, default="1",
        description="Steps per beat when snapping motion to the grid")

    # --- cascade ---
    cascade_spread_beats: bpy.props.FloatProperty(
        name="Spread (beats)", default=1.0, min=0.0, soft_max=16.0, precision=3,
        description="Total phase spread across the whole selection")
    cascade_order: bpy.props.EnumProperty(
        name="Order",
        items=[("SELECTION", "Selection", "Order objects were selected in"),
               ("NAME", "Name", "Alphabetical"),
               ("X", "World X", "Left to right"),
               ("Y", "World Y", "Back to front"),
               ("DIST", "Distance from Active", "Radiating out from the active object")],
        default="SELECTION")
    cascade_ring: bpy.props.BoolProperty(
        name="Wrap (ring)", default=True,
        description="Spread exclusively so the last item leads back into the "
                    "first — what makes a cascade loop")
    cascade_reverse: bpy.props.BoolProperty(name="Reverse", default=False)

    # --- delivery ---
    clip_name: bpy.props.StringProperty(
        name="Clip Name", default="",
        description="Base name for the render; tempo and length are appended "
                    "automatically. Defaults to the .blend name")
    delivery_format: bpy.props.EnumProperty(
        name="Format",
        items=[("PNG", "PNG sequence", "RGBA frames — the safe path into Resolume Alley"),
               ("FFMPEG", "FFmpeg video", "Single-file preview")],
        default="PNG")
    delivery_alpha: bpy.props.BoolProperty(
        name="Transparent film", default=True,
        description="Render with a transparent background for layering")

    # --- internal registries ---
    generated_markers: bpy.props.StringProperty(
        name="Generated Markers", default="", options={"HIDDEN"},
        description="Internal JSON registry of markers created by Generate")
    foreign_markers: bpy.props.StringProperty(
        name="Foreign Markers", default="", options={"HIDDEN"},
        description="Internal snapshot of markers that were not ours, so Clear "
                    "can never delete one")


_CLASSES = (VJBGSettings,) + operators.CLASSES + ui.CLASSES


def register():
    registered = []
    try:
        for cls in _CLASSES:
            bpy.utils.register_class(cls)
            registered.append(cls)
        bpy.types.Scene.bpm_grid = bpy.props.PointerProperty(type=VJBGSettings)
        bpy.types.UI_MT_button_context_menu.append(operators.menu_button_context)
        bpy.types.GRAPH_MT_channel.append(operators.menu_graph_channel)
    except Exception:
        # Never leave half-registered classes behind on failure.
        for cls in reversed(registered):
            try:
                bpy.utils.unregister_class(cls)
            except RuntimeError:
                pass
        raise


def unregister():
    for menu, fn in ((bpy.types.GRAPH_MT_channel, operators.menu_graph_channel),
                     (bpy.types.UI_MT_button_context_menu, operators.menu_button_context)):
        try:
            menu.remove(fn)
        except (ValueError, AttributeError):
            pass
    # Only drop the property if it is still ours to drop.
    if getattr(bpy.types.Scene, "bpm_grid", None) is not None:
        try:
            del bpy.types.Scene.bpm_grid
        except AttributeError:
            pass
    for cls in reversed(_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass
