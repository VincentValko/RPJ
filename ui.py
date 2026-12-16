import bpy

from . import fog, rain


class RPJSidebarPanel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "RPJ"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        # The panels are empty until their feature controls are added.
        pass


class RPJ_PT_fog(RPJSidebarPanel, bpy.types.Panel):
    bl_label = "Fog"
    bl_order = 0

    def draw(self, context):
        cube = fog.find_fog_cube(context.scene)
        checkbox = "CHECKBOX_HLT" if fog.fog_is_enabled(cube) else "CHECKBOX_DEHLT"
        self.layout.operator("rpj.toggle_fog", text="Effect on / off toggle", icon=checkbox, emboss=False)

        scatter = fog.fog_scatter(cube)
        if scatter is not None:
            density = scatter.inputs["Density"]
            compensated = fog.has_compensation(cube, fog.density_driver(density))
            self.layout.operator(
                "rpj.toggle_fog_compensation",
                icon="CHECKBOX_HLT" if compensated else "CHECKBOX_DEHLT",
                emboss=False,
            )
            column = self.layout.column(align=True)
            if compensated:
                column.prop(cube, fog.BASE_DENSITY_PATH, text="Density")
            else:
                column.prop(density, "default_value", text="Density")
            column.prop(scatter.inputs["Anisotropy"], "default_value", text="Anisotropy", slider=True)


class RPJ_PT_rain(RPJSidebarPanel, bpy.types.Panel):
    bl_label = "Rain"
    bl_order = 1

    def draw(self, context):
        emitter = rain.rain_emitter(context.scene)
        checkbox = "CHECKBOX_HLT" if rain.rain_is_enabled(emitter) else "CHECKBOX_DEHLT"
        self.layout.operator("rpj.toggle_rain", text="Effect on / off toggle", icon=checkbox, emboss=False)

        if emitter is not None:
            settings = emitter.particle_systems[0].settings
            column = self.layout.column(align=True)
            column.prop(settings, "count", text="Particle Count")
            column.prop(settings, "particle_size", text="Drop Scale")
            column.prop(settings, "instance_object", text="Rain Particle")


class RPJ_PT_clouds(RPJSidebarPanel, bpy.types.Panel):
    bl_label = "Clouds"
    bl_order = 2


class RPJ_PT_lightning(RPJSidebarPanel, bpy.types.Panel):
    bl_label = "Lightning"
    bl_order = 3


class RPJ_PT_lighting(RPJSidebarPanel, bpy.types.Panel):
    bl_label = "Sky"
    bl_order = 4

    def draw(self, context):
        sky = context.scene.rpj_sky
        enabled = sky.is_enabled(context.scene)
        checkbox = "CHECKBOX_HLT" if enabled else "CHECKBOX_DEHLT"
        self.layout.operator("rpj.toggle_sky", text="Effect on / off toggle", icon=checkbox, emboss=False)
        if not sky.world or not sky.sun:
            return

        column = self.layout.column(align=True)
        column.prop(sky, "elevation", slider=True)
        column.prop(sky, "rotation", slider=True)
        column.prop(sky, "sun_strength")
        column.prop(sky.sun.data, "color", text="Sun Color")
        column.prop(sky, "sky_strength")
        column.prop(sky, "blend", slider=True)

        header, body = self.layout.panel("RPJ_sky_advanced", default_closed=True)
        header.label(text="Advanced Settings")
        if body:
            body.prop(sky, "night_brightness")
            body.prop(sky, "angle")
            body.prop(sky, "disc")
            atmosphere = sky.world.node_tree.nodes.get("Atmosphere")
            if atmosphere:
                aerosols = "aerosol_density" if hasattr(atmosphere, "aerosol_density") else "dust_density"
                column = body.column(align=True)
                column.prop(atmosphere, "air_density", text="Air Density")
                column.prop(atmosphere, aerosols, text="Aerosols")
                column.prop(atmosphere, "ozone_density", text="Ozone")
