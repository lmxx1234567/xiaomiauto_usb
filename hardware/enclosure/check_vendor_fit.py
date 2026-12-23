"""Optional: check bare-carrier CAD clearance with Radxa V1.10 STEP.
Usage: python check_vendor_fit.py '/path/Radxa CM4 IO V1.10.stp'
No installed SoM, SSD, cable, thermal or physical test is implied.
"""
import sys
import cadquery as cq
from enclosure import tray,lid,OFFSET,ZPCB,H,LID_T

board=cq.importers.importStep(sys.argv[1]).val()
part=tray()
top=lid().translate(cq.Vector(0,0,H-LID_T))
bb=part.BoundingBox()
def overlap(a,b):
    return all(getattr(a,d+"min")<getattr(b,d+"max")-1e-4
               and getattr(b,d+"min")<getattr(a,d+"max")-1e-4 for d in "xyz")
hits=[]
for i,s in enumerate(board.Solids()):
    s=s.translate(cq.Vector(OFFSET[0]+3.5,OFFSET[1]+3.5,ZPCB))
    for name,obj in (("tray",part),("lid",top)):
        if not overlap(s.BoundingBox(),obj.BoundingBox()): continue
        other=s.intersect(obj)
        v=other.Volume()
        if v>0.01: hits.append((i,name,round(v,3)))
print("Bare carrier solids:",len(board.Solids()))
print("Intersections > 0.01 mm3:",hits)
if hits: sys.exit(1)
