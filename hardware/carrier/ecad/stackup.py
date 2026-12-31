"""Candidate JLC04161H-3313 4-layer stack, from the public JLC table.

Nominal finished thickness 1.6 mm. Dielectric + copper stack 1.5642 mm;
the KiCad mask parameter uses the coating above trace (0.6 mil) on each
outer layer. The distinct 1.2 mil substrate/between-trace mask heights
must be used in the final transmission-line calculation. KiCad defaults must not be used as vendor values. No assumed
loss tangent, trace impedance, or vendor approval.
https://jlcpcb.com/impedance
"""
STACK = """(stackup
    (layer "F.SilkS" (type "Top Silk Screen"))
    (layer "F.Paste" (type "Top Solder Paste"))
    (layer "F.Mask" (type "Top Solder Mask") (color "Green") (thickness 0.01524))
    (layer "F.Cu" (type "copper") (thickness 0.035))
    (layer "dielectric 1" (type "prepreg") (thickness 0.0994) (material "3313") (epsilon_r 4.1))
    (layer "In1.Cu" (type "copper") (thickness 0.0152))
    (layer "dielectric 2" (type "core") (thickness 1.265) (material "FR4") (epsilon_r 4.6))
    (layer "In2.Cu" (type "copper") (thickness 0.0152))
    (layer "dielectric 3" (type "prepreg") (thickness 0.0994) (material "3313") (epsilon_r 4.1))
    (layer "B.Cu" (type "copper") (thickness 0.035))
    (layer "B.Mask" (type "Bottom Solder Mask") (color "Green") (thickness 0.01524))
    (layer "B.Paste" (type "Bottom Solder Paste"))
    (layer "B.SilkS" (type "Bottom Silk Screen"))
    (copper_finish "ENIG")
    (dielectric_constraints yes))"""

def apply_stackup(path):
    # pcbnew 10 Python bindings expose the stack descriptor only as an
    # opaque SWIG pointer. Inject the native syntax after saving the board.
    data=path.read_text()
    assert data.count("(setup\n")==1 and "(stackup" not in data
    path.write_text(data.replace("(setup\n","(setup\n\t\t"+STACK+"\n",1))
