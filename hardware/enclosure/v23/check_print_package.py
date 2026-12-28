#!/usr/bin/env python3
"""Validate geometry-only 3MF content and V2.3 critical assembly invariants."""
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
# V2.3 preserves V2.2 lid exactly; only four peripheral fasteners
# and two passive unthreaded stops are included in the new tray.
assert len(layout["board_holes"])==4
assert len(layout["unused_board_holes"])==4
assert len(layout["screwless_support_centres"])==2
assert all(p in layout["unused_board_holes"] for p in layout["screwless_support_centres"])
assert layout["screwless_support_d_mm"]==5.
assert math.isclose(layout["board_seat_z"]-layout["screwless_support_top_mm"],.2)
assert hashlib.sha256((out/"cm4_io_v23_lid.stl").read_bytes()).hexdigest()=="e06405eb15f4b233d17fb820ec377f29bfcfa47570002f7e4e378d3b6867e5aa"
print("V2.3 lid STL SHA matches V2.2 exactly; 68 uniform symmetric slots unchanged; 38 floor slots; identical corner post stack.")
print("V2.3 four peripheral M2.5 fasteners, two Ø5 passive stops at nominal 0.2 mm gap, both with no screws or inserts.")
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
