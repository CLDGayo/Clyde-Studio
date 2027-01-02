"""Verify local lighting packs, export private settings and apply a Step 11 finish."""
import argparse
import hashlib
import json
import math
import re
import zipfile
from pathlib import Path

PACK = Path(__file__).resolve().parents[1] / "assets/shader-packs/seus-ptgi-hrr-3"
ZIP = PACK / "SEUS PTGI HRR 3.zip"
DIGEST = "6bd4ee3489de276095022f9662d48fdd99318019079d3ee945eff0a9ab6f7d87"
V2 = "kreelux-minecraft-hrr3-x64-v2"
V3 = "kreelux-minecraft-hrr3-sp2-x64-v3"
LEGACY_V3_DIGEST = "1b56f46bd638caf6d139b8db9a1578389cc2fafd3f6d0e9f04a031dc8ba43161"
PROFILE_DIGESTS = {
    "kreelux-minecraft-hrr3-x64-v1": "c888b9cb51ffc05692c42649dc16303ad0f17d0c6ac2125155937f0fef3ad691",
    V2: "c1dca3a5e030e23dd128c4140f30b992532452c3485dc49853d3b1d27e76ecee",
    V3: "918e21a84d72d909986bf481242d56784d106eae177ce3c2c65dd945b992d1d5",
}
KEYS = (
    "TEXTURE_RESOLUTION", "SUNLIGHT_BRIGHTNESS", "CANDLELIGHT_COLOR_TEMPERATURE",
    "TORCHLIGHT_COLOR_TEMPERATURE", "GI_LIGHT_BLOCK_INTENSITY", "GI_LIGHT_TORCH_INTENSITY",
    "EXPOSURE", "GAMMA", "SATURATION", "WATER_FOG_DENSITY", "BLOOM_AMOUNT",
    "WATER_PARALLAX", "CUMULUS_CLOUDS", "CIRRUS_CLOUDS", "CLOUDS_BLOCKY",
    "GODRAYS", "FULL_RT_REFLECTIONS", "GI_LEAF_TRANSPARENCY", "RAIN_SPLASH_EFFECT",
)


def lamp_rgb(kelvin):
    """Approximate blackbody chromaticity in linear sRGB for the two pack temperatures."""
    k = kelvin
    if not 2222 <= k <= 4000:
        raise ValueError("Unexpected temperature for this pack")
    x = -266123900 / k**3 - 234358 / k**2 + 877.6956 / k + .17991
    y = -.9549476 * x**3 - 1.37418593 * x**2 + 2.09137015 * x - .16748867
    a, b = x / y, (1 - x - y) / y
    rgb = (3.2406*a - 1.5372 - .4986*b, -.9689*a + 1.8758 + .0415*b,
           .0557*a - .2040 + 1.057*b)
    return [round(max(0, v) / max(rgb), 6) for v in rgb]


def read_pack(path=ZIP):
    """Read known defaults without extracting, executing or bundling shader source."""
    if hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Unexpected shader pack. Recover the verified HRR 3 archive.")
    values = {}
    with zipfile.ZipFile(path) as archive:
        if archive.testzip():
            raise ValueError("Archive integrity failure")
        for name in archive.namelist():
            if not name.endswith((".fsh", ".vsh", ".gsh", ".inc")):
                continue
            for line in archive.read(name).decode("latin1").splitlines():
                match = re.match(r"^\s*(//\s*)?#define\s+(\w+)\b(.*)", line)
                if not match or match[2] not in KEYS:
                    continue
                key = match[2]
                raw, _, notes = match[3].partition("//")
                if key in values:
                    raise ValueError(f"Ambiguous default for {key}")
                if key == "TEXTURE_RESOLUTION" and not re.search(r"\b64\b", notes):
                    raise ValueError("64 px tile size not supported")
                values[key] = False if match[1] else float(raw) if raw.strip() else True
    if set(values) != set(KEYS):
        raise ValueError(f"Missing options {set(KEYS) - values.keys()}")
    colors = {role: lamp_rgb(values[role.upper() + "LIGHT_COLOR_TEMPERATURE"])
              for role in ("torch", "candle")}
    # The soul source is cyan. The berry hue is normalized so the shot controls intensity.
    colors.update(soul=[0.0, 0.9, 1.0], berry=[1.0, 0.30, 0.01])
    return {
        "id": V2, "sha256": DIGEST, "native": False,
        "packDefaults": values, "tilePixels": 64,
        "lampLinear": colors,
    }


