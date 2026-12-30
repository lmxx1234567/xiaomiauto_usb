# Carrier engineering baseline and fabrication-cost constraints

**Status: editable A0 interface-capture work in progress. Not for fabrication or quotation as a completed board.**
The native KiCad project currently contains three physically placed, 100-contact CM4 connectors and two reference-verified resistive straps. The power, USB3 and NVMe support circuits, final pin dispositions, routing, impedance stack and assembly checks are incomplete.

## Reference audit

Radxa's [official carrier V1.10 design resources](https://github.com/radxa/radxa-som-projects/tree/cf5a4b1984fb4321233d2439320bcaea05af4817/cm4/radxa-cm4-io-board) provide the PADS layout, Altium translation, schematic and BOM. PADS and Altium PCB imports agree for all 300 contact-to-net entries. They are two formats of the same reference, not independent validation of the module. Do not redistribute vendor CAD. The official [module V1.20 resources](https://docs.radxa.com/en/som/cm/cm4/download) were independently retrieved and compared. All 300 contact numbers agree: 290 exact labels, 10 aliases documented below. Electrical disposition and exact assembled variant remain under review.

- C1 77/79/81/83/85/87: carrier +5V_INPUT corresponds to module 5V_DCIN. C1 84/86: workbook VCCIO6 corresponds to VCC_3V3_S0, physically wired as module 3.3 V output (shared maximum 600 mA subject to vendor confirmation).
- C1 89: workbook WL_NDIS is labeled SARADC_VIN1_KEY/RECOVERY on the V1.20 sheet 21 actual wire (ADC input, not arbitrary digital disable).
- C3 53: workbook SARADC_VIN6_1V8 is labeled SARADC_VIN5_BOM_ID on the sheet 23 actual wire; function column specifies SARADC_IN5. R2 follows reference R72, 10 kΩ 1% to ground. R1 follows reference R214, 0 Ω from module VCC_3V3_S0 to GPIO_VREF. Native KiCad symbols and 0402 PCB footprints are captured; routing remains pending. These do not authorize any unresolved connections to be marked NC.
- Run `python audit_module.py /path/to/official-pinout.xlsx` with openpyxl installed to reproduce the 300-contact audit. Vendor workbook SHA-256 is pinned in the script. The vendor files are not included.

