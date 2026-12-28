#!/usr/bin/env python3
"""Optional 30 x 30 mm actual-CAD corner crop to check local clamped joint fit.
Does not represent full tray stiffness or validate durability.
Usage: python make_corner_coupon.py exports
"""
import sys,json
from pathlib import Path
import cadquery as cq
from enclosure_v23 import describe
out=Path(sys.argv[1] if len(sys.argv)>1 else "exports_v23")
m=json.loads((out/"metrics.json").read_text())
for part in ("tray","lid"):
    src=cq.importers.importStep(str(out/f"cm4_io_v23_{part}.step")).val()
    region=cq.Workplane("XY").box(30,30,20,centered=(False,False,False)).val()
    crop=src.intersect(region).clean()
    name=f"cm4_io_v23_corner_{part}_coupon"
    m[name]=describe(crop)
    cq.exporters.export(crop,str(out/(name+".stl")),tolerance=.04,angularTolerance=.1)
    cq.exporters.export(crop,str(out/(name+".step")))
(out/"metrics.json").write_text(json.dumps(m,indent=2)+"\n")
