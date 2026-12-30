"""Explicit external lane omissions for the eMMC/PCIe0/USB3-device SKU.

Only explicitly reviewed lane and peripheral groups are treated as
intentionally open. Unclassified GPIO, control, detect, strap, and rail
pins require separate review.
This is a hardware connectivity decision with a firmware qualification
precondition, not a datasheet declaration that the module pin is NC.
"""
GROUPS=(
    # Sheet 17: EEPROM U4 WP is locally pulled high by R23 (10k to 3V3_S3)
    # and Q3/R53 permits internal GPIO write access. Keep module policy intact.
    (1,(20,),"EEPROM_NWP","Module sheets 17 and 21; no external override; verify EEPROM WP default and controlled writes"),
    (1,(97,),"CAM1_GPIO","Module sheets 7 and 21; omitted camera; safe inactive GPIO"),
    (2,(43,),"MIPI_CAM3_PDN_1V8","Module sheets 7 and 22; omitted camera; safe inactive GPIO"),
    (2,(45,47),"I2C5_","Module sheets 7 and 22; no external camera/sensor I2C5; disable unused controller"),
    # Sheet 16 shows module HDMI sideband AC/HPD circuit and UM3204H level shifting.
    # No external HDMI load or cable, so disable PHY and HPD/CEC/DDC in firmware.
    (2,(49,53),"HDMITX_","Module sheets 16 and 22; omit HDMI sideband/HPD; disable HDMI PHY"),
    (2,(51,99,100),"HDMI_TX_","Module sheets 16 and 22; omit shifted HDMI CEC/DDC; disable HDMI"),
    (3,(3,5),"TYPEC_DPTX_AUX_PUPDCTL","Module sheets 7 and 23; USB UFP only; disable DP Alt Mode and AUX"),
    # No carrier VBUS source switch or desktop USB2 hub. CC and VBUS sense
    # remain on the separate protected sink path; firmware must prohibit source.
    (3,(11,),"TYPEC5V_PWREN_H","Module sheets 7 and 23; reference carrier source enable not used; sink-only role, no source circuit"),
    (3,(33,),"USB_PWR_EN","Module sheets 5 and 23; reference carrier USB hub power enable not used; host disabled"),
    (3,(13,78,80,94),"LCD_","Module sheet 23; no DSI LCD, backlight or external driver; OLED uses separate I2C/GPIO"),
    (3,(15,17),"MIPI_CAM3_","Module sheets 6 and 23; omitted camera; safe inactive GPIO"),
    (3,(39,),"CAM_GPIO","Module sheets 7 and 23; omitted camera; safe inactive GPIO"),
    (3,(34,36),"PCIE1_","Module sheets 7, 9 and 23; disable PCIe1; PCIe0 controls remain connected"),
    (3,(43,45),"I2C3_","Module sheets 6 and 23; no external audio circuit; disable unused controller"),
    (3,(82,88,90),"TP_","Module sheet 23; no touch panel; ensure idle internal pull and disable touch interrupt"),
    (3,(86,),"HP_DET_L","Module sheet 23; no headphone jack; disable jack detection, confirm idle pull"),
    (3,(96,),"SPK_CTL_H","Module sheet 23; no external speaker amplifier; inactive GPIO"),
    (3,(93,95),"UFS_","Module sheets 10 and 23; eMMC SKU; disable UFS clock and reset; retain plug/boot strap review"),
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
assert len(EXPECTED)==132

def check(rows):
    marked={ (r["connector"],r["physical_pin"]):r for r in rows if r["allocation_candidate"]=="nc_external"}
    assert set(marked)==set(EXPECTED)
    for k,r in marked.items():
        prefix,reason=EXPECTED[k]
        assert r["reference_net"].startswith(prefix),(k,r)
        assert r["review_status"]=="module_label_matched_nc_external_fw_validation",k
    return len(marked)
