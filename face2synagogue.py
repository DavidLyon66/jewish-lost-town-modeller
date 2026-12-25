#!/usr/bin/env python3
"""Generate a candidate synagogue floorplan and roof from a traced facade.

Usage:
    python face2synagogue.py examples/2026-09-18-082930.json
    python face2synagogue.py examples/2026-09-18-082930.json --no-gui

The GUI uses Dear PyGui 1.11.1 (also uses the standard 2.x API).
The geometry and SVG export use only Python's standard library.
This is a reconstruction template, not historical identification.
"""
import argparse
from dataclasses import asdict, dataclass
import json
import math
import os
from pathlib import Path
import sys
from xml.etree import ElementTree as ET


@dataclass
class Parameters:
    facade_width: float = 8.42
    facade_eaves: float = 5.87
    facade_height: float = 7.47
    meeting_length: float = 4.0
    hall_width: float = 8.42
    hall_length: float = 16.79  # straight section, excludes rounded end
    hall_eaves: float = 5.87
    hall_height: float = 7.47
    end_radius: float = 4.21
    end_segments: int = 1  # one = smooth circular arc


def initial_parameters(data):
    """Read metric values from trace-structure JSON, never image pixels."""
    faces = data.get("polylines", {})
    name = "synagogue-face" if "synagogue-face" in faces else next(
        (n for n, f in faces.items() if f.get("architecture_points")), None)
    face = faces.get(name, {})
    points = face.get("architecture_points", [])
    if not points:
        points = [v[:2] for v in face.get("3d", {}).get("vertices_m", [])]
    knowns = {(k.get("feature"), k.get("dimension")): k.get("value")
              for k in data.get("knowns", []) if k.get("unit") == "m"}
    p = Parameters()
    if points:
        p.facade_width = max(v[0] for v in points) - min(v[0] for v in points)
        base = min(v[1] for v in points)
        p.facade_height = max(v[1] for v in points) - base
        # Standard traced gable order is bottom-L, bottom-R, eaves-R,
        # ridge, eaves-L. Other profiles use a conservative default.
        p.facade_eaves = (min(points[2][1], points[4][1]) - base
                          if len(points) == 5 else p.facade_height * .8)
    p.facade_width = float(knowns.get((name, "width"), p.facade_width))
    p.facade_eaves = float(knowns.get((name, "wall-height"), p.facade_eaves))
    p.facade_height = max(p.facade_height, p.facade_eaves)
    p.hall_width = p.facade_width
    p.hall_eaves = p.facade_eaves
    p.hall_height = p.facade_height
    p.end_radius = p.hall_width / 2
    rear = data.get("rear_faces", {}).get(name, {})
    depth = float(knowns.get(("building", "depth"), rear.get("depth_m", 25)))
    p.hall_length = max(1.0, depth - p.meeting_length - p.end_radius)
    return p, name


