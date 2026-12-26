#!/usr/bin/env python3
"""Single-photo footprint tracer. Source pixels are authoritative for photo handles."""
import argparse
import json
import math
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
import cv2
import numpy as np
from shapely.geometry import Polygon

W, H = 560, 420
FREE, ACROSS, DEPTH = "Free", "Across", "Depth"


def write(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    os.replace(tmp, path)


def xy(p):
    if abs(p[2]) < 1e-9:
        raise ValueError("Intersection is at infinity. Choose a nearer reference.")
    result = p[:2]/p[2]
    if not np.isfinite(result).all():
        raise ValueError("Invalid intersection.")
    return result


def line(a,b):
    l = np.cross([*a,1.], [*b,1.])
    if np.linalg.norm(l[:2]) < 1e-7:
        raise ValueError("An edge needs two distinct endpoints.")
    return l / np.linalg.norm(l[:2])


def vanishing(lines):
    p = np.cross(line(*lines[:2]),line(*lines[2:]))
    if np.linalg.norm(p) < 1e-7:
        raise ValueError("Mark two different edges running in the same direction.")
    return p/np.linalg.norm(p)  # homogeneous: parallel image lines are valid


def guided(anchor, point, vp):
    l = np.cross([*anchor,1.],vp)
    n = l[:2]
    if n@n < 1e-16:
        return np.array(point)
    return point - n*(n@point+l[2])/(n@n)


def mapping(s):
    w,d=s["reference_m"]
    q=np.array(s["reference_px"],dtype=np.float32)
    if min(w,d)<=0 or not cv2.isContourConvex(q) or abs(cv2.contourArea(q))<4:
        raise ValueError("Mark four corners around a convex ground rectangle.")
    m=cv2.getPerspectiveTransform(q,np.float32([[0,0],[w,0],[w,d],[0,d]]))
    if not np.isfinite(m).all() or np.linalg.cond(m)>1e12:
        raise ValueError("Ground reference is too narrow or degenerate.")
    return m


def project(points,m):
    a=np.array(points,dtype=float).reshape(-1,2)
    hom=np.column_stack((a,np.ones(len(a)))) @ m.T
    if len(a) and (np.min(abs(hom[:,2]))<1e-8 or np.min(hom[:,2])*np.max(hom[:,2])<0):
        raise ValueError("Footprint crosses the reference plane's horizon.")
    return hom[:,:2]/hom[:,2,None]


def default_state(w,h):
    return dict(version=1,image_size=[w,h],reference_m=[10.,6.],height_m=4.,
        reference_status="estimated",reference_px=[[w*.25,h*.82],[w*.75,h*.82],
        [w*.69,h*.58],[w*.31,h*.58]],guides={},corners=[])


def export(s,out):
    import trimesh
    from shapely import constrained_delaunay_triangles
    pts=project([c["base"] for c in s["corners"]],mapping(s))
    if len(pts)<3:
        raise ValueError("Add at least three corners around the footprint.")
    poly=Polygon(pts)
    if not poly.is_valid or poly.area<.001 or len(set(map(tuple,pts)))!=len(pts):
        raise ValueError("Outline crosses itself, repeats a point or has negligible area.")
    z=s["height_m"]
    if not math.isfinite(z) or z<=0:
        raise ValueError("Wall height must be positive.")
    lookup={tuple(p):i for i,p in enumerate(pts)}
    triangles=[[lookup[v] for v in list(t.exterior.coords)[:3]]
               for t in constrained_delaunay_triangles(poly).geoms]
    mesh=trimesh.creation.extrude_triangulation(pts,np.asarray(triangles),z)
    mesh.apply_transform([[1,0,0,0],[0,0,1,0],[0,-1,0,0],[0,0,0,1]])
    if not mesh.is_volume:
        raise ValueError("Extrusion did not form a closed shell.")
    glb=mesh.export(file_type="glb")
    corners=s["corners"]
    data=dict(version=1,template="photo-footprint",units="m",source_trace="trace.json",
        ground_reference_status=s["reference_status"],height_m=z,
        floorplan=dict(svg="floorplan.svg",outer_boundary_m=pts.tolist(),
                       estimated_vertices=[i for i,c in enumerate(corners) if c["estimated"]]))
    lo=pts.min(axis=0)-.4
    span=np.ptp(pts,axis=0)+.8
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{lo[0]} {lo[1]} {span[0]} {span[1]}" data-metres-per-unit="1">',
         '<g id="floorplan"><polygon fill="#decaac" points="'+' '.join(f'{x},{y}' for x,y in pts)+'"/>']
    for i,(x,y) in enumerate(pts):
        j=(i+1)%len(pts)
        dash=' stroke-dasharray=".2 .15"' if corners[i]["estimated"] or corners[j]["estimated"] else ''
        svg.append(f'<line x1="{x}" y1="{y}" x2="{pts[j,0]}" y2="{pts[j,1]}" stroke="#624832" stroke-width=".06"{dash}/>')
    write(out/'structure.glb',glb)
    write(out/'floorplan.svg',('\n'.join(svg)+'</g></svg>').encode())
    write(out/'structure.json',json.dumps(data,indent=2).encode())


