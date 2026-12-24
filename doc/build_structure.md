# Structure Builder

![JSON and facade to GLB workflow](../images/build-structure.svg)

`build-structure.py` converts metric architectural JSON into a portable GLB model using Trimesh. A matching rectified façade image is automatically embedded as a texture. Blender is not required.

## Running the example

Activate the environment and install the current requirements if necessary:

```bash
conda activate townmodeller
python -m pip install -r requirements.txt
```

First generate the façade using [Structure Tracer](trace_structure.md) (press R, select the face and confirm). Then run:

```bash
python build-structure.py examples/2026-09-18-082930.json
```

## Input and output

```text
examples/
├── 2026-09-18-082930.json
├── 2026-09-18-082930.glb
└── derived/
    └── 2026-09-18-082930-synagogue-face-rectified.png
```

The JSON and PNG are inputs; the GLB is the generated output. The PNG is embedded in the GLB, so no separate texture file is needed for viewing it.

## Successful test output

```text
[texture] examples/derived/2026-09-18-082930-synagogue-face-rectified.png
[mesh] synagogue-face: 10 vertices, 16 triangles, watertight=True
[size] width 8.4200 m | height 7.4681 m | depth 25.0000 m
[volume] 1404.014 m³
[save] examples/2026-09-18-082930.glb
```

The watertight check and volume refer to the underlying construction mesh. The dimensions are derived from the supplied geometry, not independently verified survey measurements.

## Viewing the model

![Generated textured GLB imported into Blender](../images/build-structure-blender.webp)

In Blender, use **File → Import → glTF 2.0**, select the GLB and switch to Material Preview to see the façade texture.

Alternatively, use the [Asset Viewer](viewasset.md):

```bash
python viewasset.py examples/2026-09-18-082930.glb
```

## Current scope

The first version constructs a simple shell from matching five-point gabled faces. The front is textured; the other surfaces use plain colours. Doors and windows in the photograph are not geometric openings. Without a matching façade image the model can still be generated without that texture.
