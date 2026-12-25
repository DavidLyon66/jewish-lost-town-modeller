# Synagogue exterior

![Side elevation editor, textured model and a diagram showing equal spacing between arched windows](../images/synagogue-exterior-workflow.png)

Use `synagogue-exterior.py` after [Face to Synagogue](face2synagogue.md) to place matching rows of arched windows on the two straight main-hall walls and choose the wall and roof finishes. The traced photograph supplies the façade. The exterior settings describe the proposed reconstruction.

## Set the window row

![Exterior editor showing three arched windows per side, their dimensions and the selected finishes](../images/synagogue-exterior-editor.webp)

From the project root, activate the modelling environment and open the generated structure. On Bodhi Linux, use your local `source bodhi-setup.sh` launcher if required.

```bash
conda activate townmodeller
model_dir=examples/derived/2026-09-18-082930-synagogue
python synagogue-exterior.py "$model_dir/structure.json"
```

The preview shows one straight side of the main hall. To reproduce the example, use these settings:

| Control | Example | What it sets |
| --- | --- | --- |
| Windows per side | 3 | Three windows on each wall, six in total. Use the buttons to step by three, type another count, or enter zero for a blank wall. |
| Window width | 1.20 m | Outer width including the surround. |
| Window height to crown | 2.20 m | Distance from the sill to the top of the arch. |
| Sill above ground | 1.10 m | Height of the bottom edge. The example crown sits 3.30 m above ground. |
| Wall finish | Render | Select Render for the smooth plaster finish shown. |
| Roof finish | Tile | Choose Tile or Metal. |
| Roof colour | `#a45739` | Enter a six-digit hex colour. The swatch previews it. |

The editor spaces the row automatically. On a 12 m wall, three 1.20 m windows leave 8.40 m to divide into four 2.10 m gaps. If the row is too wide or a crown reaches the eaves, adjust the dimensions until **Save exterior** becomes available.

Click **Save exterior**. The editor writes `exterior.json` beside `structure.json` and loads those settings next time you open the same structure.

## Build and inspect the exterior

![Three.js view showing the photographic façade, rendered side wall with three arched windows and terracotta-coloured roof](../images/synagogue-exterior-model.webp)

In the same terminal, build the GLB and open it in the viewer:

```bash
python build-structure.py "$model_dir/structure.json" -o "$model_dir/exterior.glb"
python viewasset.py "$model_dir/exterior.glb"
```

The builder reads the adjacent `exterior.json`. For this example it reports:

```text
[exterior] 3 windows per side | Render walls | Tile roof #a45739
```

Rotate from the photographed façade toward the long wall to check the sill height, spacing and material scale. The arched glazing and surrounds are shallow panels on the wall surface. The rendered walls have a uniform finish, and the roof tile pattern repeats at a fixed scale in metres.

To try a different finish or window count, reopen the editor, save and rebuild. The output name `exterior.glb` lets you compare the result with the original `structure.glb`.
