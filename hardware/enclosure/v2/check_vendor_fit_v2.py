#!/usr/bin/env python3
"""Compare the official bare V1.10 STEP and nominal mounting stack with V2.
Usage: python check_vendor_fit_v2.py 'Radxa CM4 IO V1.10.stp'
STEP is vendor datum, PCB bottom z=0. No physical qualification inferred.
"""
import sys
import cadquery as cq
from enclosure_v2 import (
    tray,lid_installed,BOARD_HOLES,PCB_Z,OFFSET,WASHER_T,BOSS_TOP,cyl,
    BOARD_INSERT_OUTER,BOARD_INSERT_L
)

def overlap(a,b):
    return all(getattr(a,d+"min")<getattr(b,d+"max")-1e-4 and getattr(b,d+"min")<getattr(a,d+"max")-1e-4 for d in "xyz")

board=cq.importers.importStep(sys.argv[1]).val()
carrier=[s.translate(cq.Vector(OFFSET[0]+3.5,OFFSET[1]+3.5,PCB_Z)) for s in board.Solids()]
tested=[("tray",tray()),("lid-installed",lid_installed())]
# Nominal mounting stack: 5.0/2.7 mm nylon washers, bottom0.6/top0.5,
# standard M2.5 pan head at 4.7 mm OD ×2 mm; shank below head 6 mm.
# Flush inserts (worst-case highest nominal envelope), nominal outer knurl.
for n,(x,y) in enumerate(BOARD_HOLES,1):
    bottom=cyl(x,y,BOSS_TOP,2.5,WASHER_T).cut(cyl(x,y,BOSS_TOP-.2,1.35,WASHER_T+.4))
    top=cyl(x,y,PCB_Z+1.6,2.5,.5).cut(cyl(x,y,PCB_Z+1.4,1.35,.9))
    head=cyl(x,y,PCB_Z+2.1,2.35,2.)
    shank=cyl(x,y,PCB_Z+2.1-6.,1.25,6.)
    insert=cyl(x,y,BOSS_TOP-BOARD_INSERT_L,BOARD_INSERT_OUTER/2,BOARD_INSERT_L)
    tested += [(f"hole {n} lower washer",bottom),(f"hole {n} upper washer",top),
               (f"hole {n} nominal M2.5 screw",head.fuse(shank)),(f"hole {n} insert envelope",insert)]
hits=[]
for name,obj in tested:
    ob=obj.BoundingBox()
    rows=[]
    for i,s in enumerate(carrier):
        if not overlap(s.BoundingBox(),ob): continue
        v=s.intersect(obj).Volume()
        if v>.01:
            rows.append((i,round(v,3)))
            hits.append((name,i,round(v,3)))
    print(f"{name}: {rows if rows else 'clear'}")
assembly_overlap=tested[0][1].intersect(tested[1][1]).Volume()
print("Final lid vs tray assembled overlap mm^3:",assembly_overlap)
if assembly_overlap>.01: hits.append(("lid-tray assembly",-1,"overlap"))
print("Bare carrier solids:",len(carrier))
print("Intersections > 0.01 mm^3:",hits)
if hits: sys.exit(1)