def verify(version="v3"):
    """Check the source against the private preset and native x64 override."""
    actual = read_pack()
    if json.loads((PACK / "profile.json").read_text()) != actual:
        raise ValueError("Minecraft settings differ from the inspected source")
    if (PACK / (ZIP.name + ".txt")).read_text().strip() != "TEXTURE_RESOLUTION=64":
        raise ValueError("Incorrect x64 override")
    if version == "v3":
        # Load relative to this script even if a host imported it via a file spec.
        from importlib.util import module_from_spec, spec_from_file_location
        spec = spec_from_file_location("minecraft_sp2", Path(__file__).with_name("minecraft_sp2.py"))
        sp2 = module_from_spec(spec)
        spec.loader.exec_module(sp2)
        actual = sp2.combine(actual)
    elif version != "v2":
        raise ValueError("Choose v2 or v3")
    _check_settings(actual, allow_legacy=False)
    return actual


def _check_settings(profile, *, allow_legacy=True):
    canonical = json.dumps(profile, sort_keys=True, allow_nan=False).encode()
    digest = hashlib.sha256(canonical).hexdigest()
    if allow_legacy and profile.get("id") == V3 and digest == LEGACY_V3_DIGEST:
        return
    if digest != PROFILE_DIGESTS.get(profile.get("id")):
        raise ValueError("Expected a verified Minecraft x64 profile")


def _bloom(scene, amount, *, sky_lens=False):
    """Only add a glow to a fresh picture. Leave every existing compositor graph intact."""
    if scene.compositing_node_group is not None or amount <= 0:
        return False
    import bpy

    tree = bpy.data.node_groups.new("Kreelux block lights", "CompositorNodeTree")
    tree.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    source = tree.nodes.new("CompositorNodeRLayers")
    glare = tree.nodes.new("CompositorNodeGlare")
    glare.inputs["Type"].default_value = "Fog Glow"
    glare.inputs["Strength"].default_value = 0.18 * amount
    output = tree.nodes.new("NodeGroupOutput")
    tree.links.new(source.outputs["Image"], glare.inputs["Image"])
    last = glare
    if sky_lens:
        # Blender's Ghosts uses all bright pixels. Keep it opt-in for outdoor shots.
        lens = tree.nodes.new("CompositorNodeGlare")
        lens.inputs["Type"].default_value = "Ghosts"
        lens.inputs["Threshold"].default_value = 2.5
        lens.inputs["Strength"].default_value = .08 * amount
        lens.inputs["Iterations"].default_value = 2
        lens.inputs["Color Modulation"].default_value = .12
        lens.location.x = 260
        tree.links.new(glare.outputs["Image"], lens.inputs["Image"])
        last = lens
    source.location.x = -260
    output.location.x = last.location.x + 260
    tree.links.new(last.outputs["Image"], output.inputs["Image"])
    scene.compositing_node_group = tree
    scene.render.use_compositing = True
    return True


def _emission(obj, index, color, strength):
    """Only affect a dedicated emitter slot with plain, unanimated emission inputs."""
    slot = obj.material_slots[index]
    mat = slot.material
    node = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    if (mat.animation_data or mat.node_tree.animation_data or node.inputs["Emission Color"].is_linked
            or node.inputs["Emission Strength"].is_linked):
        return False
    if slot.link != "OBJECT" or mat.users > 1 or not mat.get("kreelux_emitter"):
        mat = mat.copy()
        slot.link = "OBJECT"
        slot.material = mat
        mat["kreelux_emitter"] = True
    shader = mat.node_tree.nodes[node.name]
    shader.inputs["Emission Color"].default_value = (*color, 1.0)
    shader.inputs["Emission Strength"].default_value = strength
    return True


