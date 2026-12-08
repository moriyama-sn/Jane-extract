#!/usr/bin/env python3
"""Export Jane, the Raider Matron, from Fallout: Brotherhood of Steel (Xbox).

This does one thing: it reads MILL_B.clp and writes her textured model as
jane.obj, jane.mtl and jane.png. It is not a general .clp or model extractor,
and the offsets below only apply to her.

Usage: python extract_jane.py path/to/MILL_B.clp [output_folder]
"""
import struct
import sys
from pathlib import Path

from PIL import Image

TEXTURE_OFFSET, TEXTURE_SIZE = 0x246000, 74808
MESH_OFFSET, MESH_SIZE = 0x258500, 120508
STRIDE = 38


def read_texture(data):
    """8-bit paletted image: header, 256 x 4-byte palette (RGB + unused), pixels."""
    width, height = struct.unpack_from("<2H", data, 0)
    start = struct.unpack_from("<I", data, 8)[0]
    if (width, height, start) != (288, 256, 0x38):
        sys.exit("Unexpected texture header. Is this the Xbox MILL_B.clp?")
    palette = b"".join(data[start + i * 4:start + i * 4 + 3] for i in range(256))
    pixels = data[start + 1024:start + 1024 + width * height]
    image = Image.frombytes("P", (width, height), pixels)
    image.putpalette(palette)
    return image.convert("RGB")


def read_mesh(data):
    vertex_start, index_start, vertex_count = struct.unpack_from("<3I", data, 0x18)
    if (vertex_start, index_start, vertex_count) != (0x3ED0, 0x0D00, 2748):
        sys.exit("Unexpected mesh header. Is this the Xbox MILL_B.clp?")

    positions, normals, uvs = [], [], []
    for i in range(vertex_count):
        # 4: position, 10: normal, 16: UV (all signed 16-bit)
        values = struct.unpack_from("<8h", data, vertex_start + i * STRIDE + 4)
        positions.append([v / 16 for v in values[0:3]])
        normals.append([v / 32767 for v in values[3:6]])
        uvs.append(values[6:8])

    index_count = (vertex_start - index_start) // 2
    indices = struct.unpack_from(f"<{index_count}H", data, index_start)

    faces = []
    for a, b, c in zip(indices, indices[1:], indices[2:]):  # triangle strip
        if len({a, b, c}) < 3:
            continue
        u = [positions[b][k] - positions[a][k] for k in range(3)]
        v = [positions[c][k] - positions[a][k] for k in range(3)]
        cross = (u[1] * v[2] - u[2] * v[1],
                 u[2] * v[0] - u[0] * v[2],
                 u[0] * v[1] - u[1] * v[0])
        if not any(cross):
            continue
        # Wind each face to agree with its stored vertex normals.
        facing = sum(cross[k] * (normals[a][k] + normals[b][k] + normals[c][k])
                     for k in range(3))
        faces.append((a, b, c) if facing >= 0 else (a, c, b))

    return positions, normals, uvs, faces


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    out = Path(sys.argv[2] if len(sys.argv) == 3 else "jane")

    with open(sys.argv[1], "rb") as f:
        if f.read(4) != b"PMLC":
            sys.exit("Not a .clp file.")
        f.seek(TEXTURE_OFFSET)
        texture_data = f.read(TEXTURE_SIZE)
        f.seek(MESH_OFFSET)
        mesh_data = f.read(MESH_SIZE)
    if len(texture_data) != TEXTURE_SIZE or len(mesh_data) != MESH_SIZE:
        sys.exit("File is too short. Is this the Xbox MILL_B.clp?")

    image = read_texture(texture_data)
    positions, normals, uvs, faces = read_mesh(mesh_data)
    width, height = image.size

    out.mkdir(parents=True, exist_ok=True)
    image.save(out / "jane.png")
    (out / "jane.mtl").write_text("newmtl jane\nKd 1 1 1\nmap_Kd jane.png\n")
    with open(out / "jane.obj", "w") as f:
        f.write("mtllib jane.mtl\nusemtl jane\n")
        for p in positions:
            f.write("v %f %f %f\n" % tuple(p))
        for u, v in uvs:
            f.write("vt %f %f\n" % (u / (width * 64), 1 - v / (height * 128)))
        for n in normals:
            f.write("vn %f %f %f\n" % tuple(n))
        for face in faces:
            f.write("f " + " ".join(f"{i + 1}/{i + 1}/{i + 1}" for i in face) + "\n")

    print(f"Wrote {len(positions)} vertices and {len(faces)} triangles to {out}/")


if __name__ == "__main__":
    main()
