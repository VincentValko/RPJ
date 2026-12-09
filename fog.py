import bpy


FOG_NAME = "RPJ Fog"


def fog_scatter(cube):
    if not cube.material_slots:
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

    # Recognize cubes created before the scene stored a reference to them.
    for cube in scene.objects:
        base_name, _, suffix = cube.name.rpartition(".")
        if cube.name == FOG_NAME or (base_name == FOG_NAME and suffix.isdecimal()):
            if cube.type == "MESH" and fog_scatter(cube) is not None:
                return cube
    return None


def fog_is_enabled(cube):
    return cube is not None and not (cube.hide_viewport and cube.hide_render)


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
            hide_fog = fog_is_enabled(cube)
            cube.hide_viewport = hide_fog
            cube.hide_render = hide_fog
        scene.rpj_fog_cube = cube
        return {"FINISHED"}


def register():
    bpy.types.Scene.rpj_fog_cube = bpy.props.PointerProperty(type=bpy.types.Object)


def unregister():
    del bpy.types.Scene.rpj_fog_cube
