#!/usr/bin/env python3
"""Parametric prototype tray, vented lid and inexpensive fit gauges (mm).

Run python enclosure.py [output-dir] with CadQuery 2.6+.
All dimensions at board reference, not a validated production drawing.
"""
from pathlib import Path
import sys, json
import cadquery as cq

# PCB datum: (x=long edge from camera end, y=width from data-port edge)
BOARD=(160,90)
HOLES=[(3.50,3.50),(3.49,52.53),(11.00,8.03),(11.00,77.03),(61.50,3.53),(61.50,52.53),(145.00,8.03),(145.00,77.04)]
OFFSET=(8,9)
L,W,H=176,106,34
T=2.4
ZPCB=6
BOSS_OD=5.5
BOSS_ID=2.8
LID_T=2.4
# Body exterior; power/USB cable allowance is explicitly outside it.
CABLE_SIDE=35
CABLE_END=35
LID_PILLARS=[(4.8,4.8),(4.8,W-4.8),(L-4.8,4.8),(L-4.8,W-4.8)]


def box(x,y,z,dx,dy,dz):
    return cq.Workplane("XY").box(dx,dy,dz,centered=(False,False,False)).translate((x,y,z)).val()

def cyl(x,y,z,r,h):
    return cq.Workplane("XY").center(x,y).circle(r).extrude(h).translate((0,0,z)).val()

def unite(shapes):
    return shapes[0].fuse(*shapes[1:]).clean()

def tray():
    # Data-facing long edge and DC end nearly open for port access; no
    # guessed fitted cutouts. Corner posts support the flat lid.
    parts=[box(0,0,0,L,W,T),box(0,W-T,T,L,T,12),
           box(0,0,T,L,T,3),box(0,0,T,T,W,7),
           box(L-T,0,T,T,W,3)]
    for x,y in LID_PILLARS:
        parts.append(cyl(x,y,T,3.6,H-LID_T-T))
    for x,y in HOLES:
        parts.append(cyl(x+OFFSET[0],y+OFFSET[1],T,BOSS_OD/2,ZPCB-T))
    result=unite(parts)
    for x,y in HOLES:
        result=result.cut(cyl(x+OFFSET[0],y+OFFSET[1],0,BOSS_ID/2,ZPCB+1))
    for x,y in LID_PILLARS:
        result=result.cut(cyl(x,y,T+0.5,1.25,H-T))
    # Bottom ventilation under board; keep solid strip under bosses.
    for x in range(25,145,16):
        for y in (26,67):
            result=result.cut(box(x,y,-1,10,6,T+2))
    return result.clean()

def lid():
    # Print flat, grid slots and corner M3 clearance.
    result=box(0,0,0,L,W,LID_T)
    for x,y in LID_PILLARS:
        result=result.cut(cyl(x,y,-1,1.65,LID_T+2))
    for x in range(10,160,12):
        for y in (12,30,48,66,84):
            result=result.cut(box(x,y,-1,7,10,LID_T+2))
    return result.clean()

def gauge(l,w,h,side=0,end=0):
    # Full perimeter open frame, four vertical posts and cross braces at
    # floor. Cables optional allowance represented by outer frame, not
    # claimed cable dimensions.
    t=2.4
    ring=[box(0,0,0,l,t,t),box(0,w-t,0,l,t,t),
          box(0,0,0,t,w,t),box(l-t,0,0,t,w,t),
          box(0,w/2-t/2,0,l,t,t),box(l/2-t/2,0,0,t,w,t)]
    for x in (0,l-7):
        for y in (0,w-7):
            ring.append(box(x,y,t,7,7,h-t))
    if side:
        ring += [box(0,-side,0,l,t,t),box(0,-side,0,t,side,t),
                 box(l-t,-side,0,t,side,t),box(l/2-t/2,-side,0,t,side,t)]
    if end:
        ring += [box(l,0,0,end,t,t),box(l,w-t,0,end,t,t),
                 box(l+end-t,0,0,t,w,t)]
    result=unite(ring)
    # Embossed text avoided, exact outside dimensions retained.
    return result

def describe(shape):
    bb=shape.BoundingBox()
    assert shape.isValid(), "invalid BRep"
    assert len(shape.Solids())==1, "expected one connected solid"
    return {"bbox_mm":[round(bb.xlen,3),round(bb.ylen,3),round(bb.zlen,3)],
            "volume_mm3":round(shape.Volume(),1),
            "approx_filament_g_at_1.24g_cm3":round(shape.Volume()*0.00124,1)}

def main():
    out=Path(sys.argv[1] if len(sys.argv)>1 else "exports"); out.mkdir(parents=True,exist_ok=True)
    models={"cm4_io_tray":tray(),"cm4_io_lid":lid(),
            "fit_cm4_io_body":gauge(L,W,H),
            "fit_cm4_io_with_cable":gauge(L,W,H,CABLE_SIDE,CABLE_END),
            "fit_pi5_side_bay_concept":gauge(120,105,35),
            "fit_future_160x80x25":gauge(160,80,25),
            "fit_future_150x75x20":gauge(150,75,20)}
    metrics={}
    for name,shape in models.items():
        metrics[name]=describe(shape)
        cq.exporters.export(shape,str(out/(name+".stl")),tolerance=0.1,angularTolerance=0.12)
        cq.exporters.export(shape,str(out/(name+".step")))
    (out/"metrics.json").write_text(json.dumps(metrics,indent=2)+"\n")
    print(json.dumps(metrics,indent=2))

if __name__=="__main__":
    main()
