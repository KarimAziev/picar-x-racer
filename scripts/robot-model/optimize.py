"""Convert colored OpenSCAD meshes using bounded, millimetre-scale clustering."""

from array import array
from collections import defaultdict
from pathlib import Path
import zipfile

from lxml import etree
import numpy as np
import trimesh


def cluster_mesh(points, triangles, resolution_mm):
    """Merge only vertices in the same grid cell; displacement stays bounded."""
    used, inverse = np.unique(triangles, return_inverse=True)
    points = points[used]
    _, first, cluster = np.unique(
        np.round(points / resolution_mm).astype(np.int32),
        axis=0,
        return_index=True,
        return_inverse=True,
    )
    triangles = cluster[inverse.reshape(-1, 3)]
    valid = (
        (triangles[:, 0] != triangles[:, 1])
        & (triangles[:, 1] != triangles[:, 2])
        & (triangles[:, 0] != triangles[:, 2])
    )
    triangles = triangles[valid]
    _, unique = np.unique(np.sort(triangles, axis=1), axis=0, return_index=True)
    return trimesh.Trimesh(points[first], triangles[unique], process=True)


def read_mesh(source: Path, resolution_mm: float = 0.65):
    colors = []
    vertices = array("d")
    faces = defaultdict(lambda: array("I"))
    object_count = 0
    default_material = 0
    with zipfile.ZipFile(source) as archive, archive.open("3D/3dmodel.model") as model:
        for event, element in etree.iterparse(model, events=("start", "end")):
            tag = etree.QName(element).localname
            attrs = element.attrib
            if event == "start":
                if tag == "object":
                    object_count += 1
                    default_material = int(attrs.get("pindex", 0))
                    if object_count > 1:
                        raise ValueError("Expected one flattened OpenSCAD object")
                continue
            if tag in ("base", "color"):
                color = attrs["displaycolor" if tag == "base" else "color"].lstrip("#")
                colors.append(
                    [int(color[i : i + 2], 16) for i in range(0, len(color), 2)]
                )
            elif tag == "vertex":
                vertices.extend(float(attrs[axis]) for axis in ("x", "y", "z"))
            elif tag == "triangle":
                material = int(attrs.get("p1", default_material))
                if any(
                    int(attrs.get(key, material)) != material for key in ("p2", "p3")
                ):
                    raise ValueError("Per-vertex material interpolation is unsupported")
                faces[material].extend(int(attrs[key]) for key in ("v1", "v2", "v3"))
            elif tag in ("component", "item"):
                transform = attrs.get("transform", "1 0 0 0 1 0 0 0 1 0 0 0")
                if list(map(float, transform.split())) != [
                    1,
                    0,
                    0,
                    0,
                    1,
                    0,
                    0,
                    0,
                    1,
                    0,
                    0,
                    0,
                ]:
                    raise ValueError("Expected baked assembly transforms")
            element.clear()
            while element.getprevious() is not None:
                del element.getparent()[0]
    points = np.asarray(vertices).reshape((-1, 3))
    total = sum(len(indices) // 3 for indices in faces.values())
    scene = trimesh.Scene()
    count = 0
    palette = defaultdict(list)
    for material, indices in faces.items():
        palette[tuple(colors[material])].append(np.asarray(indices).reshape((-1, 3)))
    for color, groups in palette.items():
        mesh = cluster_mesh(points, np.concatenate(groups), resolution_mm)
        if len(color) == 3:
            color = (*color, 255)
        # glTF factors are linear; the OpenSCAD palette is sRGB.
        rgb = np.array(color[:3], dtype=float) / 255
        rgb = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
        rgba = np.append(np.round(rgb * 255), color[3]).astype(np.uint8)
        name = "CAD_" + bytes(color).hex()
        mesh.visual = trimesh.visual.TextureVisuals(
            material=trimesh.visual.material.PBRMaterial(
                name=name,
                baseColorFactor=rgba,
                metallicFactor=0.15,
                roughnessFactor=0.65,
                doubleSided=True,
            )
        )
        scene.add_geometry(mesh, node_name=name)
        count += len(mesh.faces)
    print(f"{source.name}: {total:,} → {count:,} triangles", flush=True)
    return scene


def optimize(source: Path, target: Path, resolution_mm: float = 0.65):
    target.write_bytes(read_mesh(source, resolution_mm).export(file_type="glb"))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    for source in sorted(args.directory.glob("*.3mf")):
        optimize(
            source,
            source.with_suffix(".glb"),
        )
