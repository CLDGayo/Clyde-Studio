"""Step 11 only. Add metre-scaled relief to named non-character materials on a fresh import."""
PROFILES = {
    "TidalSand": (83, .38, .009, .65),
    "Stone": (7, .49, .066, .85),
    "Shingle": (54, .29, .009, .72),
    "SeaGlass": (2.7, .23, .075, .17),
    "TidalPools": (6, .125, .016, .15),
    "BreakerFace": (4, .29, .078, .21),
    "Whitewater": (19, .3, .04, .46),
    "Spindrift": (14, .53, .08, .4),
}


def apply_relief(objects, profiles=None):
    """Copy each named material before connecting bump. Never modify a shared cast shader."""
    recipes = profiles if profiles is not None else PROFILES
    changed = []
    for obj in objects:
        if obj.type != "MESH":
            continue
        for slot in obj.material_slots:
            original = slot.material
            if not original or original.name not in recipes or not original.node_tree:
                continue
            shader = next((n for n in original.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if shader is None or shader.inputs["Normal"].is_linked:
                continue
            scale, strength, distance, roughness = recipes[original.name]
            mat = original.copy()
            slot.link = 'OBJECT'
            slot.material = mat
            tree = mat.node_tree
            bsdf = tree.nodes[shader.name]
            if not bsdf.inputs["Roughness"].is_linked:
                bsdf.inputs["Roughness"].default_value = roughness
            coords = tree.nodes.new("ShaderNodeTexCoord")
            noise = tree.nodes.new("ShaderNodeTexNoise")
            bump = tree.nodes.new("ShaderNodeBump")
            coords.location = (-1090, -620)
            noise.location = (-855, -620)
            bump.location = (-580, -620)
            noise.inputs["Scale"].default_value = scale
            noise.inputs["Detail"].default_value = 5
            bump.inputs["Strength"].default_value = strength
            bump.inputs["Distance"].default_value = distance
            tree.links.new(coords.outputs["Object"], noise.inputs["Vector"])
            tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
            tree.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
            if original.name in ("SeaGlass", "TidalPools"):
                mat["kreelux_water"] = True
                bsdf.inputs["IOR"].default_value = 1.333
            changed.append((obj.name, original.name, mat.name))
    return changed