The PADS reference carrier has **four copper layers**. This establishes a plausible least-cost starting point, not signal-integrity qualification for the compact board. Initial 110×60 mm board uses four layers with an intended uninterrupted top/bottom reference-plane strategy; actual fabricator stack, power routing and return paths must be reviewed without forcing a four-layer design. Move to six standard layers if routing density or reference integrity requires it. Avoid HDI or via-in-pad unless proven necessary. Explicit controlled impedances and an approved layer stack are required; no free-board coupon assumptions or arbitrary trace widths. See [JLC fabrication constraints](https://www.jlc.com/portal/vtechnology.html) and [impedance design](https://www.jlc.com/portal/server_guide_38565.html).

### Important electrical corrections before capture

- FUSB302 I²C in the reference USB3 Type-C circuit (sheet 4) is C1 physical **35/36 I2C6_SCL/SDA**, not C3 7/9 (RTC I2C2). C3 35 is USBCC_INT_L. Firmware pinmux, supply domains and pull-ups must be confirmed. The reference source-VBUS switch is not permitted for the sink-only recording port.
- USB3 orientation lane mapping from sheet 4: module C3 TX1 pins 16/18 → USB-C A2/A3 through TX AC coupling; TX2 28/30 → B2/B3; RX1 10/12 ← B11/B10; RX2 22/24 ← A11/A10. USB2 C2 physical 3/5 map DM/DP respectively (source reference U33 pads 103/105). Keep the actual USB role, ESD, coupling and true VBUS detection under review.
- PCIe0 lane0 reference (sheet 19): C2 physical 16/18 RX P/N ← M.2 pins 43/41; 22/24 TX P/N → M.2 49/47 through TX AC coupling; 10/12 REFCLK P/N → M.2 55/53; C2 9 PERST# → 50, C2 2 CLKREQ# ↔ 52, C3 37 WAKE# ↔ 54. Use the M-key socket and separate switched 3.3 V SSD rail; not a SATA or four-lane design.
- Reference GPIO_VREF strapped to module VCC_3V3_S0 via 0 Ω, alternatives not assumed. Reference BOM ID C3 53 uses 10 kΩ to ground. CM4_PWR_TEST C3 92 is a real power-enable circuit, not an arbitrary ground strap or NC. Review its behavior, rails and module sequencing before capture. The six 5 V module contacts are not an unlimited input rail: verify aggregate connector current derating and measured load. JLC lists 300 mA contact rating; the vendor specification and real load govern. Route SSD power separately.
- Initial mechanical connector positions obtained by a proper rotation of the vendor carrier connector pattern, not by eye. The standard KiCad footprint and PADS land shape differ in pad length and center spacing but share pitch and nominal outer extents. Confirm manufacturer recommended land pattern, stencil, mating height, pin 1 and exact stack before freezing footprints. The mechanical holes are preliminary.

## JLC candidate sourcing (not an approved purchase BOM)

| Function | Manufacturer part | JLC code | Status |
|---|---|---|---|
| CM4 sockets ×3 | Hirose DF40C-100DS-0.4V(51) | [C597931](https://jlcpcb.com/partdetail/HRS_Hirose-DF40C_100DS_0_4V_51/C597931) | Exact reference BOM, 0.4 mm pitch; vendor [rating](https://www.hirose.com/en/product/p/CL0684-4033-4-51) −55…85°C (supplier listing −35…85°C). Price/stock not verified at assembly checkout. |
| CC control | onsemi FUSB302MPX | [C442699](https://jlcpcb.com/partdetail/onsemi-Fusb302mpx/C442699) | Reference part; −40…85°C, candidate actual sink-only firmware/power circuit. Listed US PCBA 1+ $0.8606, 100+ $0.5056, not a mainland order quote. |
| Low-profile M-key socket | LOTES APCI0079-P002A | [C841651](https://jlcpcb.com/partdetail/Lotes-APCI0079P002A/C841651) | H3.2 class for double-sided module. Candidate to replace tall H8.5 reference socket; verify drawing/clearance/temp/current. Listed US PCBA 1+ $0.5113, 100+ $0.3273, not a mainland order quote. |
| USB-C 24-contact receptacle | XUNPU TYPEC-324G-ECP24 | [C5454923](https://jlcpcb.com/partdetail/XUNPU-TYPEC_324GECP24/C5454923) | −40…85°C, 5 A power, USB 3.1 listed; confirm high-speed characteristics, exact footprint and supply. |
| Backup USB-C candidate | G-Switch GT-USB-7056 | [C963222](https://jlcpcb.com/partdetail/GSwitch-GT_USB7056/C963222) | −40…85°C, 5 A, 24 contacts, USB3 listed; check form factor/throughput. |
| GPIO reference link | UNI-ROYAL 0402WGF0000TCE | [C17168](https://jlcpcb.com/partdetail/0402WGF0000TCE/C17168) | 0 Ω candidate; validate current and assembly. |
| BOM-ID strap | UNI-ROYAL 0402WGF1002TCE | [C25744](https://jlcpcb.com/partdetail/26487-0402WGF1002TCE/C25744) | 10 kΩ 1% candidate. |

A complete approved BOM must choose exact parts and permissible alternatives, temperature/current/ESR/inrush rating, package and manufacturer land pattern. Candidate storefront figures are screening evidence only; no order prices before complete design and local supplier calculation. Use basic/extended library data, standard 0402/0603 where feasible, no unneeded desktop IO; prefer fewer unique values/feeder types compatible with electrical performance. Compare economic/standard assembly, double-sided loading fees, impedance control, process and lead time. Final cost model at 5/20/100 units includes PCB, setup, stencil/loading, placement, components, attrition, manual work, yield/test and any logistics. Do not upload or order unfinished files.

## Next actual design steps

1. Review each contact in the matrix against exact module pinout and schematic, classify unused pins and all rails; resolve the marked review rows. Schematic net labels are proposed, not final electrical authorization.
2. Capture protected independent-power EVT input, sink-only USB/CC and NVMe power/data sheets with exact component footprints; add status/display, physical controls, recoverable boot access, then measured energy path. Use existing module eMMC and wireless.
3. Layout using supplier stack, 2-sided placement and enclosure/mechanical CAD. Resolve every error, quantify true USB3/PCIe route loss/length/reference, and draw electrical schematic and PCB parity. Confirm assembly requirements for 3.2 mm socket and three 0.4 mm B2B connectors.
4. Only after complete reviewed ERC/DRC and BOM, generate Gerbers, drill/fab drawing, impedance table, BOM and CPL, drawings, validation report and bench bring-up procedure. Confirm supplier parameters and cost; design only, no fabrication without approval.
