#!/usr/bin/env python3
"""Add Jane's own skin weights and an inferred skeleton, saved as jane.glb.

Usage: python rig_jane.py path/to/MILL_B.clp   (extract_jane.py must be alongside)
"""
import io, json, struct, sys
from collections import defaultdict
from extract_jane import *

def main():
    with open(sys.argv[1], "rb") as f:
        f.seek(TEXTURE_OFFSET); tex = read_texture(f.read(TEXTURE_SIZE))
        f.seek(MESH_OFFSET); d = f.read(MESH_SIZE)
    pos, nrm, uvs, faces = read_mesh(d)
    count = len(pos)

    # Two bone palettes: the main one, and a second for the last index batch.
    split, total = struct.unpack_from("<I", d, 0xB4)[0], struct.unpack_from("<I", d, 0xB8)[0]
    idx = struct.unpack_from(f"<{total}H", d, 0x0D00)
    first, second = set(idx[:split]), set(idx[split:])
    palettes = d[0x24:0x24 + 44], d[0x64:0x64 + 10]

    skin = []
    for i in range(count):
        a, wa, b, wb = struct.unpack_from("<4f", d, 0x3ED0 + i * STRIDE + 20)
        pal = palettes[1] if i in second and i not in first else palettes[0]
        pairs = defaultdict(float)
        for slot, w in ((a, wa), (b, wb)):
            if w > 0:
                pairs[pal[int(slot) // 4]] += w
        skin.append(dict(pairs))

    # Infer the tree: join the bones that share the most vertices and edges.
    links, points = defaultdict(float), defaultdict(list)
    def link(a, b, w, p):
        if a != b:
            key = (min(a, b), max(a, b))
            links[key] += w
            points[key].append((w, p))
    for s, p in zip(skin, pos):
        if len(s) == 2:
            (a, wa), (b, wb) = s.items()
            link(a, b, wa * wb, p)
    main_bone = [max(s, key=s.get) for s in skin]
    for f in faces:
        for i, j in zip(f, f[1:] + f[:1]):
            link(main_bone[i], main_bone[j], 0.05,
                 [(x + y) / 2 for x, y in zip(pos[i], pos[j])])

    bones = sorted({b for s in skin for b in s})
    group = {b: b for b in bones}
    def find(x):
        while group[x] != x:
            x = group[x]
        return x
    near = defaultdict(list)
    for a, b in sorted(links, key=links.get, reverse=True):
        if find(a) != find(b):
            group[find(a)] = find(b)
            near[a].append(b)
            near[b].append(a)

    # Pieces with separate geometry: attach at the closest pair of vertices.
    while len({find(b) for b in bones}) > 1:
        root = find(0)
        inside = [i for i, b in enumerate(main_bone) if find(b) == root]
        outside = [i for i, b in enumerate(main_bone) if find(b) != root]
        _, i, j = min((sum((x - y) ** 2 for x, y in zip(pos[i], pos[j])), i, j)
                      for i in inside for j in outside)
        a, b = main_bone[i], main_bone[j]
        link(a, b, 1.0, pos[j])
        group[find(b)] = find(a)
        near[a].append(b)
        near[b].append(a)

    parent, order = {0: None}, [0]            # bone 0 (hips) is the root
    for b in order:
        for c in near[b]:
            if c not in parent:
                parent[c] = b
                order.append(c)
    assert len(order) == len(bones), "skeleton is not connected"

    # Hair touching her back fools the inference: restore chest > neck > head.
    parent[14], parent[15] = 11, 14
    points[(11, 14)] = [(1, (0, 2.5, 67))]
    order = [0]
    for b in order:
        order += [c for c in bones if parent[c] == b]

    names = {0: "hips", 1: "spine", 10: "spine.001", 11: "chest", 14: "neck", 15: "head"}
    for side, ids in (("L", (2, 3, 4, 5, 13, 31, 32, 33, 34)),
                      ("R", (6, 7, 8, 9, 12, 44, 45, 46, 47))):
        for b, part in zip(ids, ("thigh", "shin", "foot", "toe", "breast",
                                 "clavicle", "upperarm", "forearm", "hand")):
            names[b] = f"{part}.{side}"
    for side, start in (("L", 35), ("R", 48)):
        for k, part in enumerate(("thumb.1", "thumb.2", "thumb.3", "index.1", "index.2",
                                  "index.3", "fingers.1", "fingers.2", "fingers.3")):
            b = start + k
            names[b] = f"{part}.{side}"

    def joint(b):
        if parent[b] is None:
            pts = [(s[b], p) for s, p in zip(skin, pos) if b in s]
        else:
            pts = points[tuple(sorted((b, parent[b])))]
        total_w = sum(w for w, _ in pts)
        return [sum(w * p[k] for w, p in pts) / total_w for k in range(3)]

    yup = lambda v: (v[0], v[2], -v[1])        # game is Z-up, glTF is Y-up
    SCALE = 1.7 / 78                           # roughly human height in metres
    world = {b: [c * SCALE for c in yup(joint(b))] for b in order}
    slot = {b: i for i, b in enumerate(order)}

    blob, views, accessors = bytearray(), [], []
    def view(data):
        blob.extend(b"\0" * (-len(blob) % 4))
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)})
        blob.extend(data)
        return len(views) - 1
    def accessor(rows, fmt, ctype, kind, **extra):
        data = b"".join(struct.pack("<" + fmt, *r) for r in rows)
        accessors.append({"bufferView": view(data), "componentType": ctype,
                          "count": len(rows), "type": kind, **extra})
        return len(accessors) - 1

    P = [[c * SCALE for c in yup(p)] for p in pos]
    N = []
    for n in nrm:
        length = sum(c * c for c in n) ** 0.5
        N.append([c / length for c in yup(n)])
    UV = [(u / (288 * 64), v / (256 * 128)) for u, v in uvs]
    J, W = [], []
    for s in skin:
        items = list(s.items()) + [(None, 0)] * (4 - len(s))
        J.append([slot[b] if b is not None else 0 for b, _ in items])
        W.append([w for _, w in items])

    attributes = {
        "POSITION": accessor(P, "3f", 5126, "VEC3",
                             min=[min(c) for c in zip(*P)], max=[max(c) for c in zip(*P)]),
        "NORMAL": accessor(N, "3f", 5126, "VEC3"),
        "TEXCOORD_0": accessor(UV, "2f", 5126, "VEC2"),
        "JOINTS_0": accessor(J, "4B", 5121, "VEC4"),
        "WEIGHTS_0": accessor(W, "4f", 5126, "VEC4"),
    }
    indices = accessor([(i,) for f in faces for i in f], "H", 5123, "SCALAR")
    inverse = accessor([(1,0,0,0, 0,1,0,0, 0,0,1,0, *[-c for c in world[b]], 1)
                        for b in order], "16f", 5126, "MAT4")
    png = io.BytesIO(); tex.save(png, "PNG")
    image_view = view(png.getvalue())

    nodes = []
    for b in order:
        base = world[parent[b]] if parent[b] is not None else (0, 0, 0)
        node = {"name": names.get(b, f"face_{b:02d}"),
                "translation": [x - y for x, y in zip(world[b], base)]}
        kids = [slot[c] for c in order if parent[c] == b]
        if kids:
            node["children"] = kids
        nodes.append(node)
    nodes.append({"name": "Jane", "mesh": 0, "skin": 0})

    gltf = {
        "asset": {"version": "2.0"}, "scene": 0,
        "scenes": [{"nodes": [0, len(nodes) - 1]}], "nodes": nodes,
        "meshes": [{"primitives": [{"attributes": attributes, "indices": indices,
                                    "material": 0}]}],
        "skins": [{"joints": list(range(len(order))), "skeleton": 0,
                   "inverseBindMatrices": inverse}],
        "materials": [{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0},
                       "metallicFactor": 0, "roughnessFactor": 1}}],
        "textures": [{"source": 0}],
        "images": [{"bufferView": image_view, "mimeType": "image/png"}],
        "accessors": accessors, "bufferViews": views,
        "buffers": [{"byteLength": len(blob)}],
    }
    js = json.dumps(gltf).encode()
    js += b" " * (-len(js) % 4)
    blob.extend(b"\0" * (-len(blob) % 4))
    with open("jane.glb", "wb") as f:
        f.write(struct.pack("<3I", 0x46546C67, 2, 28 + len(js) + len(blob)))
        f.write(struct.pack("<2I", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<2I", len(blob), 0x004E4942) + blob)

    print(f"Wrote jane.glb with {len(order)} bones")

if __name__ == "__main__":
    main()
