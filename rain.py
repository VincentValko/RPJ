import math

import bmesh
import bpy
from bpy.app.handlers import persistent
from mathutils import Vector

from . import fog


def rain_emitter(scene):
    emitter = scene.rpj_rain_emitter
    if emitter is not None and emitter.name in scene.objects and emitter.particle_systems:
        return emitter
    return None


def rain_is_enabled(emitter):
    return emitter is not None and not (emitter.hide_viewport and emitter.hide_render)


def scene_bounds(context):
    fog_cube = fog.find_fog_cube(context.scene)
    depsgraph = context.evaluated_depsgraph_get()
    corners = []
    for obj in context.visible_objects:
        if obj.type == "MESH" and obj != fog_cube and not obj.get("rpj_rain"):
            evaluated = obj.evaluated_get(depsgraph)
            corners.extend(evaluated.matrix_world @ Vector(corner) for corner in evaluated.bound_box)
    if not corners:
        cursor = context.scene.cursor.location.copy()
        return cursor, cursor

    return (
        Vector(min(corner[axis] for corner in corners) for axis in range(3)),
        Vector(max(corner[axis] for corner in corners) for axis in range(3)),
    )


def create_raindrop(scene):
    mesh = bpy.data.meshes.new("RPJ Raindrop")
    geometry = bmesh.new()
    try:
        bmesh.ops.create_icosphere(geometry, subdivisions=2, radius=1.0)
        geometry.to_mesh(mesh)
    finally:
        geometry.free()
    for face in mesh.polygons:
        face.use_smooth = True

    drop = bpy.data.objects.new("Rain", mesh)
    scene.collection.objects.link(drop)
    drop["rpj_rain"] = True
    decimate = drop.modifiers.new("Decimate", "DECIMATE")
    decimate.ratio = 0.1

    material = bpy.data.materials.new("RPJ Raindrop Glass")
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    glass = tree.nodes.new("ShaderNodeBsdfGlass")
    glass.location = (-300, 0)
    glass.inputs["Roughness"].default_value = 0.06
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(glass.outputs["BSDF"], output.inputs["Surface"])
    mesh.materials.append(material)
    return drop


def hide_raindrop_source(scene, drop):
    # The global viewport restriction also hides particle instances in the 3D Viewport.
    drop.hide_viewport = False
    drop.hide_render = True
    for view_layer in scene.view_layers:
        view_layer.update()
        if drop.name in view_layer.objects:
            drop.hide_set(True, view_layer=view_layer)


def create_rain_emitter(context):
    scene = context.scene
    lower, upper = scene_bounds(context)
    meters_per_unit = scene.unit_settings.scale_length if scene.unit_settings.system != "NONE" else 1.0
    width = max(upper.x - lower.x, 10.0 / meters_per_unit)
    depth = max(upper.y - lower.y, 10.0 / meters_per_unit)
    height = 30.0 / meters_per_unit

    mesh = bpy.data.meshes.new("RPJ Rain Plane")
    mesh.from_pydata(
        [
            (-width / 2, -depth / 2, 0),
            (-width / 2, depth / 2, 0),
            (width / 2, depth / 2, 0),
            (width / 2, -depth / 2, 0),
        ],
        [],
        [(0, 1, 2, 3)],  # Face down so positive normal velocity sends drops toward the ground.
    )
    mesh.update()
    emitter = bpy.data.objects.new("RPJ Rain", mesh)
    scene.collection.objects.link(emitter)
    emitter.location = ((lower.x + upper.x) / 2, (lower.y + upper.y) / 2, upper.z + height)
    emitter["rpj_rain"] = True
    emitter.show_instancer_for_viewport = False
    emitter.show_instancer_for_render = False

    context.view_layer.update()
    with context.temp_override(object=emitter, active_object=emitter):
        if bpy.ops.object.particle_system_add() != {"FINISHED"}:
            bpy.data.objects.remove(emitter, do_unlink=True)
            bpy.data.meshes.remove(mesh)
            return None

    drop = create_raindrop(scene)
    system = emitter.particle_systems[0]
    settings = system.settings
    settings.name = "RPJ Rain"
    settings.type = "EMITTER"
    settings.emit_from = "FACE"
    settings.frame_start = scene.frame_start
    settings.frame_end = scene.frame_end
    system.point_cache.frame_start = scene.frame_start
    system.point_cache.frame_end = scene.frame_end

    area_m2 = width * depth * meters_per_unit**2
    duration = (scene.frame_end - scene.frame_start + 1) * scene.render.fps_base / scene.render.fps
    settings.count = min(100_000, max(1, round(2 * area_m2 * duration)))
    settings.normal_factor = 6.0 / meters_per_unit

    # Keep drops alive until they reach the bottom of the scene.
    distance = emitter.location.z - lower.z + 1.0 / meters_per_unit
    speed = settings.normal_factor
    gravity = max(0.0, -scene.gravity.z) if scene.use_gravity else 0.0
    fall_time = 2 * distance / (speed + math.sqrt(speed**2 + 2 * gravity * distance))
    settings.lifetime = max(1, math.ceil(fall_time / settings.timestep))
    settings.render_type = "OBJECT"
    settings.display_method = "RENDER"
    settings.particle_size = 0.06
    settings.size_random = 1.0
    settings.instance_object = drop
    hide_raindrop_source(scene, drop)
    emitter["rpj_rain_particle_picker"] = True
    return emitter


@persistent
def upgrade_rain_particles(_unused=None):
    for scene in bpy.data.scenes:
        emitter = rain_emitter(scene)
        if emitter is None or emitter.get("rpj_rain_particle_picker"):
            continue

        # Older panels allowed display modes that hide the instanced object.
        settings = emitter.particle_systems[0].settings
        settings.display_method = "RENDER"
        drop = settings.instance_object
        if drop is not None and drop.get("rpj_rain") and drop.name.split(".")[0] == "RPJ Raindrop":
            drop.name = "Rain"
            hide_raindrop_source(scene, drop)
        emitter["rpj_rain_particle_picker"] = True


class RPJ_OT_toggle_rain(bpy.types.Operator):
    bl_idname = "rpj.toggle_rain"
    bl_label = "Toggle Rain"
    bl_description = "Show or hide rain in the viewport and render"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    def execute(self, context):
        scene = context.scene
        emitter = rain_emitter(scene)
        if emitter is None:
            emitter = create_rain_emitter(context)
            if emitter is None:
                self.report({"ERROR"}, "Could not add a particle system to the rain plane")
                return {"CANCELLED"}
            scene.rpj_rain_emitter = emitter
            scene.render.use_motion_blur = True
            scene.render.motion_blur_shutter = 0.2
            scene.eevee.motion_blur_steps = 10
        else:
            hide_rain = rain_is_enabled(emitter)
            emitter.hide_viewport = hide_rain
            emitter.hide_render = hide_rain
            drop = emitter.particle_systems[0].settings.instance_object
            if not hide_rain and drop is not None and drop.get("rpj_rain") and drop.hide_viewport:
                hide_raindrop_source(scene, drop)
        return {"FINISHED"}


def register():
    bpy.types.Scene.rpj_rain_emitter = bpy.props.PointerProperty(type=bpy.types.Object)
    bpy.app.handlers.load_post.append(upgrade_rain_particles)
    bpy.app.timers.register(upgrade_rain_particles)


def unregister():
    if bpy.app.timers.is_registered(upgrade_rain_particles):
        bpy.app.timers.unregister(upgrade_rain_particles)
    bpy.app.handlers.load_post.remove(upgrade_rain_particles)
    del bpy.types.Scene.rpj_rain_emitter
