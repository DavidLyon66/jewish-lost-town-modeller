# Face to Synagogue

![From a measured façade through the floorplan editor to a textured GLB in Three.js](../images/face2synagogue-workflow.png)

`face2synagogue.py` opens a metric façade trace in a Dear PyGui editor. Use it to try a floorplan behind the photographed wall, inspect the roof lines and save a candidate layout. The façade dimensions come from the trace. The meeting area, hall and rounded end represent the reconstruction being tested.

## Read the floorplan

![Dimensioned floorplan showing the façade width, meeting area, main hall and rounded end](../images/face2synagogue-floorplan.svg)

Read the drawing from left to right. The short edge on the left is the traced façade. Its width sets the width of the meeting area. The **meeting-area length** sets the distance from that façade to the start of the hall. **Hall outer width** can equal the façade width or be smaller to create a step on both sides. **Hall straight length** ends where the curved or faceted end begins.

## Adjust and save a layout

![Dear PyGui editor with dimensions on the left and live floorplan and roof previews on the right](../images/face2synagogue-editor.webp)

From the project root, activate the project environment and open the sample trace.

```bash
conda activate townmodeller
python face2synagogue.py examples/2026-09-18-082930.json
```

The screenshot shows the starting layout. The meeting area and hall are both 8.42 m wide. The 4 m meeting area, 16.79 m straight hall and 4.21 m semicircular end give an overall depth of 25 m.

To reproduce the stepped model pictured below:

1. Keep **Facade width** at 8.42 m and **Meeting-area length** at 4 m.
2. Set **Hall outer width** to 6.5 m and **Hall straight length** to 12 m. Watch the shoulders appear behind the meeting area.
3. Set **Hall eaves height** to 6.5 m. Keep **Hall total height** at about 7.468 m. Both heights are measured from ground level.
4. Click **Semicircular end** to set the radius to half the hall width (3.25 m). Set **End segments** to 5 for the five-sided end. A value of 1 gives a smooth-looking curve.
5. Check the footprint and ridge lines in the previews. The five straight segments produce an overall depth of about 19.09 m. Click **Save SVG + JSON**.

For this example the editor writes three files into `examples/derived/2026-09-18-082930-synagogue/`:

| File | Contents |
| --- | --- |
| `floorplan.svg` | Meeting area, hall and outer boundary in plan view. |
| `roof.svg` | Eaves, ridges and hips on the same drawing coordinates as the floorplan. |
| `structure.json` | Dimensions, footprint points, roof lines and a reference to the source trace. This is the GLB builder input. |

## Build and inspect the structure

![Three.js view of the textured façade, wider meeting area, stepped hall and faceted end](../images/face2synagogue-model.webp)

Run the builder against the saved layout, then open its GLB in the viewer.

```bash
model_dir=examples/derived/2026-09-18-082930-synagogue
python build-structure.py "$model_dir/structure.json"
python viewasset.py "$model_dir/structure.glb"
```

Start at the façade to check the photograph, then rotate toward the side to inspect the step between the two roof sections and the facets at the far end. To try another proportion, change it in the editor, save and rebuild.

If the façade appears as a solid colour, check the builder’s `[texture]` message. In `trace-structure.py`, press **R** and select the named façade to write the perspective-rectified image. For this sample the expected file is `examples/derived/2026-09-18-082930-synagogue-face-rectified.png`. Run the builder again after the image has been written.
