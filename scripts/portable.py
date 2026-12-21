"""Import short Three.js world caches in a clean background Blender and verify after reopening."""

import hashlib
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

AXES = Matrix.Rotation(math.pi / 2, 4, "X")


def convert(points):
    """Three.js (x,y,z) in metres becomes Blender (x,-z,y)."""
    return np.column_stack((points[:, 0], -points[:, 2], points[:, 1])).astype(np.float32)


def timeline(cache):
    for index, row in enumerate(cache["samples"]):
        yield str(index), row["index"], row


class Cache:
    def __init__(self, root):
        self.root = root
        self.spec = json.loads((root / "scene.json").read_text())
        self.binary = np.memmap(root / "scene.bin", mode="r", dtype=np.uint8)
        if self.spec["version"] != 1 or hashlib.sha256(self.binary).hexdigest() != self.spec["sha256"]:
            raise ValueError("Unexpected transfer version or broken cache")
        samples = self.spec["samples"]
        first = self.spec["entry"]["start"] + self.spec["offset"]
        if not samples or len(samples) != self.spec["count"]:
            raise ValueError("Incomplete transfer")
        if first + len(samples) > self.spec["entry"]["end"]:
            raise ValueError("Crosses a shot boundary")
        for i, sample in enumerate(samples):
            if sample["index"] != first + i or not np.isfinite(sample["camera"]).all():
                raise ValueError("Missing sample or invalid camera")
            if not 0 < sample["yfov"] < 180:
                raise ValueError("Invalid field of view")
        self.images = {}
        self.materials = {}
        self.checks = []

    def buffer(self, entry, columns, dtype="<f4"):
        start, count = entry
        a = np.frombuffer(self.binary, dtype=dtype, count=count, offset=start)
        if not np.isfinite(a).all():
            raise ValueError("Invalid array in input cache")
        return a.reshape((-1, columns))

    def texture(self, spec):
        start, size = spec["png"]
        if start not in self.images:
            path = self.root / f"map-{start}.png"
            if path.exists():
                raise FileExistsError(path)
            with path.open("xb") as stream:
                stream.write(self.binary[start:start + size])
            image = bpy.data.images.load(str(path))
            if spec["linear"]:
                image.colorspace_settings.name = "Non-Color"
            image.pack()
            self.images[start] = image
        return self.images[start]

    def material(self, identifier, vertex):
        key = (identifier, vertex)
        if key in self.materials:
            return self.materials[key]
        row = self.spec["materials"][identifier]
        mat = bpy.data.materials.new(row["name"])
        self.materials[key] = mat
        mat.use_nodes = True
        tree = mat.node_tree
        bsdf = tree.nodes.get("Principled BSDF")
        bsdf.inputs["Metallic"].default_value = row["metal"]
        bsdf.inputs["Roughness"].default_value = row["rough"]
        tint = tree.nodes.new("ShaderNodeRGB").outputs[0]
        tint.default_value = (*row["color"], 1)
        sources, masks = [], []
        if vertex:
            attr = tree.nodes.new("ShaderNodeVertexColor")
            attr.layer_name = "Pigment"
            sources.append(attr.outputs["Color"])
            if row["alpha"]:
                masks.append(attr.outputs["Alpha"])
        if row["map"]:
            tex = tree.nodes.new("ShaderNodeTexImage")
            tex.image = self.texture(row["map"])
            sources.append(tex.outputs["Color"])
            if row["alpha"]:
                masks.append(tex.outputs["Alpha"])
        for target in sources:
            mult = tree.nodes.new("ShaderNodeMixRGB")
            mult.blend_type = "MULTIPLY"
            mult.inputs[0].default_value = 1
            tree.links.new(tint, mult.inputs[1])
            tree.links.new(target, mult.inputs[2])
            tint = mult.outputs[0]
        if row["unlit"]:
            bsdf.inputs["Base Color"].default_value = (0, 0, 0, 1)
            bsdf.inputs["Specular IOR Level"].default_value = 0
            tree.links.new(tint, bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = 1
        else:
            tree.links.new(tint, bsdf.inputs["Base Color"])
            bsdf.inputs["Emission Color"].default_value = (*row["emission"], 1)
            bsdf.inputs["Emission Strength"].default_value = 1
        alpha = tree.nodes.new("ShaderNodeValue").outputs[0]
        alpha.default_value = row["opacity"]
        for target in masks:
            mult = tree.nodes.new("ShaderNodeMath")
            mult.operation = "MULTIPLY"
            tree.links.new(alpha, mult.inputs[0])
            tree.links.new(target, mult.inputs[1])
            alpha = mult.outputs[0]
        if masks or row["opacity"] < 1:
            tree.links.new(alpha, bsdf.inputs["Alpha"])
        return mat

    def surface(self, obj, row, snap):
        geom = self.spec["shapes"][row["shape"]]
        mat = self.spec["materials"][row["material"]]
        raw = self.buffer(row.get("pos", geom["positions"]), 3)
        world = np.asarray(row["matrix"]).reshape((4, 4)).T
        matrices = world[None, :, :]
        if row.get("instances"):
            base = self.buffer(row["instances"], 16).reshape((-1, 4, 4)).transpose((0, 2, 1))
            matrices = world @ base
        n = len(matrices)
        xyz = (raw @ matrices[:, :3, :3].transpose((0, 2, 1)) + matrices[:, None, :3, 3]).reshape((-1, 3))
        uv = colors = None
        if obj["type"] == "mesh":
            ids = self.buffer(geom["index"], 1, "<u4").ravel() if geom["index"] else np.arange(len(raw))
            idx = ids.reshape((1, -1, 3)) + len(raw) * np.arange(n)[:, None, None]
            # Reflection transforms reverse winding. Blender receives identity object transforms.
            flip = np.linalg.det(matrices[:, :3, :3]) < 0
            idx[flip] = idx[flip, :, ::-1]
            idx = idx.reshape((-1, 3))
            if geom["uv"] and mat["map"]:
                uv = np.tile(self.buffer(geom["uv"], 2), (n, 1))
                if row.get("bibs"):
                    lot = np.repeat(np.arange(n), len(raw))
                    uv[:, 0] = ((lot % 25) * 80 + 2 + 76 * uv[:, 0]) / 2048
                    uv[:, 1] = 1 - ((lot // 25) * 76 + 74 - 72 * uv[:, 1]) / 1536
                uv = uv * mat["map"]["repeat"] + mat["map"]["offset"]
            if row.get("rgba"):
                colors = np.clip(self.buffer(row["rgba"], 4), 0, 1)
                # Field materials write display space directly in the reviewed WebGL renderer.
                colors[:, :3] = np.where(colors[:, :3] <= .04045, colors[:, :3] / 12.92,
                                          ((colors[:, :3] + .055) / 1.055) ** 2.4)
            elif mat["vertex"]:
                colors = np.ones((len(xyz), 4), np.float32)
                if geom["rgb"]:
                    c = self.buffer(geom["rgb"], 4 if geom["rgba"] else 3)
                    colors[:, :c.shape[1]] *= np.tile(c, (n, 1))
                if row.get("rgb"):
                    colors[:, :3] *= np.repeat(self.buffer(row["rgb"], 3), len(raw), axis=0)
        else:
            camera = np.asarray(snap["camera"]).reshape(4, 4)
            right, up = camera[0, :3], camera[1, :3]
            if obj["type"] == "points":
                q = max(obj["size"], .01) * .38
                count = len(xyz)
                corners = np.array([-right - up, right - up, right + up, -right + up])
                xyz = (xyz[:, None, :] + corners[None, :, :] * q).reshape(-1, 3)
                idx = (np.arange(count)[:, None] * 4 + np.array([0, 1, 2, 0, 2, 3])).reshape(-1, 3)
                if mat["map"]:
                    uv = np.tile(np.array([[0., 0.], [1., 0.], [1., 1.], [0., 1.]]), (count, 1))
            else:
                segments = xyz.reshape(-1, 2, 3) if obj["type"] == "lines" else np.stack([xyz[:-1], xyz[1:]], 1)
                xyz = (segments[:, [0, 1, 1, 0], :] + .007 * np.asarray([-right, -right, right, right])).reshape(-1, 3)
                idx = (np.arange(len(segments))[:, None] * 4 + np.array([0, 1, 2, 0, 2, 3])).reshape(-1, 3)
        return convert(xyz), np.ascontiguousarray(idx, dtype=np.int32), uv, colors

    def build(self, obj, times):
        first = next(iter(times))
        row = times[first]
        pos, idx, uv, colors = self.surface(obj, row, self.spec["samples"][int(first)])
        mesh = bpy.data.meshes.new(obj["name"])
        mesh.vertices.add(len(pos))
        mesh.vertices.foreach_set("co", pos.ravel())
        mesh.loops.add(idx.size)
        mesh.loops.foreach_set("vertex_index", idx.ravel())
        mesh.polygons.add(len(idx))
        mesh.polygons.foreach_set("loop_start", np.arange(0, idx.size, 3, dtype=np.int32))
        mesh.update(calc_edges=True)
        if uv is not None:
            layer = mesh.uv_layers.new(name="UVMap")
            layer.data.foreach_set("uv", np.asarray(uv[idx.ravel()], dtype=np.float32).ravel())
        if colors is not None:
            layer = mesh.color_attributes.new(name="Pigment", type="FLOAT_COLOR", domain="POINT")
            layer.data.foreach_set("color", np.ascontiguousarray(colors, dtype=np.float32).ravel())
        node = bpy.data.objects.new(obj["name"], mesh)
        bpy.context.scene.collection.objects.link(node)
        mesh.materials.append(self.material(row["material"], colors is not None))
        keys = []
        check = {}
        for k, frame, snap in timeline(self.spec):
            if len(times) < len(self.spec["samples"]):
                node.hide_render = node.hide_viewport = k not in times
                node.keyframe_insert("hide_render", frame=frame)
                node.keyframe_insert("hide_viewport", frame=frame)
            if k not in times:
                continue
            data = times[k]
            co = pos if k == first else self.surface(obj, data, snap)[0]
            if not np.array_equal(pos, co):
                if not keys:
                    node.shape_key_add(name="Basis", from_mix=False)
                shape = node.shape_key_add(name=f"Sample {frame}", from_mix=False)
                shape.data.foreach_set("co", co.ravel())
                for t in [frame - 1, frame, frame + 1]:
                    shape.value = float(t == frame)
                    shape.keyframe_insert("value", frame=t)
                shape.value = 0
                keys.append(frame)
            checks = np.linspace(0, len(co) - 1, min(21, len(co)), dtype=int)
            check[k] = checks, co[checks]
        self.checks.append((node.name, check, len(keys)))

    def geometry(self):
        for obj in self.spec["objects"]:
            grouped = {}
            for frame, row in obj["times"].items():
                key = (row["shape"], row["material"], frame if "rgba" in row else None)
                grouped.setdefault(key, {})[frame] = row
            for times in grouped.values():
                self.build(obj, times)

    def optics(self, scene):
        lens = bpy.data.cameras.new("Transferred lens")
        lens.sensor_fit = "VERTICAL"
        lens.sensor_height = 24
        camera = bpy.data.objects.new("Shot camera", lens)
        scene.collection.objects.link(camera)
        scene.camera = camera
        camera.rotation_mode = "QUATERNION"
        for _, frame, row in timeline(self.spec):
            camera.matrix_world = AXES @ Matrix(np.array(row["camera"]).reshape(4, 4).T)
            for prop in ["location", "rotation_quaternion"]:
                camera.keyframe_insert(prop, frame=frame)
            lens.clip_start, lens.clip_end = row["near"], row["far"]
            lens.angle_y = math.radians(row["yfov"])
            lens.keyframe_insert("lens", frame=frame)
        scene.world = bpy.data.worlds.new("Transferred sky fill")
        scene.world.color = self.spec["samples"][0]["background"]
        for light in self.spec["lights"]:
            if light["type"] == "HemisphereLight":
                row = next(iter(light["times"].values()))
                scene.world.color = [c * row["intensity"] / 3.14 for c in row["color"]]
                continue
            lamp_type = "SUN" if light["type"] == "DirectionalLight" else "POINT"
            lamp = bpy.data.lights.new(light["name"], type=lamp_type)
            node = bpy.data.objects.new(light["name"], lamp)
            scene.collection.objects.link(node)
            for k, frame, _ in timeline(self.spec):
                row = light["times"].get(k)
                lamp.energy = row["intensity"] if row else 0
                lamp.keyframe_insert("energy", frame=frame)
                if row:
                    lamp.color = row["color"]
                    lamp.keyframe_insert("color", frame=frame)
                    node.location = AXES @ Vector(row["p"])
                    node.keyframe_insert("location", frame=frame)
                    if row.get("target") is not None:
                        ray = AXES @ (Vector(row["target"]) - Vector(row["p"]))
                        node.rotation_euler = ray.to_track_quat("-Z", "Y").to_euler()
                        node.keyframe_insert("rotation_euler", frame=frame)

    def verify(self):
        scene = bpy.context.scene
        peak = rotation = lens_error = 0
        checked = 0
        for k, frame, snap in timeline(self.spec):
            scene.frame_set(frame)
            graph = bpy.context.evaluated_depsgraph_get()
            camera = scene.camera.evaluated_get(graph)
            expected = AXES @ Matrix(np.asarray(snap["camera"]).reshape(4, 4).T)
            if not np.isfinite(np.array(camera.matrix_world)).all() or not math.isfinite(camera.data.angle_y):
                raise ValueError("Nonfinite Blender camera")
            rotation = max(rotation, max(abs(camera.matrix_world[i][j] - expected[i][j]) for i in range(4) for j in range(4)))
            lens_error = max(lens_error, abs(math.degrees(camera.data.angle_y) - snap["yfov"]))
            for name, samples, _ in self.checks:
                obj = scene.objects[name]
                if obj.hide_render != (k not in samples):
                    raise ValueError("Shot visibility mismatch for " + name)
                if k in samples:
                    indices, expected_co = samples[k]
                    evaluated = obj.evaluated_get(graph)
                    xyz = np.array([evaluated.data.vertices[int(i)].co[:] for i in indices])
                    if not np.isfinite(xyz).all() or not np.isfinite(expected_co).all():
                        raise ValueError("Nonfinite geometry in " + name)
                    peak = max(peak, float(np.abs(xyz - expected_co).max()))
                    checked += len(indices)
        report = dict(shot=self.spec["id"], local_start=self.spec["offset"], frames=self.spec["count"],
                      vertices_sampled=checked, peak_axis_error_m=peak, max_camera_matrix_error=rotation,
                      max_yfov_error_deg=lens_error, objects_checked=len(self.checks),
                      animated_meshes=sum(bool(c[2]) for c in self.checks), stats=self.spec["stats"],
                      scene_sha256=self.spec["sha256"], blender=bpy.app.version_string,
                      scope="Geometry, visibility and optics only. Shader color, lighting and render parity unverified.")
        report["passed"] = checked > 0 and peak <= .0001 and rotation <= .0002 and lens_error <= .01
        return report


def main():
    if not bpy.app.background:
        raise RuntimeError("Use an isolated background instance")
    root = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    target, evidence = root / "portable.blend", root / "portable-check.json"
    if target.exists() or evidence.exists():
        raise FileExistsError("Use a fresh export directory")
    cache = Cache(root)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = cache.spec["fps"]
    scene.render.fps_base = 1.0
    scene.render.resolution_x, scene.render.resolution_y = cache.spec["width"], cache.spec["height"]
    scene.render.resolution_percentage = 100
    scene.frame_start = cache.spec["samples"][0]["index"]
    scene.frame_end = cache.spec["samples"][-1]["index"]
    scene.view_settings.view_transform = "Standard"
    cache.optics(scene)
    cache.geometry()
    scene.frame_set(scene.frame_start)
    bpy.ops.wm.save_as_mainfile(filepath=str(target), compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(target))
    report = cache.verify()
    evidence.write_text(json.dumps(report, indent=2))
    print(json.dumps(report))
    if not report["passed"]:
        raise ValueError("Reopened cache exceeds diagnostic tolerances")


if __name__ == "__main__":
    main()
