# Asset Viewer

![Textured structure displayed in Three.js](../images/viewasset-example.webp)

`viewasset.py` opens a GLB asset in an interactive Three.js scene in the web browser. It provides a quick way to inspect a generated model without opening Blender.

## Running the example

From the repository root, with the `townmodeller` environment active:

```bash
python viewasset.py examples/2026-09-18-082930.glb
```

The program opens a browser tab using a local HTTP address. Keep the program running while viewing the asset.

## Viewing controls

- Drag to orbit the model.
- Scroll to zoom.
- Use **Reset camera** to restore the initial view.

The embedded façade texture is loaded directly from the GLB. The grid provides a visual reference for inspecting the structure.

## Related programs

[Structure Tracer](trace_structure.md) creates the geometry JSON and façade image. [Structure Builder](build_structure.md) generates the GLB displayed here.
