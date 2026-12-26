#!/usr/bin/env python3
"""Trace four level eaves and a ridge per wing on an existing footprint."""
import argparse
import json
import os
import tempfile
from pathlib import Path

import cv2
import numpy as np

W, H = 550, 380
# Points 0..3 encircle the eaves. Short ends are 0-1 and 3-2.
FACES = [[0,1,4], [1,2,5], [1,5,4], [2,3,5], [3,0,4], [3,4,5]]
EDGES = [(0,1),(1,2),(2,3),(3,0),(4,5),(0,4),(1,4),(2,5),(3,5)]
TAGS = ("photo", "plan")


def transform(points, matrix):
    p = np.asarray(points, float).reshape(-1,2)
    h = np.column_stack((p, np.ones(len(p)))) @ matrix.T
    if np.any(abs(h[:,2]) < 1e-9):
        raise ValueError("Point is on the projection horizon.")
    return h[:,:2]/h[:,2,None]


class Camera:
    """Same parallel-vertical model and height anchor as trace-footprint."""
    def __init__(self, trace):
        w,d = trace["reference_m"]
        plane = np.float32([[0,0],[w,0],[w,d],[0,d]])
        self.ground = cv2.getPerspectiveTransform(plane, np.float32(trace["reference_px"]))
        corners = trace["corners"]
        if not corners:
            raise ValueError("Save a footprint with a base and eave height anchor first.")
        c = corners[trace.get("height_anchor",0)]
        base = transform([c["base"]], np.linalg.inv(self.ground))[0]
        depth = self.ground[2] @ [*base,1.]
        delta = np.subtract(c["top"], c["base"])
        if np.linalg.norm(delta)<1 or trace["height_m"]<=0:
            raise ValueError("The footprint needs a usable reference wall height.")
        self.vertical = delta*depth/trace["height_m"]

    def plane(self, z):
        m = self.ground.copy()
        m[:2,2] += self.vertical*z
        return m

    def unproject(self,p,z):
        return transform([p], np.linalg.inv(self.plane(z)))[0]

    def project(self,xyz):
        return np.array([transform([[x,y]], self.plane(z))[0] for x,y,z in xyz])


def check_eaves(e):
    p = np.asarray(e, np.float32)
    if p.shape != (4,2) or not np.isfinite(p).all() or not cv2.isContourConvex(p) or abs(cv2.contourArea(p)) < .01:
        raise ValueError("Eaves must form a convex four-corner outline in perimeter order.")


def ridge_axis(e):
    a,b,c,d = np.array(e)
    return (a+b)/2, (d+c)/2


def vertices(s):
    e = np.asarray(s["eaves_xy_m"],float)
    check_eaves(e)
    low, high = s["eave_z_m"],s["ridge_z_m"]
    u,v = s["ridge_fractions"]
    if not (0<low<high and np.isfinite(high) and 0<=u<v<=1):
        raise ValueError("Check the section heights and ridge endpoints.")
    start,end = ridge_axis(e)
    ridge = start+np.array([[u],[v]])*(end-start)
    return np.column_stack((np.vstack((e,ridge)),[low]*4+[high]*2))


def section(name,e,low,high):
    obj=dict(name=name, eaves_xy_m=np.asarray(e).tolist(),eave_z_m=low,ridge_z_m=high,
             ridge_fractions=[.16,.84], valleys=[])
    vertices(obj)
    return obj


def tri_point(v, hit):
    return np.array(hit["weights"]) @ v[FACES[hit["triangle"]]]


def pick_surface(v,p,view,camera):
    """Barycentric surface anchor in plan or in the perspective photograph."""
    hits=[]
    for i,indices in enumerate(FACES):
        tri=v[indices]
        q=camera.project(tri) if view=="photo" else tri[:,:2]
        m=np.vstack((q.T,np.ones(3)))
        if abs(np.linalg.det(m))<1e-8: continue
        weights=np.linalg.solve(m,[*p,1])
        if min(weights)<-1e-6: continue
        if view=="photo":
            depths=np.column_stack((tri[:,:2],np.ones(3))) @ camera.ground[2]
            weights=weights/depths
            weights/=sum(weights)
        hits.append((weights @ tri[:,2],dict(triangle=i,weights=weights.tolist())))
    if not hits: raise ValueError("Choose a point on the selected roof surface.")
    return max(hits,key=lambda hit:hit[0])[1]