def snap_vertical(gray,p):
    x,y=map(int,p)
    x0,y0=max(x-22,0),max(y-28,0)
    crop=gray[y0:y+29,x0:x+23]
    if min(crop.shape)<8:
        return p
    edges=cv2.Canny(crop,45,135)
    segments=cv2.HoughLinesP(edges,1,np.pi/180,10,minLineLength=10,maxLineGap=4)
    best=8.
    result=p
    for a,b,c,d in ([] if segments is None else segments[:,0]):
        if abs(d-b)<2*abs(c-a) or not min(b,d)-6<=y-y0<=max(b,d)+6:
            continue
        sx=x0+a+(y-y0-b)*(c-a)/(d-b)
        if abs(sx-x)<best:
            best=abs(sx-x)
            result=np.array([sx,p[1]])
    return result


def editor(img,s,out):
    import dearpygui.dearpygui as g
    ih,iw=img.shape[:2]
    gray=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
    fit=min(W/iw,H/ih)
    offset=(np.array([W,H])-fit*np.array([iw,ih]))/2
    selected=0 if s["corners"] else -1
    mode="edit"
    pending=[]
    drag=None
    factor=1.
    origin=np.zeros(2)
    def status(msg):
        g.set_value("status",msg)
    def photo(p):
        return (np.array(p)*fit+offset).tolist()
    def plan(p):
        return (np.array(p)*factor+origin).tolist()
    def drawline(tag,a,b,col,width=1,dashed=False):
        if not dashed:
            g.draw_line(a,b,color=col,thickness=width,parent=tag)
            return
        a,b=np.array(a),np.array(b)
        length=np.linalg.norm(b-a)
        for pos in np.arange(0,min(length,3000),10):
            g.draw_line((a+(b-a)*pos/max(1,length)).tolist(),
                        (a+(b-a)*min(pos+6,length)/max(1,length)).tolist(),color=col,thickness=width,parent=tag)
    def redraw():
        nonlocal factor,origin
        for tag in ("photo","plan"):
            g.delete_item(tag,children_only=True)
        g.draw_image("texture",photo([0,0]),photo([iw,ih]),parent="photo")
        q=s["reference_px"]
        if g.get_value("showref") or mode=="reference":
            for i in range(4):
                drawline("photo",photo(q[i-1]),photo(q[i]),(93,213,238),1)
                g.draw_text(photo(q[i]),str(i+1),color=(93,213,238),parent="photo")
        corners=s["corners"]
        try:
            ground=project([c["base"] for c in corners],mapping(s))
        except ValueError as e:
            status(str(e)); return
        if drag is None or drag[0]!="plan":
            bounds=ground if len(ground)>=2 else np.array([[0,0],s["reference_m"]])
            pixels_per_metre=min((W-70)/max(2,np.ptp(bounds[:,0])),(H-70)/max(2,np.ptp(bounds[:,1])))
            # Positive ground depth points up in the plan view.
            factor=np.array([pixels_per_metre, -pixels_per_metre])
            origin=np.array([W,H])/2-factor*(bounds.max(axis=0)+bounds.min(axis=0))/2
        if len(corners)>=2 and g.get_value("projected"):
            # Camera model for a level extrusion with vertical VP at infinity.
            # A picked base/top pair sets the displacement at its ground depth.
            matrix=np.linalg.inv(mapping(s))
            depths=np.column_stack((ground,np.ones(len(ground)))) @ matrix[2]
            ref=min(s.get("height_anchor",0),len(corners)-1)
            displacement=np.subtract(corners[ref]["top"],corners[ref]["base"])
            predicted=np.array([c["base"] for c in corners])+depths[ref]/depths[:,None]*displacement
            for i,pt in enumerate(predicted):
                drawline("photo",photo(pt),photo(predicted[i-1]),(97,220,255),2)
                drawline("photo",photo(corners[i]["base"]),photo(pt),(97,220,255))
        for i,c in enumerate(corners):
            j=(i+1)%len(corners)
            nxt=corners[j]
            col=(255,194,83) if c["estimated"] or nxt["estimated"] else (96,222,169)
            drawline("plan",plan(ground[i]),plan(ground[j]),col,2,c["estimated"] or nxt["estimated"])
            if g.get_value("wire"):
                for k in ["base","top"]:
                    drawline("photo",photo(c[k]),photo(nxt[k]),col,1)
                drawline("photo",photo(c["base"]),photo(c["top"]),col,2)
            for tag,v in [("plan",plan(ground[i])),("photo",photo(c["base"]))]:
                g.draw_circle(v,5,fill=(255,231,122) if i==selected else col,parent=tag)
                g.draw_text((v[0]+6,v[1]-15),str(i+1),parent=tag)
            if g.get_value("wire"):
                g.draw_circle(photo(c["top"]),4,color=(154,209,255),parent="photo")
        for direction,edges in s["guides"].items():
            for start in (0,2):
                drawline("photo",photo(edges[start]),photo(edges[start+1]),(246,144,225),2)
            if selected>=0 and g.get_value("lock")==direction:
                anchor=corners[selected]["base"]
                vp=vanishing(edges)
                l=np.cross([*anchor,1],vp)
                t=np.array([-l[1],l[0]])/max(1e-12,np.linalg.norm(l[:2]))
                drawline("photo",photo(np.array(anchor)-t*iw),photo(np.array(anchor)+t*iw),(250,147,228))
        for i,v in enumerate(pending):
            g.draw_circle(photo(v),5,color=(95,213,238),parent="photo")
            if i%2: drawline("photo",photo(pending[i-1]),photo(v),(95,213,238),2)
        g.set_value("selected",f"Corner {selected+1} of {len(corners)}" if selected>=0 else "No corners")
        g.set_value("estimated",selected>=0 and corners[selected]["estimated"])
    def setmode(m):
        nonlocal mode
        mode=m
        pending.clear()
        status({"edit":"Drag a dot on either view.", "add":"Click ground corners in perimeter order.",
                "reference":"Click O, width end, opposite corner, depth end on one ground rectangle.",
                ACROSS:"Click both ends of two different parallel across-building edges.",
                DEPTH:"Click both ends of two different parallel depth edges."}[m])
        redraw()
    def command(sender,app_data,action):
        nonlocal selected,mode
        try:
            if action in ("edit","add","reference",ACROSS,DEPTH):
                setmode(action); return
            if action=="anchor" and selected>=0:
                s["height_anchor"]=selected
                status(f"Corner {selected+1} sets the projected wall height on the photograph.")
            if action=="remove" and selected>=0:
                s["height_anchor"]=0
                s["corners"].pop(selected); selected=min(selected,len(s["corners"])-1)
            if action=="estimated" and selected>=0:
                s["corners"][selected]["estimated"]=bool(app_data)
            if action=="dims":
                w,d,z=[g.get_value(k) for k in ("width","depth","height")]
                if min(w,d,z)<=0: raise ValueError("Dimensions must be positive.")
                s.update(reference_m=[w,d],height_m=z,reference_status=g.get_value("quality"))
            if action=="align":
                guides=s["guides"]
                if ACROSS not in guides or DEPTH not in guides:
                    raise ValueError("Mark two edges for each direction first.")
                a,b=[vanishing(guides[k]) for k in (ACROSS,DEPTH)]
                o,x,_,y=map(np.array,s["reference_px"])
                x,y=guided(o,x,a),guided(o,y,b)
                opposite=xy(np.cross(np.cross([*x,1],b),np.cross([*y,1],a)))
                q=np.array([o,x,opposite,y]).tolist()
                mapping(dict(s,reference_px=q)); s["reference_px"]=q
                status("Reference aligned. Check its width and depth against the photograph.")
            if action in ("save","export"):
                write(out/"trace.json",json.dumps(s,indent=2).encode())
                if action=="export": export(s,out)
                status(f"Saved in {out}")
            redraw()
        except (ValueError, OSError, ImportError) as e: status(str(e))
    def mouse(tag):
        return np.array(g.get_mouse_pos(local=False))-g.get_item_rect_min(tag)
    def place(tag,p):
        return (p-offset)/fit if tag=="photo" else project([(p-origin)/factor],np.linalg.inv(mapping(s)))[0]
    def constrain(anchor,v):
        direction=g.get_value("lock")
        if direction==FREE:return v
        guides=s["guides"]
        if direction in guides:vp=vanishing(guides[direction])
        else: vp=np.linalg.inv(mapping(s))[:,0 if direction==ACROSS else 1]
        return guided(anchor,v,vp)
    def press():
        nonlocal selected,drag,mode
        tag=next((k for k in ("photo","plan") if g.is_item_hovered(k)),None)
        if not tag:return
        pos=mouse(tag)
        v=place(tag,pos)
        if tag=="photo" and not (0<=v[0]<iw and 0<=v[1]<ih):return
        if mode in ("reference",ACROSS,DEPTH):
            if tag!="photo":return
            pending.append(v.tolist())
            if len(pending)==4:
                try:
                    if mode=="reference":
                        mapping(dict(s,reference_px=pending)); s["reference_px"]=pending.copy()
                    else:
                        vanishing(pending); s["guides"][mode]=pending.copy()
                    setmode("edit")
                finally:pending.clear()
            redraw();return
        corners=s["corners"]
        if mode=="add":
            if tag=="photo" and g.get_value("snap"):v=snap_vertical(gray,v)
            if corners:v=constrain(corners[-1]["base"],v)
            # Provisional image-space eave handle; user places it on the photo.
            top=v+np.array([0,-ih*.15])
            corners.append(dict(base=v.tolist(),top=top.tolist(),estimated=tag=="plan"))
            selected=len(corners)-1;redraw();return
        candidates=[]
        for i,c in enumerate(corners):
            keys=("base","top") if tag=="photo" and g.get_value("wire") else ("base",)
            for k in keys:
                loc=photo(c[k]) if tag=="photo" else plan(project([c[k]],mapping(s))[0])
                candidates.append((np.linalg.norm(pos-loc),i,k))
        if candidates:
            dist,i,k=min(candidates)
            if dist<=13:
                selected=i
                drag=(tag,i,k,np.array(corners[i][k]))
                redraw()
    def move():
        if drag is None:return
        tag,i,k,anchor=drag
        v=place(tag,np.clip(mouse(tag),[0,0],[W,H]))
        if k=="base":
            if tag=="photo" and g.get_value("snap"):v=snap_vertical(gray,v)
            v=constrain(anchor,v)
        s["corners"][i][k]=v.tolist()
        redraw()
    def button(label,action):
        g.add_button(label=label,callback=command,user_data=action)
    g.create_context()
    try:
        g.configure_app(manual_callback_management=True)
        small=cv2.resize(img,(max(1,round(iw*fit)),max(1,round(ih*fit))),interpolation=cv2.INTER_AREA)
        rgba=cv2.cvtColor(small,cv2.COLOR_BGR2RGBA).astype("float32")/255
        with g.texture_registry():
            g.add_static_texture(small.shape[1],small.shape[0],rgba.ravel(),tag="texture")
        with g.window(tag="main"):
            with g.group(horizontal=True):
                for tag,label in [("photo","Photograph | ground dots and eave handles"),("plan","Plan | dashed edges touch an estimated corner")]:
                    with g.group():
                        g.add_text(label)
                        g.add_drawlist(width=W,height=H,tag=tag)
            with g.group(horizontal=True):
                button("Move","edit");button("Add perimeter points","add");button("Delete selected","remove")
                g.add_text("",tag="selected")
                g.add_checkbox(label="Estimated",tag="estimated",callback=command,user_data="estimated")
                g.add_checkbox(label="Local edge snap",tag="snap")
                g.add_checkbox(label="Wireframe",tag="wire",default_value=True,callback=redraw)
            with g.group(horizontal=True):
                button("Mark ground rectangle","reference")
                for k,label,num in zip(("width","depth","height"),("Width m","Depth m","Wall height m"),[*s["reference_m"],s["height_m"]]):
                    g.add_input_float(label=label,tag=k,width=95,default_value=num,format="%.2f",step=0,callback=command,user_data="dims")
                g.add_combo(["estimated","measured"],default_value=s["reference_status"],tag="quality",width=105,callback=command,user_data="dims")
                g.add_checkbox(label="Show reference",tag="showref",callback=redraw)
            with g.group(horizontal=True):
                button("Mark across guides",ACROSS);button("Mark depth guides",DEPTH)
                button("Fit reference to guides","align")
                g.add_combo([FREE,ACROSS,DEPTH],label="Movement",tag="lock",default_value=FREE,width=100,callback=redraw)
            with g.group(horizontal=True):
                g.add_checkbox(label="Flat roof overlay",tag="projected",default_value=True,callback=redraw)
                button("Use selected height","anchor")
            with g.group(horizontal=True):
                button("Save trace","save");button("Export flat structure","export")
                g.add_text("Drag a ground dot or an eave handle. Select Add for new corners.",tag="status",wrap=780)
        g.create_viewport(title="Trace footprint | Town Modeller",width=1160,height=690)
        g.setup_dearpygui();g.show_viewport();g.set_primary_window("main",True)
        redraw()
        while g.is_dearpygui_running():
            g.run_callbacks(g.get_callback_queue())
            try:
                if g.is_mouse_button_clicked(0):press()
                elif drag and g.is_mouse_button_down(0):move()
                elif drag:drag=None;redraw()
            except (ValueError,np.linalg.LinAlgError) as e:
                status(str(e))
            g.render_dearpygui_frame()
    finally:g.destroy_context()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("photo",type=Path)
    parser.add_argument("--outdir",type=Path)
    parser.add_argument("--export-only",action="store_true")
    args=parser.parse_args()
    img=cv2.imread(str(args.photo))
    if img is None:parser.error("Could not open photograph.")
    out=args.outdir or args.photo.parent/(args.photo.stem+"-footprint")
    out.mkdir(parents=True,exist_ok=True)
    trace=out/"trace.json"
    s=json.loads(trace.read_text()) if trace.exists() else default_state(*img.shape[1::-1])
    if s["image_size"]!=list(img.shape[1::-1]):parser.error("Image dimensions differ from saved trace.")
    if args.export_only:
        export(s,out);print(out/"structure.glb")
    else:editor(img,s,out)


if __name__=="__main__":
    main()
