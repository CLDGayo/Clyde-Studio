"""Identify transparent, emission-only sun cards in evaluated scene geometry."""

SUN_RAY_TAG = 'kreelux_sun_ray'


def is_additive_sun_card(obj):
    if obj.type != 'MESH' or obj.get(SUN_RAY_TAG) is not True or not len(obj.data.polygons):
        return False
    slots = obj.material_slots
    indices = {face.material_index for face in obj.data.polygons}
    return all(index < len(slots) and _is_additive_material(slots[index].material) for index in indices)


def _is_additive_material(material):
    if material is None or material.node_tree is None:
        return False
    output = material.node_tree.get_output_node('EEVEE')
    if output is None or output.inputs['Volume'].is_linked or output.inputs['Displacement'].is_linked:
        return False
    links = output.inputs['Surface'].links
    if len(links) != 1 or links[0].from_node.type != 'ADD_SHADER':
        return False
    source = links[0].from_node
    shader_links = [link for socket in source.inputs for link in socket.links]
    if sorted(link.from_node.type for link in shader_links) != ['BSDF_TRANSPARENT', 'EMISSION']:
        return False
    clear = next(link.from_node.inputs['Color'] for link in shader_links
                 if link.from_node.type == 'BSDF_TRANSPARENT')
    return not clear.is_linked and all(value >= .999 for value in clear.default_value[:3])


def is_clear_glass(obj, scene):
    """Every face shows what is behind it: Principled alpha <= 0.1, or transmission >= 0.9 that
    EEVEE actually refracts (scene ray tracing and the material's raytraced refraction both on).
    Without ray tracing, EEVEE transmission shows only the world probe, so the pane reads as opaque."""
    if obj.type != 'MESH' or not len(obj.data.polygons):
        return False
    slots = obj.material_slots
    indices = {face.material_index for face in obj.data.polygons}
    return all(index < len(slots) and _is_clear_material(slots[index].material, scene.eevee.use_raytracing)
               for index in indices)


def _is_clear_material(material, raytracing):
    if material is None or material.node_tree is None:
        return False
    output = material.node_tree.get_output_node('EEVEE')
    links = output.inputs['Surface'].links if output is not None else ()
    if len(links) != 1 or links[0].from_node.type != 'BSDF_PRINCIPLED':
        return False
    inputs = links[0].from_node.inputs
    # ponytail: textured transmission or alpha counts as opaque.
    transmission, alpha = inputs['Transmission Weight'], inputs['Alpha']
    refracts = raytracing and material.use_raytrace_refraction
    return ((refracts and not transmission.is_linked and transmission.default_value >= 0.9)
            or (not alpha.is_linked and alpha.default_value <= 0.1))
