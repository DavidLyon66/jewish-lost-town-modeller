# Structure Tracer

![Structure tracing workflow](../images/trace-structure.svg)

The `trace-structure.py` utility is an interactive OpenCV tool for extracting architectural geometry from photographs. It records named faces, points, known measurements and calibration information in JSON for subsequent 3D modelling.

The original image points are retained as evidence. Metric geometry is derived from the supplied measurements rather than replacing the original trace.

## Running the example

```bash
python trace-structure.py examples/2026-09-18-082930.png
```

The existing `examples/2026-09-18-082930.json` is loaded automatically, allowing tracing to resume. To specify a different JSON file, use `--json path/to/geometry.json`.

## Startup help

![Structure Tracer startup help](../images/trace-structure-help.webp)

The help screen appears at startup. Press **Enter** to continue or **? / F1** to toggle help at any time. Follow prompts in the terminal when entering names and measurements.

## Tracing a structure

![Five-point facade traced over the source photograph](../images/trace-structure-example.webp)

The example shows the front face of the Immaculate Conception Parish Church (Bauan Church), Batangas, Philippines, as identified in the source photograph. The orange outline represents the saved five-point face.

1. Press **N** and enter a name for the face in the terminal.
2. Click the five corners of a gabled front face in order: bottom-left, bottom-right, top-right, roof apex, top-left.
3. Press **Enter** to finish the face.
4. Press **H** and enter the known width and wall height in metres.
5. Press **Z** and enter the building depth in metres.
6. Press **R**, select the face and confirm to save a perspective-corrected façade image.
7. Press **S** to save the geometry as JSON.
8. Press **Q** to quit.

The roof apex height is calculated from the rectified trace. When depth is supplied, an identical rear face can be derived automatically for a gabled front face, unless an explicit rear face is present.

## Keyboard and mouse controls

| Key | Operation |
| --- | --- |
| `N` / `E` | New / select named face |
| Left-click | Add point |
| `U` / right-click | Undo point |
| Enter | Finish face or cancel special capture |
| `D` / `L` | Delete / list shapes |
| `G` / `W` | Trace arched gate / window |
| `H` / `Z` | Known face size / building depth |
| `I` | Add known measurement |
| `K` / `X` | Calibrate / clear calibration |
| `R` | Rectify five-point face and write PNG |
| `M` | Show metric dimensions in terminal |
| `F` | Fit image |
| Mouse wheel / middle-drag | Zoom / pan |
| `S` / `Q` | Save / quit |
| `?` / `F1` | Toggle help |

## Output

The JSON file contains the original image points, named polylines, known measurements, calibration, derived architecture points (metres), rear faces and arched shapes where available. Metric geometry requires suitable known dimensions or calibration.

The **R** command also writes a rectified PNG to the `derived/` directory alongside the source image. The graphical dialog lets you select the face and confirms the saved filename. If no façade image exists for the current faces, quitting prompts for confirmation.

![Facade saved confirmation](../images/trace-structure-facade-saved.webp)

For the supplied example, the output is `examples/derived/2026-09-18-082930-synagogue-face-rectified.png`.

Next: [Structure Builder](build_structure.md) converts the JSON and façade image into a textured GLB.

See [Structure setup](structure-setup.md) and [Architecture geometry](architecture-geometry.md) for the wider modelling workflow.
