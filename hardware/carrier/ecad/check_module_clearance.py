"""Nominal CM4 V1.20 underside envelope screen against saved carrier CAD.

Supply the manufacturer's STEP extracted from its unmodified V1.20 archive.
Uses conservative projected footprint bounding rectangles, not exact
assembled solid interference or tolerance qualification. No vendor model is
distributed with this script. Run with system Python, pcbnew and FreeCAD Part.
"""
import argparse
from pathlib import Path
import sys
import pcbnew as p
try:
    import FreeCAD, Part
except ImportError:
    sys.path.append("/usr/lib/freecad/lib")
    import FreeCAD, Part

parser=argparse.ArgumentParser()
parser.add_argument("module_step",type=Path)
args=parser.parse_args()
module=Part.read(str(args.module_step))
pcb=p.LoadBoard(str(Path(__file__).with_name("carrier.kicad_pcb")))
# Rigid XY registration. Manufacturer STEP top is +Z, KiCad top is viewed
# with +Y downward. Match the three actual B2B mating connector centroids.
def center(q):
    return (q.XMin+q.XMax)/2,(q.YMin+q.YMax)/2
connectors=[s.BoundBox for s in module.Solids if
    -1.2<s.BoundBox.ZMin< -1.0 and
    20<max(s.BoundBox.XLength,s.BoundBox.YLength)<23 and
    2<min(s.BoundBox.XLength,s.BoundBox.YLength)<4]
assert len(connectors)==3
j3=next(q for q in connectors if q.XLength>20)
j1=max((q for q in connectors if q.YLength>20),key=lambda q:center(q)[0])
j2=min((q for q in connectors if q.YLength>20),key=lambda q:center(q)[0])
def pos(ref):
    a=pcb.FindFootprintByReference(ref).GetPosition()
    return p.ToMM(a.x)-100,p.ToMM(a.y)-100
offset_x=pos("J3")[0]+center(j3)[1]
offset_y=pos("J1")[1]+center(j1)[0]
def transform(x,y):return offset_x-y,offset_y-x
for ref,q in (("J1",j1),("J2",j2),("J3",j3)):
    xy=transform(*center(q))
    assert max(abs(a-b) for a,b in zip(xy,pos(ref)))<.015,(ref,xy,pos(ref))
# Check alignment separately using four actual board hole circles.
board=max(module.Solids,key=lambda s:s.Volume)
holes=set()
for e in board.Edges:
    c=e.Curve
    if hasattr(c,"Radius") and abs(c.Radius-1.3)<1e-4:
        holes.add(tuple(round(a,5) for a in transform(c.Center.x,c.Center.y)))
assert len(holes)==4
for ref in ("H1","H2","H3","H4"):
    x,y=pos(ref)
    assert min(((x-a)**2+(y-b)**2)**.5 for a,b in holes)<.11,(ref,holes)
def rectangle(q):
    return (offset_x-q.YMax,offset_x-q.YMin,offset_y-q.XMax,offset_y-q.XMin)
bounds=rectangle(board.BoundBox)
obstacles=[(*rectangle(s.BoundBox),-s.BoundBox.ZMin)
           for s in module.Solids if s.BoundBox.ZMin<-.01]
def overlap(a,b):
    return a[0]<b[1] and a[1]>b[0] and a[2]<b[3] and a[3]>b[2]
# 0.65mm assembled 0402 envelope and 0.25mm combined clearance/tolerance
# reservation are conservative design assumptions, not vendor guarantees.
# Require all taller parts to be moved fully outside the module projection.
allowed={f"R{n}" for n in (1,2,3,4,5,6)}|{f"C{n}" for n in (1,2,3,4)}
seen=set()
for f in pcb.GetFootprints():
    ref=f.GetReference()
    if f.GetLayer()!=p.F_Cu or ref in {"J1","J2","J3","H1","H2","H3","H4"}:continue
    q=f.GetBoundingBox(False,False)
    rect=(p.ToMM(q.GetX())-100-.1,p.ToMM(q.GetRight())-100+.1,
          p.ToMM(q.GetY())-100-.1,p.ToMM(q.GetBottom())-100+.1)
    if not overlap(rect,bounds): continue
    assert ref in allowed,("unapproved part beneath module projection",ref)
    seen.add(ref)
    depth=max((o[4] for o in obstacles if overlap(rect,o)),default=0.)
    clearance=1.5-depth
    margin=clearance-.65-.25
    print(ref,"nominal available",round(clearance,3),"mm; screened margin",round(margin,3),"mm")
    assert margin>=.099,(ref,margin)
assert seen==allowed,(seen,allowed)
print("Exact three connector centroids and separate four-hole registration passed.")
print("Nominal bounding-rectangle screen only; verify assembled part heights, "
      "solder, module/PCB bow, connector mating tolerance, tenting and clearance.")
