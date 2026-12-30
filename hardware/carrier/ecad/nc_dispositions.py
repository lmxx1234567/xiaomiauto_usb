"""Explicit external lane omissions for the eMMC/PCIe0/USB3-device SKU.

Only explicitly reviewed lane and peripheral groups are treated as
intentionally open. Unclassified GPIO, control, detect, strap, and rail
pins require separate review.
This is a hardware connectivity decision with a firmware qualification
precondition, not a datasheet declaration that the module pin is NC.
"""
GROUPS=(
    # Sheet 15: the module PHY has series EMI filtering, and the omitted
    # carrier magnetics/connector are not required for Wi-Fi-only use.
    # PHY LEDs double as PHY config straps; do NOT include them in this group.
    (1,(3,4,5,6,9,10,11,12),"PHY1_MDI","Module sheets 15 and 21; no magnetics/RJ45; disable GMAC0/PHY and verify powered idle"),
    # Sheet 6: exposed multiplexed pads, not the module-internal boot buses.
    # UART0 remains separate service console and SPI2_MISO/CLK are used by UI.
    (1,(25,26,27,29,49),"SAI2_","Module sheets 6 and 21; no digital audio; GPIO passive/safe pulls; disable SAI2"),
    (1,(37,38,39,40,44),"SPI1_","Module sheets 6 and 21; unused SPI1 external pins; retain eMMC and PCIe0 M0 mapping; disable SPI1"),
    (1,(50,54),"SPI2_CSN","Module sheets 6 and 21; GPIO1_C2/C3 internal pull-up defaults, SPI2 disabled; other SPI2 pads assigned GPIO"),
    (1,(94,96),"PDM1_","Module sheets 6 and 21; no PDM microphone; select GPIO safe pulls"),
    (2,(11,),"PDM1_","Module sheets 6 and 22; no PDM microphone; select GPIO safe pulls"),
    (3,(19,23,25,27,29),"SAI1_","Module sheets 6 and 23; no digital audio; select GPIO safe pulls; disable SAI1"),
    (1,(16,18),"UART5_","Module sheets 7 and 21; unused 1.8V UART5, console is UART0; GPIO safe pulls"),
    (1,(45,47),"UART7_","Module sheets 7 and 21; unused UART7, console is UART0; GPIO safe pulls"),
    (1,(41,),"MIPI_DPHY_CSI2_CAM_CLKOUT","Module sheets 7 and 21; no camera clocks; disable CSI and leave GPIO idle"),
    (3,(59,63,65),"MIPI_CSI","Module sheets 7 and 23; no camera clocks; disable CSI and leave GPIO idle"),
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
assert len(EXPECTED)==100

def check(rows):
    marked={ (r["connector"],r["physical_pin"]):r for r in rows if r["allocation_candidate"]=="nc_external"}
    assert set(marked)==set(EXPECTED)
    for k,r in marked.items():
        prefix,reason=EXPECTED[k]
        assert r["reference_net"].startswith(prefix),(k,r)
        assert r["review_status"]=="module_label_matched_nc_external_fw_validation",k
    return len(marked)
