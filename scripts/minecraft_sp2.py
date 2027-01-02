"""Extract lighting parameters from the local, verified Actions & Stuff Full Experience."""
import base64
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import zipfile

SOURCE = (Path(__file__).resolve().parents[1] / "assets/actions-and-stuff/1.13-full"
          / "original/Actions Stuff 1.13 (resources).mcpack")
SHA = "dc20b2e8a57680a1057278df45912b0a7c29cc8c0884be089a592f53a9987edd"
VERSION = "kreelux-minecraft-hrr3-sp2-x64-v3"
PREFIX = "subpacks/SP2/"


def _linear(hex_color):
    def channel(pair):
        value = int(pair, 16) / 255
        return value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4
    return [channel(hex_color[i:i+2]) for i in (1, 3, 5)]


def _pixels(archive, name, width, height):
    """Return top-to-bottom RGBA8 texels, with no atlas resampling or color correction."""
    data = archive.read(PREFIX + "textures/" + name + ".png")
    if len(data) < 24 or struct.unpack_from(">II", data, 16) != (width, height):
        raise ValueError(f"Unexpected dimensions for {name}")
    pixels = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-protocol_whitelist", "pipe", "-f", "image2pipe",
         "-c:v", "png", "-i", "pipe:0", "-frames:v", "1", "-pix_fmt", "rgba",
         "-f", "rawvideo", "pipe:1"], input=data, timeout=15)
    if len(pixels) != width * height * 4:
        raise ValueError(f"Incomplete texture for {name}")
    return pixels


def _atlas(archive):
    # A fixed, private 32-frame intensity strip. Keep the original timing and pixels.
    mono = _pixels(archive, "caustic/caustics", 64, 2048)[::4]
    if len(mono) != 64 * 2048 or max(mono) != 17:
        raise ValueError("Unexpected caustic atlas")
    return base64.b64encode(bytes(v * 15 for v in mono)).decode("ascii")


def _settings(archive):
    def get(relative):
        row = json.loads(archive.read(PREFIX + relative))
        key, = (k for k in row if k.startswith("minecraft:"))
        return row[key]

    def table(folder):
        entries = {}
        for path in sorted(archive.namelist()):
            if path.startswith(PREFIX + folder + "/") and path.endswith(".json"):
                entry = get(path[len(PREFIX):])
                key = entry.pop("description")["identifier"]
                if key in entries:
                    raise ValueError("Duplicate SP2 identifier " + key)
                entries[key] = entry
        return entries

    defaults = {"lighting": "lighting/global", "atmosphere": "atmospherics/atmospherics",
                "grading": "color_grading/color_grading", "water": "water/water"}
    fallback = {key: get(path + ".json")["description"]["identifier"]
                for key, path in defaults.items()}
    data = {key: table(path.split("/")[0]) for key, path in defaults.items()}
    data["fog"] = table("fogs")
    data["biomes"] = {}
    for name, entry in table("biomes").items():
        c = entry["components"]
        binding = {"surface": c["minecraft:water_appearance"]["surface_color"],
                   "sky": c["minecraft:sky_color"]["sky_color"],
                   "fog": c["minecraft:fog_appearance"]["fog_identifier"]}
        for key, default in fallback.items():
            tag = ("color_grading" if key == "grading" else key) + "_identifier"
            binding[key] = c.get("minecraft:" + tag, {}).get(tag, default)
        for key in (*defaults, "fog"):
            if binding[key] not in data[key]:
                raise ValueError(f"Unknown {key} in {name}")
        data["biomes"][name] = binding
    data["shadows"] = get("shadows/global.json")
    data["local"] = {k.split(":", 1)[1]: light["light_color"] for k, light in
                     get("local_lighting/local_lighting.json").items() if "light_color" in light}
    data["atlas"] = _atlas(archive)
    data["celestial"] = {
        "revision": 1,
        "sun": base64.b64encode(_pixels(archive, "environment/sun", 128, 128)).decode("ascii"),
        "moon": base64.b64encode(_pixels(archive, "environment/moon_phases", 128, 64)).decode("ascii"),
    }
    data["sha256"] = SHA
    return data


def combine(base, source=SOURCE):
    if hashlib.sha256(source.read_bytes()).hexdigest() != SHA:
        raise ValueError("Unexpected Actions & Stuff source. Restore the verified local pack.")
    with zipfile.ZipFile(source) as archive:
        environment = _settings(archive)
    palette = environment["local"]
    lamps = {}
    # Combine the existing HRR linear emission with the actual SP2 block colors.
    for role, block in (("torch", "torch"), ("lantern", "lantern"), ("candle", "candle"),
                        ("soul", "soul_lantern"), ("berry", "cave_vines_head_with_berries")):
        base_rgb = base["lampLinear"]["torch" if role == "lantern" else role]
        lamps[role] = [round(.25 * old + .75 * new, 6)
                       for old, new in zip(base_rgb, _linear(palette[block]))]
    return dict(base, id=VERSION, environment=environment, lampLinear=lamps)
