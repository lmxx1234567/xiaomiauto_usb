#!/usr/bin/env python3
"""Validate geometry-only 3MF content and V2.2 critical assembly invariants."""
import hashlib,json,math,sys,struct,zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

out=Path(sys.argv[1] if len(sys.argv)>1 else "exports")
m=json.loads((out/"metrics.json").read_text())
layout=json.loads((out/"layout.json").read_text())
slots={tuple(v) for v in layout["lid_vents"]}
assert len(slots)==68 and {(v[2],v[3]) for v in slots}=={(20.,4.5)}
assert slots=={(176-x,y,l,w) for x,y,l,w in slots}=={(x,106-y,l,w) for x,y,l,w in slots}
assert len(layout["floor_vents"])==38
assert math.isclose(layout["H_mm"],38.4)
assert layout["pad_top_mm"]==layout["lid_pad_thickness_mm"]==3.4
assert layout["corner_washer_od_mm"]==9
assert layout["corner_washer_thickness_mm"]==.8
assert math.isclose(layout["corner_screw_length_mm"]-2*.8-3.4,5.)
# Identical STL hash proves the independently validated V2.1 tray was not changed.
if layout["board_insert_hole"]==4.2 and layout["floor_mm"]==2.0:
    assert hashlib.sha256((out/"cm4_io_v22_tray.stl").read_bytes()).hexdigest()=="4484cbcc648aa61c7bf88562981bd8b3d30f37e7ff5312cc528f7b824778c51e"
    print("Default tray STL SHA256 matches V2.1 exactly.")
print("V2.2 layout: 68 equivalent, X/Y-mirrored 20 x 4.5 mm slots; unchanged 38 tray slots; 38.4 mm assembled CAD height; identical 3.4/Ø9/0.8/10 mm symmetric corner stack.")
for name,metrics in m.items():
    with zipfile.ZipFile(out/(name+".3mf")) as z:
        assert z.testzip() is None
        files=[n for n in z.namelist() if n.lower().endswith(".model")]
        assert len(files)==1
        root=ET.fromstring(z.read(files[0]))
        assert root.attrib.get("unit")=="millimeter"
        mesh=root.find(".//{*}mesh")
        v=[tuple(float(p.attrib[k]) for k in "xyz") for p in mesh.iterfind(".//{*}vertex")]
        triangles=[tuple(int(t.attrib[k]) for k in ("v1","v2","v3")) for t in mesh.iterfind(".//{*}triangle")]
        edges=Counter()
        for a,b,c in triangles:
            assert max(a,b,c)<len(v) and min(a,b,c)>=0 and len({a,b,c})==3
            edges.update((tuple(sorted((a,b))),tuple(sorted((a,c))),tuple(sorted((b,c)))))
        assert all(n==2 for n in edges.values()),(name,"3MF indexed edge topology")
        extent=[max(p[i] for p in v)-min(p[i] for p in v) for i in range(3)]
        assert all(math.isclose(a,b,abs_tol=.12) for a,b in zip(extent,metrics["bbox_mm"]))
        n=struct.unpack_from("<I",(out/(name+".stl")).read_bytes(),80)[0]
        assert n==len(triangles)
        print(name, "3MF mm units, CRC valid, closed indexed manifold, dimension and triangle count match STL:",n)