def geometry(p):
    """Return footprint and roof graph in metres: x across, y along, z up."""
    for key, value in asdict(p).items():
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"{key.replace('_', ' ')} must be positive.")
    if p.hall_width > p.facade_width:
        raise ValueError("Hall width cannot exceed facade width in this template.")
    if p.end_radius < p.hall_width / 2:
        raise ValueError("End radius must be at least half the hall width.")
    if p.facade_height < p.facade_eaves or p.hall_height < p.hall_eaves:
        raise ValueError("Ridge height cannot be below eaves height.")
    if not isinstance(p.end_segments, int) or not 1 <= p.end_segments <= 64:
        raise ValueError("Use 1 (smooth) or 2–64 segments.")

    a, b = p.facade_width / 2, p.hall_width / 2
    y1 = p.meeting_length
    y2 = y1 + p.hall_length
    r = p.end_radius
    # Circular segment spanning the full hall width. With radius = half
    # the width this is a semicircle; a larger radius gives a shallower end.
    angle = math.asin(b / r)
    cy = y2 - math.sqrt(max(0, r*r - b*b))
    n = 48 if p.end_segments == 1 else p.end_segments
    arc = [(r * math.sin(angle - 2 * angle * i/n),
            cy + r * math.cos(angle - 2 * angle * i/n))
           for i in range(n+1)]
    arc[0], arc[-1] = (b, y2), (-b, y2)
    # Remove zero-length edges when both sections are equally wide.
    def unique_adjacent(points):
        return [v for i, v in enumerate(points)
                if i == 0 or v != points[i-1]]
    outline = unique_adjacent([(-a, 0), (a, 0), (a, y1), (b, y1),
                               *arc, (-b, y1), (-a, y1)])
    meeting = [(-a, 0), (a, 0), (a, y1), (-a, y1)]
    hall = [(-b, y1), (b, y1), *arc]
    area = abs(sum(x1*y2_ - x2*y1_ for (x1,y1_), (x2,y2_) in
                   zip(outline, outline[1:] + outline[:1]))) / 2
    depth = max(y for x, y in outline)
    def point(xy, height):
        return [*xy, height]
    def line(a_, b_, z1, z2=None):
        return [point(a_, z1), point(b_, z1 if z2 is None else z2)]

    roof = {
        "eaves": [
            *[line(meeting[i], meeting[(i+1)%4], p.facade_eaves)
              for i in range(4)],
            *[line(hall[i], hall[(i+1)%len(hall)], p.hall_eaves)
              for i in range(len(hall))],
        ],
        "ridges": [
            line((0, 0), (0, y1), p.facade_height),
            line((0, y1), (0, y2), p.hall_height),
        ],
        "hips": [line((0, y2), arc[0], p.hall_height, p.hall_eaves),
                 line((0, y2), arc[-1], p.hall_height, p.hall_eaves)],
    }
    return dict(outline=outline, meeting=meeting, hall=hall, arc=arc,
                division=[(-b, y1), (b, y1)], roof=roof, depth=depth,
                area=area, curved_end_depth=depth-y2)


def write_svg(path, p, g, roof=False):
    # One drawing unit is one metre; same viewBox for both drawings.
    w, d = p.facade_width, g["depth"]
    margin = .6
    root = ET.Element("svg", xmlns="http://www.w3.org/2000/svg",
                      viewBox=f"{-w/2-margin:.6f} {-margin} {w+2*margin:.6f} {d+2*margin:.6f}",
                      width="600", **{"data-units": "m", "data-meters-per-unit": "1"})
    ET.SubElement(root, "title").text = "Roof plan" if roof else "Floorplan"
    ET.SubElement(root, "metadata").text = json.dumps({
        "units": "m", "origin": "centre of facade at ground level",
        "axes": {"x": "across facade", "y": "away from facade", "z": "up"},
        "template": "candidate-synagogue", "parameters": asdict(p)})
    def group(name):
        return ET.SubElement(root, "g", id=name)
    def poly(parent, pts, **attrs):
        ET.SubElement(parent, "polygon", points=" ".join(
            f"{x:.9f},{y:.9f}" for x,y in pts), **attrs)
    def segment(parent, a, b, **attrs):
        ET.SubElement(parent, "line", x1=f"{a[0]:.9f}", y1=f"{a[1]:.9f}",
                      x2=f"{b[0]:.9f}", y2=f"{b[1]:.9f}", **attrs)
    if not roof:
        floors = group("floors")
        poly(floors, g["meeting"], fill="#d6b991", id="meeting-area")
        poly(floors, g["hall"], fill="#e8dac0", id="main-hall")
        poly(group("external-walls"), g["outline"], fill="none",
             stroke="#544536", **{"stroke-width": ".07", "data-role": "outer-boundary"})
        segment(group("zone-divisions"), *g["division"], stroke="#866e51",
                **{"stroke-width": ".04", "stroke-dasharray": ".2 .12"})
    else:
        poly(group("roof-surfaces"), g["outline"], fill="#bc8b69")
        colors = {"eaves": "#654632", "ridges": "#4a2b20", "hips": "#79513b"}
        for key, lines in g["roof"].items():
            lyr = group(key)
            for a, b in lines:
                segment(lyr, a, b, stroke=colors[key], **{
                    "stroke-width": ".08" if key == "ridges" else ".04",
                    "data-z-start": f"{a[2]:.9f}", "data-z-end": f"{b[2]:.9f}"})
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def export(source, output, face, p):
    g = geometry(p)
    if source.resolve() == (output / "structure.json").resolve():
        raise ValueError("Output would overwrite the source trace. Choose another --outdir.")
    output.mkdir(parents=True, exist_ok=True)
    write_svg(output / "floorplan.svg", p, g)
    write_svg(output / "roof.svg", p, g, roof=True)
    manifest = {
        "version": 1, "template": "candidate-synagogue", "units": "m",
        "source_trace": os.path.relpath(source.resolve(), output.resolve()), "source_face": face,
        "status": "hypothetical reconstruction",
        "coordinate_system": {"origin": "facade centre at ground level",
                              "x": "across facade", "y": "away from facade", "z": "up"},
        "parameters": asdict(p),
        "dimensions": {"width": p.facade_width, "depth": g["depth"],
                       "height": max(p.facade_height, p.hall_height),
                       "footprint_area_m2": g["area"]},
        "floorplan": {"svg": "floorplan.svg", "outer_boundary_m": g["outline"],
                      "meeting_area_m": g["meeting"], "main_hall_m": g["hall"],
                      "zone_division_m": g["division"]},
        "roof": {"svg": "roof.svg", "type": "two-gables-with-rounded-end",
                 "lines_m": g["roof"]},
        "notes": ["Hall dimensions and historical use are not established by the facade.",
                  "External walls describe the outside boundary, not wall thickness.",
                  "Roof lines describe two roof sections; joins and mesh generation are not implemented."],
    }
    (output / "structure.json").write_text(json.dumps(manifest, indent=2)+"\n",
                                           encoding="utf-8")
    for name in ("floorplan.svg", "roof.svg", "structure.json"):
        print(f"[save] {output / name}")
    return g