def finish(scene, profile, *, lamps=(), water_slots=(), emitter_slots=(), bloom=True,
           biome="plains", sky_lens=False):
    """Apply to explicit imported, static light colors and water slots before configure_scene.

    lamps holds (object, role). Order by priority. The first three non-berry v2/v3 lamps
    can cast shadows in addition to the key. Pass separate emitter_slots as
    (object, slot index, role, strength) and water_slots as (object, slot index).
    Neither lights nor their transforms, intensities or animation are created here.
    sky_lens=True enables native Ghosts after Fog Glow on fresh outdoor v3 scenes.
    Its threshold applies to every bright pixel. Inspect the final shot for false flares.
    """
    _check_settings(profile)
    modern = profile["id"] in (V2, V3)
    combined = profile["id"] == V3
    if combined and biome not in profile["environment"]["biomes"]:
        raise ValueError("Unknown Actions & Stuff biome")
    if type(sky_lens) is not bool:
        raise ValueError("sky_lens must be a boolean")
    if sky_lens:
        if not combined or "celestial" not in profile["environment"] or not bloom:
            raise ValueError("Sky lens requires v3 celestial settings with bloom enabled")
        if biome.endswith("_caves") or biome in {
                "deep_dark", "hell", "warped_forest", "crimson_forest",
                "soulsand_valley", "basalt_deltas", "the_end"}:
            raise ValueError("Sky lens requires a visible outdoor sky")
    preserved = []
    lamps, water_slots, emitter_slots = list(lamps), list(water_slots), list(emitter_slots)
    if emitter_slots and not modern:
        raise ValueError("Emitter slots require v2 or v3 lighting")
    if modern and len({obj.name for obj, _ in lamps}) != len(lamps):
        raise ValueError("Pass each lamp once")
    for obj, role in lamps:
        if (obj.type != "LIGHT" or role not in profile["lampLinear"]
                or obj.data.type not in ("POINT", "SPOT")):
            raise ValueError(f"Expected a point or spot lamp on {obj.name}")
        if modern and scene.objects.get(obj.name) != obj:
            raise ValueError(f"Light {obj.name} is not in {scene.name}")
    for obj, index, role, strength in emitter_slots:
        if role not in profile["lampLinear"] or not math.isfinite(strength) or strength < 0:
            raise ValueError(f"Invalid emission for {obj.name}[{index}]")
    emitters = {(obj.name, index) for obj, index, _, _ in emitter_slots}
    slots = water_slots + [(obj, index) for obj, index, _, _ in emitter_slots]
    if modern and len({(obj.name, index) for obj, index in slots}) != len(slots):
        raise ValueError("Pass each material slot once")
    for obj, index in slots:
        if modern and scene.objects.get(obj.name) != obj:
            raise ValueError(f"Object {obj.name} is not in {scene.name}")
        if modern and not 0 <= index < len(obj.material_slots):
            raise ValueError(f"Invalid material slot on {obj.name}[{index}]")
        mat = obj.material_slots[index].material
        nodes = mat.node_tree.nodes if mat and mat.node_tree else ()
        count = sum(n.type == "BSDF_PRINCIPLED" for n in nodes)
        if not count or ((obj.name, index) in emitters and count != 1):
            raise ValueError(f"Expected Principled material on {obj.name}[{index}]")
    for obj, role in lamps:
        if obj.data.animation_data:
            # glTF carries the authored color. Keep energy flicker, drivers and color cues intact.
            preserved.append(obj.name)
            continue
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        if combined and role == "torch" and "lantern" in obj.name.lower():
            role = "lantern"
        obj.data.color = profile["lampLinear"][role]
    for obj, index in water_slots:
        slot = obj.material_slots[index]
        mat = slot.material
        if slot.link != "OBJECT" or mat.users > 1 or not mat.get("kreelux_water"):
            mat = mat.copy()
            slot.link = "OBJECT"
            slot.material = mat
        mat["kreelux_water"] = True
        for node in mat.node_tree.nodes:
            if node.type != "BSDF_PRINCIPLED":
                continue
            for key, value in (("IOR", 1.333), ("Roughness", .085 if combined else .115)):
                if not node.inputs[key].is_linked:
                    node.inputs[key].default_value = value
            if combined and not node.inputs["Base Color"].is_linked:
                surface = profile["environment"]["biomes"][biome]["surface"]
                rgb = [int(surface[i:i+2], 16) / 255 for i in (1, 3, 5)]
                linear = [c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4 for c in rgb]
                node.inputs["Base Color"].default_value = (*linear, 1.0)
    scene["kreelux_minecraft_look"] = profile["id"]
    report = {"profile": profile["id"], "lamps": len(lamps) - len(preserved),
              "preserved": preserved, "water": len(water_slots)}
    if combined:
        scene["kreelux_sp2_biome"] = biome
        report.update(biome=biome, environment=profile["environment"]["biomes"][biome])
    if modern:
        shadows = [obj.name for obj, role in lamps if role != "berry"][:3]
        scene["kreelux_practicals"] = shadows
        skipped = [f"{obj.name}[{index}]" for obj, index, role, strength in emitter_slots
                   if not _emission(obj, index, profile["lampLinear"][role], strength)]
        added = bloom and _bloom(scene, profile["packDefaults"]["BLOOM_AMOUNT"], sky_lens=sky_lens)
        report.update(practicals=shadows, preserved_emitters=skipped,
                      emitters=len(emitter_slots) - len(skipped),
                      bloom_added=added, sky_lens_added=added and sky_lens)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, help="Write settings to a new episode JSON")
    parser.add_argument("--version", choices=("v2", "v3"), default="v3")
    args = parser.parse_args()
    settings = verify(args.version)
    if args.export:
        if args.export.exists():
            if json.loads(args.export.read_text()) != settings:
                raise SystemExit("Keep the existing settings, choose a new revision path")
        else:
            with args.export.open("x") as out:
                json.dump(settings, out, indent=2)
                out.write("\n")
    print(settings["id"], "verified", settings["sha256"], "tile", settings["tilePixels"])
