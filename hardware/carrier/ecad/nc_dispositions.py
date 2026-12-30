"""Explicit external lane omissions for the eMMC/PCIe0/USB3-device SKU.

Only the named differential data/clock groups are treated as intentionally
open. GPIO, control, detect, strap, and rail pins require separate review.
This is a hardware connectivity decision with a firmware qualification
precondition, not a datasheet declaration that the module pin is NC.
"""
GROUPS=(
    (2,(4,6,15,17,21,23,27,28,29,30,33,34,35,36,39,40,41,42,57,59,63,65,69,71),
     "MIPI_DPHY_CSI","Module sheets 11 and 22; no camera; disable CSI ports"),
    (2,(75,77,81,83,87,89,93,94,95,96),
     "MIPI_DPHY_DSI","Module sheets 11 and 22; no DSI panel; disable DSI PHY"),
    (2,(70,72,76,78,82,84,88,90),
     "HDMI_TX","Module sheets 16 and 22; no HDMI connector; disable HDMI PHY"),
    (3,(4,6),"DP_TX_AUX","Module sheets 8 and 23; sink-only USB, no DP alternate mode"),
    (3,(46,48,64,66,70,72),"USB20_","Module sheets 8, 20 and 23; unused USB2 ports; disable PHY/hosts"),
    (3,(40,42,52,54,58,60),"PCIE1_","Module sheets 9 and 23; only PCIe0 NVMe, disable PCIe1/USB3 OTG1"),
    (3,(77,79,81,83,85,87,89,91),"UFS_","Module sheets 10 and 23; eMMC SKU; disable external UFS PHY"),
)
EXPECTED={(str(c),str(p)):(prefix,reason) for c,pins,prefix,reason in GROUPS for p in pins}
assert len(EXPECTED)==64

def check(rows):
    marked={ (r["connector"],r["physical_pin"]):r for r in rows if r["allocation_candidate"]=="nc_external"}
    assert set(marked)==set(EXPECTED)
    for k,r in marked.items():
        prefix,reason=EXPECTED[k]
        assert r["reference_net"].startswith(prefix),(k,r)
        assert r["review_status"]=="module_label_matched_nc_external_fw_validation",k
    return len(marked)
