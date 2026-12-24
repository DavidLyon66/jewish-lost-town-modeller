#!/usr/bin/env python3
"""Build a simple closed gabled structure GLB from Structure Tracer JSON."""
import argparse
import json
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image


def colour(data, name, dimension, default):
    for known in data.get('knowns', []):
        if known.get('feature') == name and known.get('dimension') == dimension:
            default = known['value']
    value = str(default).lstrip('#')
    if len(value) != 6:
        raise ValueError(f'Invalid {dimension}: {default}')
    return [int(value[i:i+2], 16) for i in (0, 2, 4)] + [255]


def build(data, json_path):
    scene = trimesh.Scene()
    for name, rear in data.get('rear_faces', {}).items():
        front = data['polylines'][name]
        a = np.asarray(front['3d']['vertices_m'], dtype=float)
        b = np.asarray(rear['3d']['vertices_m'], dtype=float)
        if not front.get('closed') or a.shape != (5, 3) or b.shape != (5, 3):
            raise ValueError(f'{name}: expected matching closed five-point gabled faces')
        if not np.isfinite([a, b]).all() or not np.allclose(a[:, :2], b[:, :2]) or not np.allclose(a[:, 2], a[0, 2]) or not np.allclose(b[:, 2], b[0, 2]) or b[0, 2] >= a[0, 2]:
            raise ValueError(f'{name}: expected parallel matching front and rear faces with positive depth')
        vertices = np.vstack([a, b])  # GLB is Y-up, as is tracer geometry.
        faces = [(0, 1, 2), (0, 2, 4), (4, 2, 3),
                 (5, 7, 6), (5, 9, 7), (9, 8, 7)]
        wall = colour(data, name, 'wall-colour', '#c9b28c')
        roof = colour(data, name, 'roof-colour', '#7a6248')
        colours = [wall] * 6
        for i in range(5):
            j = (i + 1) % 5
            faces.extend([(i, i+5, j+5), (i, j+5, j)])
            colours.extend([roof if i in (2, 3) else wall] * 2)
        mesh = trimesh.Trimesh(vertices=vertices, faces=faces, process=False)
        mesh.fix_normals()
        if not mesh.is_volume:
            raise ValueError(f'{name}: generated mesh is not a valid closed volume')
        texture_path = json_path.parent / 'derived' / f'{json_path.stem}-{name}-rectified.png'
        textured = texture_path.is_file()
        groups = [('walls', [i for i in range(len(faces))
                             if i not in (10, 11, 12, 13) and not (textured and i < 3)], wall),
                  ('roof', [10, 11, 12, 13], roof)]
        if textured:
            groups.append(('facade', [0, 1, 2], [255, 255, 255, 255]))
        for label, indices, rgba in groups:
            part = mesh.submesh([indices], append=True)
            material = trimesh.visual.material.PBRMaterial(baseColorFactor=rgba, metallicFactor=0.0, roughnessFactor=0.9)
            uv = None
            if label == 'facade':
                with Image.open(texture_path) as image:
                    material.baseColorTexture = image.convert('RGB')
                lo = a[:, :2].min(axis=0)
                span = np.ptp(a[:, :2], axis=0)
                uv = (part.vertices[:, :2] - lo) / span
                print(f'[texture] {texture_path}')
            part.visual = trimesh.visual.TextureVisuals(uv=uv, material=material)
            scene.add_geometry(part, geom_name=f'{name}-{label}', node_name=f'{name}-{label}')
        if not textured:
            print(f'[texture] not found: {texture_path}; using wall colour')
        print(f'[mesh] {name}: {len(mesh.vertices)} vertices, {len(mesh.faces)} triangles, watertight={mesh.is_watertight}')
        print(f'[size] width {mesh.extents[0]:.4f} m | height {mesh.extents[1]:.4f} m | depth {mesh.extents[2]:.4f} m')
        print(f'[volume] {mesh.volume:.3f} m³')
    if not scene.geometry:
        raise ValueError('No derived rear faces found; save metric geometry and depth in the tracer first')
    return scene


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('json', type=Path, help='Structure Tracer JSON')
    parser.add_argument('-o', '--output', type=Path, help='Output GLB (default: alongside JSON)')
    args = parser.parse_args()
    output = args.output or args.json.with_suffix('.glb')
    try:
        if output.suffix.lower() != '.glb':
            raise ValueError('Output must have a .glb extension')
        data = json.loads(args.json.read_text())
        scene = build(data, args.json)
        scene.export(str(output), file_type='glb')
        print(f'[save] {output}')
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f'error: {exc}\n')


if __name__ == '__main__':
    main()
