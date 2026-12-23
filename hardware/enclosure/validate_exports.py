"""Validate binary STL extent and manifold edges against exported CAD metrics."""
from pathlib import Path
from collections import Counter
import sys,struct,json,math
out=Path(sys.argv[1] if len(sys.argv)>1 else "exports")
metrics=json.loads((out/"metrics.json").read_text())
for name,m in metrics.items():
    data=(out/(name+".stl")).read_bytes()
    n=struct.unpack_from("<I",data,80)[0]
    assert len(data)==84+50*n,(name,"bad binary STL size")
    vertices=set(); edges=Counter()
    for i in range(n):
        f=struct.unpack_from("<12fH",data,84+50*i)
        v=[tuple(round(q,5) for q in f[k:k+3]) for k in (3,6,9)]
        assert len(set(v))==3,(name,"degenerate")
        vertices.update(v)
        for a,b in ((0,1),(1,2),(2,0)):
            edges[tuple(sorted((v[a],v[b])))]+=1
    assert all(count==2 for count in edges.values()),(name,"nonmanifold",Counter(edges.values()))
    extent=[max(p[i] for p in vertices)-min(p[i] for p in vertices) for i in range(3)]
    assert all(math.isclose(a,b,abs_tol=.12) for a,b in zip(extent,m["bbox_mm"])),(name,extent)
    print(f"{name}: {n} triangles, closed 2-manifold edge counts, extent {[round(x,3) for x in extent]}")
