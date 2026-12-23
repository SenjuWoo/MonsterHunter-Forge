"""Runs inside Blender (blender -b --python blender_job.py -- job.json), started by mesh.py. Not part of the CLI process.

It enables the RE Engine add-ons from the forge's own tool folder for this run only, does one job and writes the
result as JSON to the path the job names. The user's Blender settings are neither read nor changed."""
import json
import math
import os
import runpy
import sys
import traceback

import bpy
from mathutils import Vector

IMPORT = {"clearScene": False, "createCollections": True, "loadMaterials": False, "loadMDFData": True, "loadShellFur": False, "loadUnusedTextures": False,
          "loadUnusedProps": False, "useBackfaceCulling": False, "reloadCachedTextures": False, "mdfPath": "", "importAllLODs": False,
          "importBlendShapes": True, "rotate90": True, "mergeArmature": "", "importArmatureOnly": False, "mergeGroups": False,
          "importShadowMeshes": False, "importOcclusionMeshes": False, "importBoundingBoxes": False}
EXPORT = {"targetCollection": "", "selectedOnly": False, "exportAllLODs": True, "exportBlendShapes": True, "rotate90": True, "useBlenderMaterialName": False,
          "preserveBoneMatrices": True, "exportBoundingBoxes": False, "autoSolveRepeatedUVs": True, "preserveSharpEdges": True}


def enable(folders):
    dirs = bpy.context.preferences.filepaths.script_directories
    for i, f in enumerate(folders):
        d = dirs.new()
        d.name, d.directory = "mhforge%d" % i, f
    bpy.utils.refresh_script_paths()
    for f in folders:
        for name in os.listdir(os.path.join(f, "addons")):
            if name.startswith("re_"):
                bpy.ops.preferences.addon_enable(module=name)


def open_scene(blend):
    if blend:
        bpy.ops.wm.open_mainfile(filepath=blend)
    else:
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o)
        for c in list(bpy.data.collections):
            bpy.data.collections.remove(c)


def import_mesh(path, mdf, options):
    from re_mesh_editor.modules.mesh.blender_re_mesh import importREMeshFile
    importREMeshFile(path, {**IMPORT, "mdfPath": mdf or "", "loadMDFData": bool(mdf), **options})


def link_textures(materials):
    """Plain Principled materials from the PNGs the forge decoded, so the model is recognisable in Blender."""
    for m in bpy.data.materials:
        key = m.name.split(".0")[0]
        t = materials.get(key) or materials.get(m.name)
        if not t:
            continue
        m.use_nodes = True
        tree = m.node_tree
        tree.nodes.clear()
        out = tree.nodes.new("ShaderNodeOutputMaterial")
        b = tree.nodes.new("ShaderNodeBsdfPrincipled")
        b.inputs["Roughness"].default_value = 0.6
        tree.links.new(b.outputs[0], out.inputs[0])

        def image(path, colour):
            n = tree.nodes.new("ShaderNodeTexImage")
            n.image = bpy.data.images.load(path, check_existing=True)
            n.image.colorspace_settings.name = "sRGB" if colour else "Non-Color"
            return n

        if t.get("color"):
            n = image(t["color"], True)
            tree.links.new(n.outputs["Color"], b.inputs["Base Color"])
            tree.nodes.active = n
        if t.get("alpha"):
            n = image(t["alpha"], False)
            s = tree.nodes.new("ShaderNodeSeparateColor")
            tree.links.new(n.outputs["Color"], s.inputs[0])
            tree.links.new(s.outputs[0], b.inputs["Alpha"])


def report():
    out = {"meshes": [], "armatures": [], "collections": [c.name for c in bpy.data.collections]}
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    for o in bpy.context.scene.objects:
        if o.type == "MESH":
            me = o.data
            me.calc_loop_triangles()
            box = [o.matrix_world @ Vector(c) for c in o.bound_box]
            for i in range(3):
                lo[i], hi[i] = min([lo[i]] + [v[i] for v in box]), max([hi[i]] + [v[i] for v in box])
            out["meshes"].append({"name": o.name, "vertices": len(me.vertices), "triangles": len(me.loop_triangles), "uv_layers": len(me.uv_layers),
                                  "weight_groups": len(o.vertex_groups), "shape_keys": len(me.shape_keys.key_blocks) - 1 if me.shape_keys else 0,
                                  "materials": [s.material.name if s.material else None for s in o.material_slots]})
        elif o.type == "ARMATURE":
            out["armatures"].append({"name": o.name, "bones": len(o.data.bones)})
    if out["meshes"]:
        out["size_m"] = [round(h - l, 3) for l, h in zip(lo, hi)]
        out["triangles"] = sum(m["triangles"] for m in out["meshes"])
    return out, lo, hi