FIELDS = [
    ("facade_width", "Facade width (m)"),
    ("facade_eaves", "Facade eaves height (m)"),
    ("facade_height", "Facade total height (m)"),
    ("meeting_length", "Meeting-area length (m)"),
    ("hall_width", "Hall outer width (m)"),
    ("hall_length", "Hall straight length (m)"),
    ("hall_eaves", "Hall eaves height (m)"),
    ("hall_height", "Hall total height (m)"),
    ("end_radius", "Rounded end radius (m)"),
    ("end_segments", "End segments (1 = smooth)"),
]


def gui(source, output, face, defaults):
    import dearpygui.dearpygui as dpg
    p = defaults
    dpg.create_context()
    try:
        dpg.create_viewport(title="Face to Synagogue | Town Modeller",
                            width=1150, height=760)
        def update(sender=None, app_data=None, user_data=None):
            nonlocal p
            dpg.delete_item("preview", children_only=True)
            try:
                p = Parameters(**{key: dpg.get_value(key) for key, _ in FIELDS})
                g = geometry(p)
            except ValueError as e:
                dpg.set_value("status", str(e))
                dpg.configure_item("save", enabled=False)
                return
            dpg.configure_item("save", enabled=True)
            dpg.set_value("status", f"Overall depth: {g['depth']:.2f} m\n"
                          f"Footprint area: {g['area']:.2f} m²\n"
                          f"Rounded end depth: {g['curved_end_depth']:.2f} m")
            # Same scale and orientation for both live drawings, facade at left.
            scale = min(640/max(g["depth"], .1), 226/p.facade_width)
            def xy(v, center):
                return (42 + v[1]*scale, center + v[0]*scale)
            def polygon(points, center, fill):
                dpg.draw_polygon([xy(v, center) for v in points], parent="preview",
                                 color=(145, 115, 88, 255), fill=fill, thickness=2)
            def segment(a,b,center,color,thick=2):
                dpg.draw_line(xy(a, center), xy(b, center), parent="preview",
                              color=color, thickness=thick)
            def label(x,y,s, color=(212,220,230,255), size=15):
                dpg.draw_text((x,y), s, parent="preview", color=color, size=size)
            label(14, 8, "FLOORPLAN", size=19)
            polygon(g["meeting"], 157, (195,162,116,255))
            polygon(g["hall"], 157, (221,204,173,255))
            segment(*g["division"], 157, (123,95,64,255))
            segment(g["outline"][0], g["outline"][1],157,(255,217,128,255),4)
            label(42, 283, "Facade / entrance", (255,217,128,255))
            label(245, 283, f"Meeting area {p.meeting_length:.2f} m")
            label(460, 283, f"Main hall {p.hall_length:.2f} m")
            label(14, 330, "ROOF PLAN", size=19)
            polygon(g["meeting"], 478, (145,103,81,255))
            polygon(g["hall"], 478, (145,103,81,255))
            for key, lines in g["roof"].items():
                for a,b in lines:
                    segment(a,b,478,(249,205,148,255) if key=="ridges" else
                            (210,173,141,255),3 if key=="ridges" else 1)
            label(42, 607, f"Facade ridge {p.facade_height:.2f} m")
            label(338, 607, f"Hall ridge {p.hall_height:.2f} m")
        def save(sender=None, app_data=None, user_data=None):
            try:
                export(source, output, face, p)
                dpg.set_value("notice", "Saved floorplan.svg, roof.svg\nand structure.json")
            except (ValueError, OSError) as e:
                dpg.set_value("notice", f"Save failed: {e}")
        def reset(sender=None, app_data=None, user_data=None):
            for key,_ in FIELDS:
                dpg.set_value(key, getattr(defaults,key))
            update()
        def semicircle(sender=None, app_data=None, user_data=None):
            dpg.set_value("end_radius", dpg.get_value("hall_width")/2)
            update()
        with dpg.window(tag="main", label="Face to Synagogue"):
            dpg.add_text(source.name)
            dpg.add_text("Candidate geometry — adjust dimensions to test a reconstruction.",
                         color=(165,180,195))
            with dpg.group(horizontal=True):
                with dpg.child_window(width=355, height=-1, border=True):
                    for key, label in FIELDS:
                        dpg.add_text(label)
                        if key == "end_segments":
                            dpg.add_input_int(tag=key, default_value=getattr(defaults,key),
                                              min_value=1, max_value=64, min_clamped=True,
                                              max_clamped=True, callback=update, width=285)
                        else:
                            dpg.add_input_float(tag=key, default_value=getattr(defaults,key),
                                                format="%.3f", step=.1, step_fast=1,
                                                callback=update, width=285)
                    with dpg.group(horizontal=True):
                        dpg.add_button(label="Semicircular end", callback=semicircle)
                        dpg.add_button(label="Reset", callback=reset)
                    dpg.add_separator()
                    dpg.add_text("", tag="status", wrap=327)
                    dpg.add_button(label="Save SVG + JSON", tag="save", callback=save)
                    dpg.add_text("", tag="notice", wrap=327)
                    dpg.add_text(str(output), wrap=327, color=(160,170,180))
                with dpg.child_window(width=-1, height=-1, border=True):
                    dpg.add_drawlist(width=720, height=644, tag="preview")
        update()
        dpg.setup_dearpygui()
        dpg.show_viewport()
        dpg.set_primary_window("main", True)
        dpg.start_dearpygui()
    finally:
        dpg.destroy_context()


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("trace", type=Path, help="trace-structure JSON")
    parser.add_argument("--outdir", type=Path, help="output directory for SVG and JSON")
    parser.add_argument("--no-gui", action="store_true", help="export defaults without Dear PyGui")
    args = parser.parse_args()
    try:
        data = json.loads(args.trace.read_text(encoding="utf-8"))
        p, face = initial_parameters(data)
        if not face:
            print("[warning] No named metric facade found; using template defaults.")
        out = args.outdir or args.trace.parent / "derived" / (args.trace.stem + "-synagogue")
        print(f"[source] {args.trace} | facade: {face or 'template defaults'}")
        if args.no_gui:
            g = export(args.trace, out, face, p)
            print(f"[size] {p.facade_width:.2f} x {g['depth']:.2f} m; {g['area']:.2f} m²")
        else:
            gui(args.trace, out, face, p)
    except (OSError, ValueError, TypeError, KeyError, ImportError) as e:
        print(f"[error] {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
