"""Explicit external lane omissions for the eMMC/PCIe0/USB3-device SKU.

Only explicitly reviewed lane and peripheral groups are treated as
intentionally open. Unclassified GPIO, control, detect, strap, and rail
pins require separate review.
This is a hardware connectivity decision with a firmware qualification
precondition, not a datasheet declaration that the module pin is NC.
"""
GROUPS=(
    # Module sheet 15: RTL8211FS internal LED straps are already populated:
    # R98 4.7k low for LED1/CFG_LDO0; R105 4.7k high for LED2/CFG_LDO1;
    # R108 4.7k high for LED0/PHYAD0. No external LED load/strap changes.
    (1,(15,17,19),"PHY1_LED","Module sheets 15 and 21; retain onboard strap network; no external LED load; verify PHY reset/straps"),
    (2,(46,48),"SDS_IN_","Module sheets 15 and 22; unused Ethernet SerDes optional AC paths; no external connection"),
    (2,(52,54,58,60),"HSO","Module sheets 15 and 22; unused Ethernet SerDes data/clock optional links; no external connection"),
    (2,(64,),"INTB","Module sheets 15 and 22; PHY onboard R114 4.7k pull-up, R119 option; no carrier IRQ"),
    (2,(66,),"PTP_CLKIN","Module sheets 15 and 22; no external PTP clock; R135 option, disable PTP"),
    # eMMC module has internal FSPI0/eMMC and exact module boot strap.
    # SDMMC0/FSPI1/JTAG external pins remain physically open, no card socket.
    (1,(57,61,62,63,67,69),"SDMMC0_","Module sheets 10 and 21; external SD/FSPI1/JTAG not fitted; preserve eMMC and Maskrom recovery"),
    (1,(75,),"SDMMC0_PWREN_H","Module sheets 5 and 21; no SD power switch, disable external SD"),
    (1,(76,),"SDMMC0_DET_L","Module sheets 5 and 21; R1121 100k pull-up to 1V8_S3, no card-detect switch; verify no-card state"),
    # UFS plug option: carrier V1.10 sheet 5 has R15 NC and J2 open when
    # no UFS adapter; module sheet 5 R137 100k low, Q2/boot network retained.
    (3,(97,),"UFS_FSPI_PLUG","Module sheets 5 and 23; reference carrier sheet 5 open J2/R15 NC for no UFS; no external boot strap override"),
    (1,(48,),"PWM1_CH0_M2","Module sheets 7 and 21; unused PWM/GPIO2_C0, no external input"),
    (1,(70,72),"I2C4_","Module sheets 7 and 21; existing R1926/R1927 2.2k pullups to 1V8_S0, no external device"),
    (1,(80,82),"I2C0_","Module sheets 5 and 21; existing R1138/R1139 2.2k pullups to 3V3_S3, no external touch device"),
    (3,(7,9),"I2C2_","Module sheets 5 and 23; existing R1134/R1135 2.2k pullups to 3V3_S3, no external RTC; PMIC I2C1 preserved"),
    (1,(68,),"GPIO0_A5_1V8","Module sheets 5 and 21; leave unused PMUIO0 external GPIO open, retain internal boot pinmux"),
    (1,(73,),"GPIO3_D6_1V8","Module sheets 7 and 21; leave unused VCCIO5 external GPIO open; reference header alternatives not fitted"),
    (3,(57,),"REF_CLK0_OUT_1V8","Module sheets 5 and 23; no external clock receiver; disable unused clock output"),
    (1,(88,90),"VCC_1V8_S0","Module sheet 21 and onboard regulator rails; no external 1V8_S0 load or injection"),
    (3,(69,),"VDDA_1V2_S0","Module sheets 10 and 23; internal rail retained, no external UFS gate or load"),
    (3,(73,),"VCC_1V8_S3","Module sheets 5, 17 and 23; internal eMMC/PMU rail retained, no external UFS load"),
    (1,(91,),"BT_NDIS","Module sheets 7, 20 and 21; no external BT-disable override; USB wireless module uses separate WIFI_CHIP_EN"),
    (1,(100,),"EXT_RST","Module sheets 5 and 21; GPIO0_C4, no external reset assertion; preserve PMIC reset observation and service PWRON"),
    (3,(84,),"FAN-PWM","Module sheet 23; no external blower/connector in passive carrier, thermal qualification mandatory"),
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
    (3,(33,),"USB_PWR_EN","Module sheets 5 and 23; reference carrier external USB port power enable omitted; preserve module OTG1 USB2 host/hub/wireless"),
    (3,(13,78,80,94),"LCD_","Module sheet 23; no DSI LCD, backlight or external driver; OLED uses separate I2C/GPIO"),
    (3,(15,17),"MIPI_CAM3_","Module sheets 6 and 23; omitted camera; safe inactive GPIO"),
    (3,(39,),"CAM_GPIO","Module sheets 7 and 23; omitted camera; safe inactive GPIO"),
    (3,(34,36),"PCIE1_","Module sheets 7, 9 and 23; disable PCIe1; PCIe0 controls remain connected"),
    (3,(43,45),"I2C3_","Module sheets 6 and 23; no external audio circuit; disable unused controller"),
    (3,(82,88,90),"TP_","Module sheet 23; no touch panel; ensure idle internal pull and disable touch interrupt"),
    (3,(86,),"HP_DET_L","Module sheet 23; no headphone jack; disable jack detection, confirm idle pull"),
    (3,(96,),"SPK_CTL_H","Module sheet 23; no external speaker amplifier; inactive GPIO"),
    (3,(93,95),"UFS_","Module sheets 10 and 23; eMMC SKU; disable UFS clock and reset; boot plug reviewed separately"),
    # Sheet 15: the module PHY has series EMI filtering, and the omitted
    # carrier magnetics/connector are not required for Wi-Fi-only use.
    # PHY LED strap network reviewed separately above; no external LED load.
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
    (3,(46,48,64,66,70,72),"USB20_","Module sheets 8, 20 and 23; unused external USB2 hub downstream ports only; retain internal OTG1 USB2 host, FE1_1S hub and FCU760K wireless"),
    (3,(40,42,52,54,58,60),"PCIE1_","Module sheets 9 and 23; only PCIe0 NVMe, omit PCIe1/OTG1 SuperSpeed external lanes; retain OTG1 USB2 host for internal wireless"),
    (3,(77,79,81,83,85,87,89,91),"UFS_","Module sheets 10 and 23; eMMC SKU; disable external UFS PHY"),
)
EXPECTED={(str(c),str(p)):(prefix,reason) for c,pins,prefix,reason in GROUPS for p in pins}
assert len(EXPECTED)==169

def check(rows):
    marked={ (r["connector"],r["physical_pin"]):r for r in rows if r["allocation_candidate"]=="nc_external"}
    assert set(marked)==set(EXPECTED)
    for k,r in marked.items():
        prefix,reason=EXPECTED[k]
        assert r["reference_net"].startswith(prefix),(k,r)
        assert r["review_status"]=="module_label_matched_nc_external_fw_validation",k
    return len(marked)