def preview(path, lo, hi, views, size):
    import numpy as np
    sc = bpy.context.scene
    names = [e.identifier for e in sc.render.bl_rna.properties["engine"].enum_items]
    sc.render.engine = next((e for e in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT") if e in names), sc.render.engine)
    sc.view_settings.view_transform = "Standard"
    sc.render.film_transparent = False
    sc.render.resolution_x = sc.render.resolution_y = size
    sc.render.resolution_percentage = 100
    w = bpy.data.worlds.new("mhforge")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.35, 0.36, 0.38, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 1.0
    sc.world = w
    mid = Vector([(a + b) / 2 for a, b in zip(lo, hi)])
    span = max(max(b - a for a, b in zip(lo, hi)), 0.01)
    cam = bpy.data.objects.new("mhforge camera", bpy.data.cameras.new("mhforge camera"))
    cam.data.type, cam.data.ortho_scale, cam.data.clip_end = "ORTHO", span * 1.08, span * 20
    sun = bpy.data.objects.new("mhforge sun", bpy.data.lights.new("mhforge sun", "SUN"))
    sun.data.energy = 3
    for o in (cam, sun):
        sc.collection.objects.link(o)
    sc.camera = cam
    rows = []
    for deg in views:
        a = math.radians(deg)
        away = Vector((math.sin(a), -math.cos(a), 0.12))
        cam.location = mid + away * span * 5
        cam.rotation_euler = (-away).to_track_quat("-Z", "Y").to_euler()
        sun.rotation_euler = (-(away + Vector((0.4, 0, 0.6)))).to_track_quat("-Z", "Y").to_euler()
        tmp = "%s.%d.png" % (path, deg)
        sc.render.filepath = tmp
        sc.render.image_settings.file_format = "PNG"
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(tmp)
        img.colorspace_settings.name = "Non-Color"
        px = np.empty(size * size * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        rows.append(px.reshape(size, size, 4))
        os.remove(tmp)
    sheet = np.concatenate(rows, axis=1)
    out = bpy.data.images.new("mhforge sheet", size * len(rows), size, alpha=False)
    out.colorspace_settings.name = "Non-Color"
    out.pixels.foreach_set(sheet.ravel())
    out.filepath_raw, out.file_format = path, "PNG"
    out.save()


def export_mesh(path, options):
    from re_mesh_editor.modules.mesh.blender_re_mesh import exportREMeshFile
    target = options.get("targetCollection")
    if not target:
        found = [c.name for c in bpy.data.collections if ".mesh" in c.name and c.get("~TYPE", "").endswith("MESH_COLLECTION")] or \
                [c.name for c in bpy.data.collections if ".mesh" in c.name]
        if len(found) != 1:
            raise RuntimeError("which collection? pass --collection; the file has: %s" % (found or [c.name for c in bpy.data.collections]))
        target = found[0]
    ok = exportREMeshFile(path, {**EXPORT, **options, "targetCollection": target})
    if not ok or not os.path.isfile(path):
        raise RuntimeError("RE Mesh Editor did not write the mesh; its messages are in the log")
    return target


CHAIN_TYPES = {"settings": "RE_CHAIN_CHAINSETTINGS", "groups": "RE_CHAIN_CHAINGROUP", "nodes": "RE_CHAIN_NODE", "links": "RE_CHAIN_LINK"}
CHAIN_VALUES = ("damping", "secondDamping", "minDamping", "springForce", "springLimitRate", "gravity", "coefOfElasticity", "coefOfExternalForces",
                "motionForce", "hardness", "friction", "windEffectCoef", "envWindEffectCoef", "reduceSelfDistanceRate", "velocityLimit")


def import_physics(paths):
    """Physics chains (.chain2) and collision shapes (.clsp) onto the skeleton that is in the scene."""
    from re_chain_editor.modules.blender_re_chain import importChainFile
    from re_chain_editor.modules.blender_re_clsp import importCLSPFile
    arm = next((o for o in bpy.context.scene.objects if o.type == "ARMATURE"), None)
    if not arm:
        raise RuntimeError("physics needs the model's skeleton in the scene")
    for p in paths:
        opt = {"targetArmature": arm.data.name, "mergeChain": "", "importUnknowns": False}
        if not (importChainFile(p, opt, isChain2=True) if ".chain2" in p else importCLSPFile(p, opt)):
            raise RuntimeError("RE Chain Editor could not read %s" % os.path.basename(p))


def export_physics(folder, versions):
    from re_chain_editor.modules.blender_re_chain import exportChainFile
    from re_chain_editor.modules.blender_re_clsp import exportCLSPFile
    done = []
    for kind, version in versions.items():
        found = [c.name for c in bpy.data.collections if "." + kind in c.name and c.get("~TYPE")]
        if len(found) > 1:
            raise RuntimeError("the scene holds several .%s collections, keep one: %s" % (kind, found))
        if found:
            path, opt = os.path.join(folder, "physics.%s.%d" % (kind, version)), {"targetCollection": found[0]}
            ok = exportChainFile(path, opt, version, isChain2=True) if kind == "chain2" else exportCLSPFile(path, opt, version)
            if not ok or not os.path.isfile(path):
                raise RuntimeError("RE Chain Editor did not write the .%s; its messages are in the log" % kind)
            done.append(path)
    if not done:
        raise RuntimeError("no physics in the scene: import the model with --physics first")
    return done


def physics_report():
    objects = [o for o in bpy.data.objects if str(o.get("TYPE")).startswith("RE_CHAIN")]
    if not objects:
        return None
    rows = []
    for o in sorted((o for o in objects if o["TYPE"] == CHAIN_TYPES["settings"]), key=lambda o: o.name):
        row = {"object": o.name}
        for k in CHAIN_VALUES:
            v = getattr(o.re_chain_chainsettings, k)
            row[k] = round(v, 5) if isinstance(v, float) else [round(x, 5) for x in v]
        rows.append(row)
    shapes = ("RE_CHAIN_COLLISION_SINGLE", "RE_CHAIN_COLLISION_CAPSULE_ROOT")
    return {**{k: sum(o["TYPE"] == t for o in objects) for k, t in CHAIN_TYPES.items()}, "colliders": sum(o["TYPE"] in shapes for o in objects), "values": rows}


def main():
    with open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8") as f:
        job = json.load(f)
    res = {"ok": False, "blender": bpy.app.version_string}
    try:
        open_scene(job.get("blend"))
        enable(job["addons"])
        if job.get("mesh"):
            import_mesh(job["mesh"], job.get("mdf"), job.get("import", {}))
        if job.get("physics"):
            import_physics(job["physics"])
        if job.get("materials"):
            link_textures(job["materials"])
        if job.get("script"):
            sys.argv = [job["script"]] + job.get("args", [])
            sys.path.insert(0, os.path.dirname(job["script"]))
            runpy.run_path(job["script"], run_name="__main__")
        info, lo, hi = report()
        res.update(info)
        physics = physics_report()
        if physics:
            res["physics"] = physics
        if job.get("export_physics"):
            res["physics_files"] = export_physics(**job["export_physics"])
        if job.get("export"):
            res["exported_collection"] = export_mesh(job["export"], job.get("export_options", {}))
        for path in job.get("save", []):
            ext = os.path.splitext(path)[1].lower()
            if ext == ".blend":
                bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
            elif ext in (".glb", ".gltf"):
                bpy.ops.export_scene.gltf(filepath=path, export_format="GLB" if ext == ".glb" else "GLTF_SEPARATE")
            elif ext == ".fbx":
                bpy.ops.export_scene.fbx(filepath=path, add_leaf_bones=False, path_mode="COPY", embed_textures=True)
        if job.get("preview"):
            if not info["meshes"]:
                raise RuntimeError("nothing to render: no mesh in the scene")
            preview(job["preview"], lo, hi, job["views"], job["size"])
        res["ok"] = True
    except BaseException as e:
        res["error"] = "%s: %s" % (type(e).__name__, e)
        res["trace"] = traceback.format_exc()[-1500:]
    with open(job["result"], "w", encoding="utf-8") as f:
        json.dump(res, f)


main()
