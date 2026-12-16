import bpy


FOG_NAME = "RPJ Fog"
BASE_DENSITY = "rpj_fog_density"
BASE_DENSITY_PATH = f'["{BASE_DENSITY}"]'


def fog_scatter(cube):
    if cube is None or not cube.material_slots:
        return None

    material = cube.material_slots[0].material
    if material is None or material.node_tree is None:
        return None

    return next(
        (node for node in material.node_tree.nodes if node.type == "VOLUME_SCATTER"),
        None,
    )


def find_fog_cube(scene):
    cube = scene.rpj_fog_cube
    if cube is not None and cube.name in scene.objects:
        return cube

    return None


def fog_is_enabled(cube):
    return cube is not None and not (cube.hide_viewport and cube.hide_render)


def density_driver(density):
    animation = density.id_data.animation_data
    if animation is not None:
        return animation.drivers.find(density.path_from_id("default_value"))
    return None


def has_compensation(cube, curve):
    if curve is None or BASE_DENSITY not in cube:
        return False
    return any(
        variable.name == "base"
        and variable.targets[0].id == cube
        and variable.targets[0].data_path == BASE_DENSITY_PATH
        for variable in curve.driver.variables
    )


def enable_compensation(cube, density):
    # Keep the slider value separate from the density Blender calculates.
    cube[BASE_DENSITY] = density.default_value
    cube.id_properties_ui(BASE_DENSITY).update(
        min=0.0, soft_max=1.0, precision=4,
        description="Fog density for a cube 2 Blender units wide",
    )
    cube.update_tag()
    driver = density.driver_add("default_value").driver
    driver.type = "SCRIPTED"
    for name, path in (
        ("base", BASE_DENSITY_PATH),
        ("dx", "dimensions[0]"),
        ("dy", "dimensions[1]"),
        ("dz", "dimensions[2]"),
    ):
        variable = driver.variables.new()
        variable.name = name
        variable.type = "SINGLE_PROP"
        variable.targets[0].id = cube
        variable.targets[0].data_path = path

    # Blender's default cube is 2 units wide. Dimensions survive Apply Scale.
    driver.expression = "base * 2 / max(dx, dy, dz, 0.0001)"


class RPJ_OT_toggle_fog_compensation(bpy.types.Operator):
    bl_idname = "rpj.toggle_fog_compensation"
    bl_label = "Auto Density Compensation"
    bl_description = "Adjust fog density using the longest side of the fog cube"
    bl_options = {"UNDO"}

    def execute(self, context):
        cube = find_fog_cube(context.scene)
        scatter = fog_scatter(cube)
        if scatter is None:
            return {"CANCELLED"}

        density = scatter.inputs["Density"]
        curve = density_driver(density)
        if has_compensation(cube, curve):
            density.driver_remove("default_value")
            density.default_value = cube[BASE_DENSITY]
        elif density.is_linked or curve is not None:
            self.report({"WARNING"}, "Fog density already has a link or driver")
            return {"CANCELLED"}
        else:
            enable_compensation(cube, density)
        return {"FINISHED"}


def create_fog_cube(context):
    bpy.ops.mesh.primitive_cube_add(location=context.scene.cursor.location)
    cube = context.active_object
    cube.name = FOG_NAME
    cube.display_type = "WIRE"

    material = bpy.data.materials.new(FOG_NAME)
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()

    scatter = tree.nodes.new("ShaderNodeVolumeScatter")
    scatter.location = (-300, 0)
    scatter.inputs["Density"].default_value = 0.05
    scatter.inputs["Anisotropy"].default_value = -0.8

    output = tree.nodes.new("ShaderNodeOutputMaterial")
    output.location = (0, 0)
    tree.links.new(scatter.outputs["Volume"], output.inputs["Volume"])
    cube.data.materials.append(material)
    return cube


class RPJ_OT_toggle_fog(bpy.types.Operator):
    bl_idname = "rpj.toggle_fog"
    bl_label = "Toggle Fog"
    bl_description = "Show or hide fog in the viewport and render"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and bpy.ops.mesh.primitive_cube_add.poll()

    def execute(self, context):
        scene = context.scene
        cube = find_fog_cube(scene)
        if cube is None:
            cube = create_fog_cube(context)
        else:
            cube.hide_viewport = cube.hide_render = fog_is_enabled(cube)
        scene.rpj_fog_cube = cube
        return {"FINISHED"}


def register():
    bpy.types.Scene.rpj_fog_cube = bpy.props.PointerProperty(type=bpy.types.Object)


def unregister():
    del bpy.types.Scene.rpj_fog_cube
