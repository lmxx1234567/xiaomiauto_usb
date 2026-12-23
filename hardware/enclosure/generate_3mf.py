"""Convert generated STL meshes into geometry-only 3MF using OpenSCAD."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET

def main():
    out=Path(sys.argv[1] if len(sys.argv)>1 else "exports").resolve()
    for name in json.loads((out/"metrics.json").read_text()):
        src=(out/(name+".stl")).resolve(strict=True)
        target=out/(name+".3mf")
        with tempfile.TemporaryDirectory() as folder:
            script=Path(folder)/"convert.scad"
            script.write_text("import("+json.dumps(str(src))+");\n")
            tmp=Path(folder)/(name+".3mf")
            subprocess.run(["openscad","-o",str(tmp),str(script)],check=True)
            with zipfile.ZipFile(tmp) as z:
                model=[n for n in z.namelist() if n.lower().endswith(".model")]
                if len(model)!=1:
                    raise ValueError("invalid 3MF model inventory")
                root=ET.fromstring(z.read(model[0]))
                if not list(root.iterfind(".//{*}triangle")):
                    raise ValueError("missing mesh")
            target.write_bytes(tmp.read_bytes())
        print(name,"3MF valid mesh")

if __name__=="__main__":
    main()
