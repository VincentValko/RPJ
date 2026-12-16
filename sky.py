from math import cos, pi, radians, sin

import bpy
from bpy.props import BoolProperty, FloatProperty, PointerProperty


def create_world():
    world = bpy.data.worlds.new("RPJ Sky")
    if world.node_tree is None:
        world.use_nodes = True
    world.sun_threshold = 0  # The separate Sun provides the directional light.
    tree = world.node_tree
    tree.nodes.clear()

    def node(kind, name, x, y):
        n = tree.nodes.new(kind)
        n.name = n.label = name
        n.location = (x, y)
        return n

    atmosphere = node("ShaderNodeTexSky", "Atmosphere", -880, 550)
    models = atmosphere.bl_rna.properties["sky_type"].enum_items
    atmosphere.sky_type = "MULTIPLE_SCATTERING" if "MULTIPLE_SCATTERING" in models else "NISHITA"
    atmosphere.sun_disc = False

    # Eevee needs a visible disc drawn into the sky in the Sun's direction.
    coords = node("ShaderNodeTexCoord", "World Direction", -1150, 0)
    distance = node("ShaderNodeVectorMath", "Sun Direction", -880, 0)
    distance.operation = "DISTANCE"
    disc = node("ShaderNodeMath", "Sun Disc", -660, 0)
    disc.operation = "LESS_THAN"
    add = node("ShaderNodeMixRGB", "Add Disc", -440, 470)
    add.blend_type = "ADD"
    link = tree.links.new
    link(coords.outputs["Generated"], distance.inputs[0])
    link(distance.outputs["Value"], disc.inputs[0])
    link(disc.outputs[0], add.inputs[0])
    link(atmosphere.outputs[0], add.inputs[1])

    day = node("ShaderNodeBackground", "Day", -160, 470)
    link(add.outputs[0], day.inputs["Color"])

    height = node("ShaderNodeSeparateXYZ", "Height", -880, -290)
    gradient = node("ShaderNodeValToRGB", "Night Gradient", -570, -290)
    horizon, zenith = gradient.color_ramp.elements
    horizon.color = (0.037, 0.074, 0.16, 1)
    zenith.position = 0.39
    zenith.color = (0.002, 0.005, 0.024, 1)
    night = node("ShaderNodeBackground", "Night", -160, -290)
    link(coords.outputs["Generated"], height.inputs[0])
    link(height.outputs["Z"], gradient.inputs[0])
    link(gradient.outputs[0], night.inputs["Color"])

    blend = node("ShaderNodeMixShader", "Day/Night", 80, 250)
    output = node("ShaderNodeOutputWorld", "World Output", 320, 250)
    link(day.outputs[0], blend.inputs[1])
    link(night.outputs[0], blend.inputs[2])
    link(blend.outputs[0], output.inputs["Surface"])
    return world


class RPJ_PG_sky(bpy.types.PropertyGroup):
    world: PointerProperty(type=bpy.types.World)
    previous_world: PointerProperty(type=bpy.types.World)
    sun: PointerProperty(type=bpy.types.Object)

    def is_enabled(self, scene):
        if self.world and scene.world == self.world:
            return True
        # A manually switched World can leave the RPJ Sun illuminating the scene.
        return (self.sun is not None and self.sun.name in scene.objects
                and not (self.sun.hide_viewport and self.sun.hide_render))

    def update_sky(self, context):
        if not self.world or not self.sun:
            return

        nodes = self.world.node_tree.nodes
        elevation, rotation = self.elevation, self.rotation
        nodes["Atmosphere"].sun_elevation = elevation
        nodes["Atmosphere"].sun_rotation = rotation
        self.sun.rotation_euler = (elevation - pi / 2, 0, -rotation)
        # Fade direct sunlight over the last degree above the horizon.
        sunlight = max(0, min(1, elevation / radians(1)))
        self.sun.data.energy = self.sun_strength * (1 - self.blend) * sunlight
        self.sun.data.angle = self.angle

        # At zero rotation the sky's Sun lies towards +Y.
        nodes["Sun Direction"].inputs[1].default_value = (
            sin(rotation) * cos(elevation), cos(rotation) * cos(elevation), sin(elevation)
        )
        nodes["Sun Disc"].inputs[1].default_value = 2 * sin(self.angle / 4) if self.disc else 0
        # Estimate the visible fraction as the disc crosses the horizon.
        visible = max(0, min(1, 0.5 + elevation / self.angle)) if self.angle else 0
        nodes["Add Disc"].inputs[2].default_value = (95 * visible, 64 * visible, 28 * visible, 1)
        nodes["Day/Night"].inputs[0].default_value = self.blend
        nodes["Day"].inputs["Strength"].default_value = 0.11 * self.sky_strength
        nodes["Night"].inputs["Strength"].default_value = 0.75 * self.night_brightness

    elevation: FloatProperty(name="Sun Elevation", subtype="ANGLE", min=-pi / 2, max=pi / 2,
                             default=radians(35), update=update_sky)
    rotation: FloatProperty(name="Sun Rotation", subtype="ANGLE", min=-2 * pi, max=2 * pi,
                            update=update_sky)
    sun_strength: FloatProperty(name="Sun Strength", min=0, soft_max=10, default=3, update=update_sky)
    sky_strength: FloatProperty(name="Sky Strength", min=0, soft_max=5, default=1, update=update_sky)
    blend: FloatProperty(name="Day/Night Blend", min=0, max=1, update=update_sky,
                         description="Fade the sky and direct sunlight from day (0) to night (1)")
    night_brightness: FloatProperty(name="Night Brightness", min=0, soft_max=5,
                                    default=1, update=update_sky)
    angle: FloatProperty(name="Sun Angle", subtype="ANGLE", min=0, max=pi,
                         soft_max=radians(10), default=radians(0.53), update=update_sky,
                         description="Apparent diameter of the Sun, also controls shadow softness")
    disc: BoolProperty(name="Show Sun Disc", default=True, update=update_sky)


class RPJ_OT_toggle_sky(bpy.types.Operator):
    bl_idname = "rpj.toggle_sky"
    bl_label = "Toggle Sky"
    bl_description = "Switch between the RPJ sky and the previous World"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        sky = scene.rpj_sky
        if sky.is_enabled(scene):
            if scene.world == sky.world:
                scene.world = sky.previous_world
            sky.previous_world = None
            if sky.sun and sky.sun.name in scene.objects:
                sky.sun.hide_viewport = sky.sun.hide_render = True
            return {"FINISHED"}

        if not sky.world:
            sky.world = create_world()
        if not sky.sun or sky.sun.name not in scene.objects:
            light = bpy.data.lights.new("RPJ Sun", "SUN")
            sky.sun = bpy.data.objects.new("RPJ Sun", light)
            scene.collection.objects.link(sky.sun)

        sky.previous_world = scene.world
        scene.world = sky.world
        sky.sun.hide_viewport = sky.sun.hide_render = False
        sky.update_sky(context)
        return {"FINISHED"}


def register():
    bpy.types.Scene.rpj_sky = PointerProperty(type=RPJ_PG_sky)


def unregister():
    del bpy.types.Scene.rpj_sky