def atomic(path,payload):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        name=f.name
        try:
            f.write(payload)
            f.close()
            os.replace(name,path)
        finally:
            Path(name).unlink(missing_ok=True)


def save(path,state):
    for s in state["sections"]: vertices(s)
    atomic(path,json.dumps(state,indent=2,allow_nan=False).encode())


def export(path,state):
    import trimesh
    items=state["sections"]
    if not items: raise ValueError("Add a roof section before exporting.")
    body=path.parent/"structure.glb"
    scene=trimesh.load_scene(body) if body.exists() else trimesh.Scene()
    for i,s in enumerate(items):
        v=vertices(s)
        # Outward winding for a counterclockwise footprint.
        faces=np.array(FACES+[[0,2,1],[0,3,2]])
        # Listed upper faces wind along the perimeter towards the ridge.
        if cv2.contourArea(v[:4,:2].astype(np.float32),oriented=True)<0:
            faces=faces[:,::-1]
        xyz=v[:,[0,2,1]].copy()
        xyz[:,2]*=-1
        mesh=trimesh.Trimesh(vertices=xyz,faces=faces,process=False)
        if not mesh.is_volume: raise ValueError(f"Invalid roof volume: {s['name']}")
        mesh.visual.face_colors=[161,93,64,255]
        for idx,t in ((0,0),(3,1)):
            if s["ridge_fractions"][t]==t: mesh.visual.face_colors[idx]=[210,190,161,255]
        scene.add_geometry(mesh,node_name=f"roof-{i+1}",geom_name=f"roof-{i+1}")
    dest=path.parent/("structure-roof.glb" if body.exists() else "roof-only.glb")
    atomic(dest,scene.export(file_type="glb"))
    return dest


