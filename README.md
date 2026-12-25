# Old Jewish Town Modeller

![Old Jewish Town Modeller — from archival photograph to digital reconstruction](images/jewish-lost-town-modeller.png)

*Illustrative historical townscape and architectural reconstruction workflow.*

An open-source project for reconstructing and analysing historical Jewish architecture, buildings, streets and towns from archival photographs, architectural geometry and known measurements.

The project uses Python, OpenCV, Trimesh and Three.js to turn historical photographs into measurable, editable three-dimensional architectural models.

## Motivation

Many historical Jewish buildings and towns have been destroyed, altered, repurposed or lost through war, displacement and redevelopment. In many cases, photographs, postcards, drawings and historical records remain.

Old Jewish Town Modeller aims to provide practical tools for reconstructing these environments and studying their architectural characteristics. Beyond visual reconstruction, the project seeks to identify recurring geometric patterns, proportions, construction methods and architectural features across different regions and historical periods.

## How it works

![Town modelling data layers](images/data-layers.svg)

The town is described by a single SVG map containing named layers for terrain, ground, water, roads, streets, blocks and building footprints. All layers share a common metric scale and geographical reference. Individual architectural models are linked to their footprints.

See [Layer setup](doc/layer-setup.md) for the technical SVG specification.
See [File storage](doc/file-storage.md) for how Assets are stored in their own structured directory. 

The basic geometric representation is deliberately simple [Architectural geometry](doc/architecture-geometry.md) — layered extrusions, solids and holes, floorplans, roof geometry and rotary extrusions.

Original image coordinates are retained alongside derived metric coordinates. Independently supplied measurements, referred to as *knowns*, provide constraints for reconstructing the building.

The JSON representation is independent of Blender, allowing the same architectural data to be used by other modelling, analysis and visualisation tools.

## Current capabilities

- Interactive tracing of named architectural faces and polylines over photographs.
- Image zooming, panning and editing of previously saved geometry.
- Tracing of arch-topped doors and windows using the project's `torah-gate` and `torah-window` primitives.
- Perspective correction of five-point gabled façades.
- Metric calibration using A4, A3 or custom rectangular references on the architectural plane.
- Recording independent known measurements, including façade width, wall height and building depth.
- Derivation of metric façade coordinates and simple rear-wall geometry.
- Saving and reloading architectural data in JSON format.
- Generation of textured GLB models with embedded façade images.
- Interactive Three.js viewing of GLB models in a browser.
- Generation of Blender Python scripts for constructing simple building shells.

The software is currently experimental. Reconstruction accuracy depends on the quality of the photographs, the supplied measurements and the geometric assumptions used.

## Programs

| Program | Description |
| --- | --- |
| [Structure Tracer](doc/trace_structure.md) | Interactive photographic tracing and metric geometry extraction. |
| [Face to Synagogue](doc/face2synagogue.md) | Interactive parametric geometry Synagogue Reconstruction. |
| [Synagogue Exterior](doc/synagogue-exterior.md) | Interactive Synagogue Exterior Reconstruction. |
| [Structure Builder](doc/build_structure.md) | Generates textured GLB models from architectural JSON. |
| [Asset Viewer](doc/viewasset.md) | Displays GLB models in an interactive Three.js scene. |
| `exportblender.py`   | Converts architectural JSON into a Blender Python script. |
| `examples/` | Sample photograph, architectural JSON and generated models. |

## Getting started - The easy way

Step 1 — Create the environment
```bash
conda create -n townmodeller python=3.12 pip
```

Step 2 — Activate the environment
```bash
conda activate townmodeller
```

Step 3 — Install the requirements
```bash
python -m pip install -r requirements.txt
```

### Run the example

```bash
python trace-structure.py examples/2026-09-18-082930.png
```

Dismiss help with Enter, press **R**, select the saved face and confirm. Save with **S** and quit with **Q**.

To build that now, as a simple structure:

```bash
python build-structure.py examples/2026-09-18-082930.json
```

or to reconfigure it with a known Synagogue style:

```bash
python face2synagogue.py examples/2026-09-18-082930.json
python build-structure.py examples/2026-09-18-082930.json
```

Then:

```bash
python viewasset.py examples/2026-09-18-082930.glb
```

### Without Conda

Use Python 3.12 with desktop GUI support and install the dependencies from the repository root:

```bash
python -m pip install -r requirements.txt
```

The tested requirements are NumPy, OpenCV, Trimesh, Shapely, SciPy and Pillow. Blender is optional for editing or inspecting exported models; `bpy` is not required for GLB generation.

## Development direction

The longer-term objective is to move from individual building reconstruction towards streetscapes and complete historical towns.

Planned and experimental areas include:

- Automatic generation of UV texture atlases using rectified historical façades and supplementary brick, stone and roof textures.
- Parametric reconstruction of repeated doors, windows, arches and other architectural features.
- Multiple photographs contributing to a shared building model.
- DXF interchange with architectural modelling tools.
- Architectural drawings and dimensioned documentation in Blender.
- Three.js visualisation of complete reconstructed towns.
- Comparison of arch geometry, façade proportions, recurring dimensions and possible historical construction modules.
- Reconstruction of historical streets, marketplaces and town layouts.

## Design documentation

The following documents describe the town-modelling architecture and building integration. The SVG layer specification defines the design; the current software capabilities are listed above.

- [Layer setup](doc/layer-setup.md) — technical SVG layer specification, metadata and coordinate matching.
- [Town map setup](doc/map-setup.md) — SVG layers, geographical metadata and town geometry.
- [Structure GLB assets](doc/structure-glb.md) — portable textured structure models and integration with SVG and JSON.
- [Structure setup](doc/structure-setup.md) — individual structure geometry and integration into the town map.
- [Temporal setup](doc/temporal-setup.md) — dated town snapshots, historical feature lifespans and preservation of earlier states.

## Design principles

1. Keep the underlying geometric representation simple and human-readable.
2. Preserve original photographic observations.
3. Store known measurements independently of calculated geometry.
4. Keep the architectural data independent of any particular rendering application.
5. Distinguish observed features from reconstructed or estimated features.
6. Prefer reproducible geometric methods, with computer vision and machine learning added where useful.

## Project status

Early experimental development. The current focus is the reconstruction of individual buildings from photographs, establishing a reliable architectural data format and extending the working photograph-to-textured-GLB pipeline.

Contributions, historical photographs with appropriate reuse permissions, architectural measurements and documented building plans are welcome.

## Licence

A software licence has not yet been selected. Historical photographs and other source materials may have separate copyright or reuse conditions.