def run(photo,trace,cam,path,state):
    import dearpygui.dearpygui as g
    sections=state["sections"]
    active=0 if sections else -1
    mode="move"; pending=[]; drag=None
    scale=1.; center=np.zeros(2)
    ih,iw=photo.shape[:2]; fit=min(W/iw,H/ih)
    pad=(np.array([W,H])-np.array([iw,ih])*fit)/2
    ground=transform([c["base"] for c in trace["corners"]],np.linalg.inv(cam.ground))
    def message(m): g.set_value("msg",m)
    def screen(tag,v):
        q=cam.project(v)*fit+pad if tag=="photo" else v[:,:2]*scale+center
        return q.tolist()
    def source(tag):
        mouse=np.array(g.get_mouse_pos(local=False))-g.get_item_rect_min(tag)
        return (mouse-pad)/fit if tag=="photo" else (mouse-center)/scale
    def plane_point(tag,raw,z):
        return cam.unproject(raw,z) if tag=="photo" else raw
    def select(i):
        nonlocal active
        active=i
        names=[s["name"] for s in sections]
        g.configure_item("wings",items=names)
        g.set_value("wings",names[i] if i>=0 else "")
        if i>=0:
            g.set_value("low",sections[i]["eave_z_m"]);g.set_value("high",sections[i]["ridge_z_m"])
    def draw():
        nonlocal scale,center
        for tag in TAGS:g.delete_item(tag,children_only=True)
        g.draw_image("tex",pad.tolist(),(pad+np.array([iw,ih])*fit).tolist(),parent="photo")
        allxy=[ground]+[np.array(s["eaves_xy_m"]) for s in sections]
        if mode=="new" and pending:allxy.append(np.array(pending))
        if drag is None or drag[0]!="plan":
            pts=np.vstack(allxy);lo=pts.min(axis=0);hi=pts.max(axis=0)
            pixels_per_metre=min((W-54)/max(hi[0]-lo[0],2),(H-48)/max(hi[1]-lo[1],2))
            # Positive ground depth points up in the plan view.
            scale=np.array([pixels_per_metre, -pixels_per_metre])
            center=np.array([W,H])/2-(lo+hi)*scale/2
        for tag in TAGS:
            g.draw_polyline(screen(tag,np.column_stack((ground,np.zeros(len(ground))))),
                            closed=True,color=(150,168,178),parent=tag)
            for i,s in enumerate(sections):
                v=vertices(s);q=screen(tag,v)
                for j,(a,b) in enumerate(EDGES):
                    col=(129,125,111) if i!=active else ((247,189,86) if j<4 else (84,220,206))
                    g.draw_line(q[a],q[b],color=col,thickness=2,parent=tag)
                if i==active:
                    for j,p in enumerate(q):
                        g.draw_circle(p,5,fill=(250,215,153) if j<4 else (81,213,225),parent=tag)
                        g.draw_text((p[0]+5,p[1]-14),str(j+1) if j<4 else ('A','B')[j-4],
                                    color=(255,255,255),parent=tag)
                valleys=list(s["valleys"])
                if mode=="valley" and active==i and pending:valleys.append(pending)
                for pts in valleys:
                    coords=screen(tag,np.array([tri_point(v,hit) for hit in pts]))
                    if len(coords)>1:g.draw_line(*coords,color=(233,128,235),thickness=3,parent=tag)
                    else:g.draw_circle(coords[0],5,color=(233,128,235),parent=tag)
            if mode=="new" and pending:
                q=screen(tag,np.array([[*p,g.get_value("low")] for p in pending]))
                for p in q:g.draw_circle(p,5,fill=(251,212,125),parent=tag)
                if len(q)>1:g.draw_polyline(q,color=(251,212,125),parent=tag)
    def action(sender,app_data,cmd):
        nonlocal mode,drag
        try:
            if cmd=="new":
                mode="new";pending.clear()
                message("Click 1-2 across the first short end, then 3-4 around the far end.")
            elif cmd=="cancel":
                mode="move";pending.clear();message("Move mode.")
            elif cmd=="choose":
                mode="move";pending.clear();select(next(i for i,s in enumerate(sections) if s["name"]==app_data))
            elif cmd=="save":save(path,state);message(f"Saved {path.name}")
            elif cmd=="export":
                dest=export(path,state);save(path,state);message(f"Saved {path.name} and {dest.name}")
            elif cmd=="height":
                lo,hi=g.get_value("low"),g.get_value("high")
                if not 0<lo<hi:raise ValueError("Ridge must be higher than eaves. Heights are above ground.")
                if active>=0 and mode!="new":
                    sections[active].update(eave_z_m=lo,ridge_z_m=hi)
            elif active<0:raise ValueError("Add a section first.")
            elif cmd=="valley":
                mode="valley";pending.clear();message("Click two surface points on this section for a valley guide.")
            elif cmd=="undo-valley":
                if sections[active]["valleys"]:sections[active]["valleys"].pop()
                pending.clear();mode="move"
            elif cmd=="delete":
                sections.pop(active);select(min(active,len(sections)-1));pending.clear();mode="move"
            elif cmd in ("A","B"):
                sections[active]["ridge_fractions"][0 if cmd=="A" else 1]=0. if cmd=="A" else 1.
            draw()
        except (ValueError,OSError,ImportError) as e:message(str(e))
    def press():
        nonlocal mode,drag
        tag=next((v for v in TAGS if g.is_item_hovered(v)),None)
        if tag is None:return
        raw=source(tag)
        if tag=="photo" and not (0<=raw[0]<iw and 0<=raw[1]<ih):return
        if mode=="new":
            p=plane_point(tag,raw,g.get_value("low"))
            axis=g.get_value("axis")
            if pending and axis!="Free":p[1 if axis=="Across" else 0]=pending[-1][1 if axis=="Across" else 0]
            pending.append(p.tolist())
            if len(pending)==4:
                try:
                    n=1
                    while f"Wing {n}" in [s["name"] for s in sections]:n+=1
                    s=section(f"Wing {n}",pending,g.get_value("low"),g.get_value("high"))
                    sections.append(s);select(len(sections)-1);mode="move"
                    message("Drag the cyan ridge endpoints to match the photo.")
                finally:pending.clear()
        elif active>=0:
            s=sections[active];v=vertices(s)
            if mode=="valley":
                pending.append(pick_surface(v,raw,tag,cam))
                if len(pending)==2:
                    s["valleys"].append(pending.copy());pending.clear();mode="move";message("Valley guide recorded.")
            else:
                q=screen(tag,v);mouse=np.array(g.get_mouse_pos(local=False))-g.get_item_rect_min(tag)
                dist=np.linalg.norm(np.array(q)-mouse,axis=1);j=int(dist.argmin())
                if dist[j]<15:drag=(tag,j,v[j,:2].copy())
        draw()
    def move():
        tag,j,anchor=drag;s=sections[active]
        p=plane_point(tag,source(tag),s["eave_z_m"] if j<4 else s["ridge_z_m"])
        if j<4:
            axis=g.get_value("axis")
            if axis!="Free":p[1 if axis=="Across" else 0]=anchor[1 if axis=="Across" else 0]
            e=np.array(s["eaves_xy_m"]);e[j]=p;check_eaves(e);s["eaves_xy_m"]=e.tolist()
        else:
            start,end=ridge_axis(s["eaves_xy_m"]);d=end-start
            t=float((p-start)@d/(d@d));r=s["ridge_fractions"]
            r[j-4]=float(np.clip(t,0,r[1]-.001) if j==4 else np.clip(t,r[0]+.001,1))
        draw()
    def button(label,cmd):g.add_button(label=label,callback=action,user_data=cmd)
    g.create_context()
    try:
        g.configure_app(manual_callback_management=True)
        rgba=cv2.cvtColor(cv2.resize(photo,(round(iw*fit),round(ih*fit))),cv2.COLOR_BGR2RGBA).astype('float32')/255
        with g.texture_registry():g.add_static_texture(rgba.shape[1],rgba.shape[0],rgba.ravel(),tag="tex")
        with g.window(tag="main"):
            with g.group(horizontal=True):
                for tag,label in zip(TAGS,("Photograph | roof overlay","Plan | grey = ground footprint")):
                    with g.group():g.add_text(label);g.add_drawlist(width=W,height=H,tag=tag)
            with g.group(horizontal=True):
                g.add_combo([],tag="wings",width=135,callback=action,user_data="choose")
                button("New section","new");button("Move / cancel","cancel");button("Delete selected section","delete")
                g.add_combo(["Free","Across","Depth"],tag="axis",default_value="Free",label="Eave movement",width=100)
            with g.group(horizontal=True):
                for key,label,val in [("low","Eaves m",trace["height_m"]),("high","Ridge m",trace["height_m"]+2.)]:
                    g.add_input_float(tag=key,label=label,width=140,default_value=val,step=.1,format="%.2f",callback=action,user_data="height")
                button("Gable end A","A");button("Gable end B","B")
            with g.group(horizontal=True):
                button("Mark valley guide","valley");button("Undo valley","undo-valley")
                button("Save roof","save");button("Export GLB","export")
            g.add_text("Drag amber eaves or cyan ridge handles. Save before closing.",tag="msg",wrap=1060)
        select(active);draw()
        g.create_viewport(title="Trace roof | Town Modeller",width=1140,height=610)
        g.setup_dearpygui();g.show_viewport();g.set_primary_window("main",True)
        while g.is_dearpygui_running():
            g.run_callbacks(g.get_callback_queue())
            try:
                if g.is_mouse_button_clicked(0):press()
                elif drag and g.is_mouse_button_down(0):move()
                elif drag:drag=None;draw()
            except (ValueError,np.linalg.LinAlgError) as e:message(str(e))
            g.render_dearpygui_frame()
    finally:g.destroy_context()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("photo",type=Path)
    parser.add_argument("--outdir",type=Path,help="directory containing the footprint trace.json")
    parser.add_argument("--export-only",action="store_true")
    args=parser.parse_args()
    out=args.outdir or args.photo.parent/(args.photo.stem+"-footprint")
    path=out/"roof.json"
    try:
        trace=json.loads((out/"trace.json").read_text())
        state=json.loads(path.read_text()) if path.exists() else dict(version=1,units="m",source_trace="trace.json",sections=[])
        if state.get("version")!=1 or state.get("units")!="m":raise ValueError("Expected version 1 roof.json in metres.")
        for s in state["sections"]:vertices(s)
        if args.export_only:
            print("[save]",export(path,state));return
        photo=cv2.imread(str(args.photo))
        if photo is None or list(photo.shape[1::-1])!=trace["image_size"]:raise ValueError("Open the same photograph used for the footprint.")
        run(photo,trace,Camera(trace),path,state)
    except (OSError,ValueError,IndexError,KeyError,TypeError,ImportError,np.linalg.LinAlgError) as e:
        parser.exit(1,f"error: {e}\n")


if __name__=="__main__":main()
