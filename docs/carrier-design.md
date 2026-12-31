# Compact production carrier: interface and envelope allocation

Status: architecture study for [#26](https://github.com/lmxx1234567/xiaomiauto_usb/issues/26), not a schematic, released PCB or qualified vehicle device. Reuse the industrial wireless Radxa CM4 (RK3576J) initially; retain replaceable NVMe and independent eMMC boot. Do not commit to fabrication or a supply topology before the measurements below.

## Interface allocation

The Radxa CM4 module is 55 × 40 mm (nominal 4.5 mm module thickness) with three 100-contact mezzanine connectors. The reference carrier proves the intended topology exists, not that a different design has qualified signal integrity, power delivery or temperature performance. The two reference paths are independent: USB3 OTG0 (Type-C/DP combo PHY) and PCIe0 (PCIe/SATA combo PHY). Do not route the second USB/PCIe shared PHY just to add an unused port.

| Function | Provisional interface | Review requirement |
|---|---|---|
| Recorder | One receptacle, USB2 fallback and 5 Gbit/s USB3 device in both orientations, correct sink/UFP CC configuration, VBUS detection and ESD | Verify reset/boot ROM and Linux roles, Type-C orientation, FUA/flush and actual SuperSpeed; omit DP alt mode and source VBUS. |
| Data storage | PCIe0 ×1 Gen2, M-key 2280 replaceable SSD; dedicated switched 3.3 V rail | Confirm negotiated link, power peak and power-off behavior. Gen2 ×1 raw 5 GT/s, 8b/10b gives at most 500 MB/s before protocol overhead. Not a throughput guarantee. |
| Wireless | Module variant with integrated dual-band WLAN, external antenna lead | Nonmetallic RF window or antenna outside metal heat spreader; cable retention, regulatory limits, thermal and antenna coexistence. |
| OLED | I²C8 candidate, independent switchable display rail | Verify bank voltage and display interface; never power OLED from an unbudgeted module output. |
| Status/control | Three low-duty LED outputs, one debounced multifunction button, power-fail sensing input, optional PWM cooling | GPIO mux and boot defaults, level translation, current limits, no unintended boot strap. |
| Recovery | Internal protected UART0 pads, reset/boot recovery and test pads, accessible Maskrom; USB flashing in maintenance mode | Ensure safe recovery with recorder disconnected and no data-volume erase by default. |
| Omit | HDMI/DP display, camera/display FPCs, general header, USB host hub, audio, external Ethernet and SD/UFS | Confirm firmware does not depend on omitted devices; retain temporary manufacturing debug access. |

### Pin groups (Radxa module V1.20)

Manufacturer pin numbers below are from the [official pinout workbook V1.20](https://dl.radxa.com/cm4/docs/hw/radxa_cm4_pinout_v1.20.xlsx), cross-checked against the [module schematic V1.20](https://dl.radxa.com/cm4/docs/hw/radxa_cm4_schematic_v1.20.pdf) and [carrier V1.10 schematic](https://dl.radxa.com/cm4/cm4-io-board/docs/hw/radxa_cm4_io_schematic_v1.10.pdf), sheets 4, 8–12 and 19. Connector 2 is numbered 101–200 in the workbook; connector 3 restarts at 1. These are module-side nets, not Raspberry Pi GPIO header numbers. Preserve all required ground contacts and manufacturer-mandated straps/rails; do not infer NC status from this shortlist.

| Function | Connector | Pins / nets | Design caution |
|---|---|---|---|
| Main supply | 1 | 77,79,81,83,85,87: 5V_DCIN | Parallel supply contacts and all grounds; confirm vendor current/voltage and sequencing. |
| GPIO reference | 1 | 78 GPIO_VREF; 84,86 VCCIO6; 88,90 VCC_1V8_S0 | Reference and rail directions are not interchangeable. Carrier ties GPIO_VREF to VCC_3V3_S0; verify supply source/loads before selecting bank voltage. |
| USB2 OTG0 | 2 | 101 ID, 103 DM, 105 DP | Workbook alternate-function cell for DM is inconsistent with the actual net; module and carrier schematics connect OTG0 DM. Verify against selected module/ECO, not spreadsheet alone. |
| Type-C SS orientation 1 | 3 | RX 10/12 P/N, TX 16/18 P/N | Native combo PHY; route both orientations, no DP on this carrier. |
| Type-C SS orientation 2 | 3 | RX 22/24 P/N, TX 28/30 P/N | Follow validated PHY orientation/polarity and TX AC-coupling network; check USB3 loss/ESD and differential impedance. |
| Type-C control | 1,3 | C1 35/36 I2C6_M3 SCL/SDA; C3 35 USBCC_INT_L, 11 TYPEC5V_PWREN_H, 98 USB2_OTG0_VBUSDET | Reference FUSB302 communicates CC and role. Reuse supported detection logic or validate alternative; never enable source switch in recording mode. Verify VBUS detector levels; do not connect 5 V directly to a signal pin. |
| SSD PCIe0 | 2 | 102 CLKREQ#, 109 PERST#, 110/112 REFCLK P/N, 116/118 RX P/N, 122/124 TX P/N | Map root TX to SSD RX and vice versa with correct coupling, clock, reset sequencing and PCIe impedance. |
| SSD additional controls | 3 | 37 PCIE0_WAKEN, 76 PCIE0_PWREN_H | SSD power sequencing and wake requirements, independent of USB. |
| OLED I²C8 | 1 | 56 SCL, 58 SDA | Pull-ups to verified IO domain; I²C addresses and driver/pinmux confirmed on actual firmware. |
| UI GPIO candidates | 1 | 24 GPIO3_A3, 34 GPIO3_A2, 30 GPIO1_C1, 31 GPIO1_D5, 28 GPIO1_C4 | Provisional assignment; exclude mux conflicts and boot/bank constraints. Allocate three LEDs, button and power-fail input after level/interrupt review. |
| UART0 | 1 | 55 TX, 51 RX | Verify logic domain and isolate debug access; do not attach RS-232 levels. |
| Recovery/strap | 1,3 | C1: 92 RESET_L, 93 MASKROM, 99 PWRON_L, 100 EXT_RST; C3: 92 CM4_PWR_TEST | Reproduce verified sequencing and test strap behavior; no direct strap forcing before schematic review. |
| Cooling | 3 | 84 FAN-PWM | Optional transistor/power stage, independent fail-safe thermal policy, not a supply pin. |

The editable [ECAD interface baseline](../hardware/carrier/ecad/SOURCING.md) captures all three connectors; it is not a completed schematic or manufacturable board. The actual V1.10 PADS and Altium PCB imports identify the CC controller at I2C6 (C1 35/36), not I2C2 RTC (C3 7/9).

Check the J1/J2/J3 connector part, mated-height family, orientation, retention and contact ratings directly from the mechanical files and vendor drawing; review schematics against the exact SoM revision. The reference designs contain multiple voltage domains, load switches and default source-mode circuitry. Before schematic capture, build a complete per-pin connectivity matrix including non-whitelisted pins, supply directions, pull requirements and NC handling; verify against a second review of module schematic and updated hardware documentation. Use a stack-up from the PCB fabricator, controlled USB/PCIe differential impedance, continuous return reference planes, short paths, ESD at the connector and keep-outs from switching nodes. The reference carrier's source switch is not a single-cable sink design.

## Power architecture and design gates

```
Vehicle USB VBUS ─ current/role detection ─ eFuse + reverse block ─ regulated system path ─ 5 V SoM
                                                 │                             ├─ switched 3.3 V NVMe
                                                 │                             ├─ gated OLED / LEDs
                                                 │                             └─ cooling / auxiliary rails
                                                 └─ current-limited reservoir charger
                                                   → protected reservoir → reverse-blocked converter → system path
Optional protected bench/fallback input ─ independent reverse block / power mux ─────────────┘
```

Separate input-current control from the downstream load. Negotiate only capabilities actually allowed by the host: standard USB power, Type-C current advertisements or verified charging/data modes. Do not assume the port supports USB-PD or 3 A. No charging, inrush or reserve discharge may backfeed the host. Measure empty-reservoir startup, enumeration, continuous capture, capture plus upload, SSD write peaks, idle, and power-fail flush separately; disabling network/display cannot compromise recording.

Example arithmetic only: 4.5 W input at 90% conversion provides 4.05 W downstream before charging. A candidate 3.4 W operating SSD leaves 0.65 W for all other subsystem loads; this is not a measured peak and illustrates why a 4.5 W budget is unlikely to support that combination continuously. Higher advertised current must be verified on the real data port. Idle-to-active scheduling must preserve capture and sufficient average energy to recharge. An energy reservoir cannot compensate for a sustained average deficit.

For a shortfall energy E at the system rail, proposed effective capacitance: C ≥ 2E/[η(Vhigh² − Vlow²)]. Example only, regulated converter delivering through 5.0 → 3.3 V reservoir and 85% efficiency (not assumed direct 5 V rail):

| Load shortfall × duration | Energy | Effective C at operating temperature | Nominal equivalent if 50% derating assumed |
|---|---:|---:|---:|
| 2 W × 10 s | 20 J | 3.34 F | 6.67 F |
| 5 W × 2 s | 10 J | 1.67 F | 3.34 F |
| 5 W × 10 s | 50 J | 8.34 F | 16.68 F |

Series cells have lower equivalent capacitance; include ESR voltage sag, leakage, balancing, charger current, voltage/cold/hot/aging derating and independent shutdown energy. Sizing examples are not cell selection or a wiring diagram. Charge time ≥ E / available net charge power even with ideal charge transfer. If input energy budget or physical/thermal limits fail, choose a measured compliant lower-power architecture or documented separate protected power, not upstream overload. No ordinary consumer battery in vehicle heat.

## Double-sided placement screen

The custom carrier uses both PCB faces: move the full-length internal NVMe to the underside, overlapping the CM4 in plan view instead of occupying its own lateral strip. Keep the CM4 on the top face against the fixed thermal chassis; power circuitry stays under the fixed metal region or on its cool low-profile periphery; the display connector serves a dedicated end-cap UI region. Mount the OLED to the fixed enclosure, not the carrier. Put the replaceable SSD and protected reserve module on the accessible underside. A separable heat path to the fixed chassis keeps the service cover independent of the SoM thermal interface.

| Architecture screen | Carrier (mm) | Body (mm) | Body volume | Status |
|---|---:|---:|---:|---|
| Prior coplanar allocation | 148 × 74 | 154 × 80 × 25 | 308.0 cm³ | Reference only |
| **Direct-shell double-sided target** | **110 × 60** | **116 × 66 × 20** | **153.1 cm³** | Proposed compact envelope |
| Aggressive same carrier | 110 × 60 | 116 × 66 × 18 | 137.8 cm³ | Only if actual stacks and reserve fit |
| Same carrier, extra height | 110 × 60 | 116 × 66 × 22–25 | 168.4–191.4 cm³ | Contingency for verified z-stack/reserve |
| Reserve/thermal fallback | 120 × 64 | 126 × 70 × 28 | 247.0 cm³ | Only if the required reserve or thermal stack does not fit |

The double-sided target reduces carrier area from 10,952 to 6,600 mm² (~40%) and body volume by ~50% versus the coplanar budget. Retain standard 2280 geometry (including both-sided SSD candidates if the stack permits); a 2242 SSD is not necessary for this reduction and is an optional later tradeoff only if capacity, sustained rate, temperature and endurance remain acceptable. Body excludes protruding cable/plug and mounting clearance. These are allocation targets, not manufactured dimensions.

![Double-sided allocation and height budget, not mechanical fit](../hardware/carrier/placement.svg)

Coordinates use the same non-mirrored board XY frame on both faces; bottom view in the drawing is explicitly a projection, not a manufacturing drawing.

| Face / zone | Nominal rectangle (mm) | Intent |
|---|---|---|
| Top: CM4 | x 6–61, y 5–45 | 55×40 module; top thermal spreader. |
| Top: power/control | x 63–72, y 5–45 and x 8–69, y 47–58 | Provisional L-shaped allocation (~1,031 mm²) adjacent to the CM4, below the continuous metal region. Group actual loss-producing converters/inductors near a separately qualified shell contact, away from OLED/FPC and reserve; verify placement, routing and connector access. |
| Top: status UI | x 73–113, y −3–63 (housing coordinates) | Deliberate 40 mm-wide end-cap; OLED, indicator row and wake button share a centered visual axis. Screen/FPC not on PCB. Local board components below only if vertical stack and thermal checks permit. |
| Bottom: NVMe 2280 | x 8–88, y 15–37 | 80×22 SSD; below CM4 between nominal mount rows, accessible from removable cover. Release its own retainer and SSD heat spreader without disturbing the fixed upper thermal stack. |
| Bottom: socket and service | x 88–99, y 13–39 | Provisional M.2 socket/insertion space; exact socket and mounting STEP required. |
| Bottom: serviceable reserve bay | x 70–110, y 42–60 | Provisional 40×18 mm corner zone for a protected replaceable reserve module; optionally notch carrier here to reclaim local z-height. Frame, connectors, capacitance/energy, ESR, package, cooling and retention not verified. |
| USB-C / RF | Short edge / separated RF window | Protect plug/cable and antenna keep-out; reconcile routes and case wall material with actual connector/antenna models. |

Radxa's published [module mechanical drawing](https://dl.radxa.com/cm4/docs/radxa_cm4_product_brief.pdf#page=8) indicates 48×33 mm nominal corner-hole pitch. With the chosen module origin, nominal hole centers are x=9.5/57.5 and y=8.5/41.5 mm. Reserve an illustrative radius of 3.5 mm around all four projected mounting features on *both* faces. The 22 mm SSD strip has at least 4.5 mm center-to-strip separation from those rows, hence at least 1 mm beyond the illustrative keep-out. This only checks circle/rectangle separation; actual hardware, screw heads/washers, component height and insert retention must be checked against CAD. The SSD socket/insertion area, module B2B breakout/backside vias, copper keep-outs, all fasteners, tolerances and component height need detailed review. Any board-edge notch needs its own mounting, rigidity, routing and manufacturing review; its rectangle is a reserve bay, not a committed cutout. No long through-board parts or protruding screws underneath the SSD; use appropriate captive/low-profile fasteners, not unsupported PCB bending or inaccessible screw retention.

### Exterior industrial design and thermal partition

Use a two-zone exterior, not an OLED placed wherever the PCB has empty space. The fixed upper housing is a continuous metal heat-spreading face with a contrasting, flush recessed end-cap for the user interface, smooth rounded transitions and no exposed screw heads on the primary viewing surface. The cap remains part of the fixed assembly, independent of the lower service panel.

- Nominal envelope coordinates: x = −3…113 mm, y = −3…63 mm. The metal region spans x = −3…73 mm (76 × 66 mm gross plan area, about 65.5% of the rectangular top), covers the complete projected CM4 and adjacent power zone, and retains uninterrupted interior boss/spreader contact. No display, button bores, light pipes or ribbon cross the SoC contact region. This fraction is a geometric allocation before radii/ports, not an effective heat transfer area or cooling guarantee.
- Put the 26.70 × 19.26 mm candidate OLED package on the end-cap at x = 79.65…106.35, y = 18…37.26 mm (center x = 93 mm). Use a dark, flush, recessed optical window sized to the verified active area, with balanced margins and a common centerline; three small, evenly spaced indicator lights at x = 84/93/102, y = 44 mm and a flush/recessed wake/setup button at x = 93, y = 53 mm. A restrained label above the screen completes the visual hierarchy. No exposed panel edge or protruding buttons. The reset/recovery control is separate and not in the visible primary control row.
- Keep the OLED retained on a low-conductivity bracket within the fixed cap; the window, bezel, light pipes, button and FPC are temperature-rated. Provide a short mechanically restrained flex service loop, minimum bend radius and locking connector in the UI zone; select actual cable exit and folding orientation from the ordered panel drawing. Do not pass flex between thermal pad/boss and package, underneath sharp metal, or across the removable cover.
- Preserve the metal frame continuity and a defined thermal break/clearance at the optical insert; thermally isolate the OLED as far as practical from heat-generating converters, the shell boss and energy store. Reserve an RF-transparent antenna region on the cap/sidewall outside the display, flex, switch/LED and metal keepouts; actual antenna clearance and radiation measurements may alter the partition. The bottom serviceable reserve bay overlaps the UI projection only in plan: require a separate local z-stack, dielectric separation and thermal check; do not assume a notch makes both fit.
- Verify physical touch access, glance readability in a dark glovebox, window/LED visibility, button press without device movement, fixed-cover retention, RF, enclosure exterior touch temperature, and hot-soak OLED/energy-store temperature at simultaneous recording/upload. Screen and shell geometry are coordinated, and the exposed metal area or component margin may increase rather than reduce thermal safety for aesthetics.

### Direct-to-housing thermal stack

A standalone tall heatsink is not the product baseline. Use the fixed metal upper housing as a structural heat spreader, with a local machined/cast boss and compliant electrically insulating gap pad contacting the SoC package; the upper side need not be routinely removed.

Nominal geometry from the manufacturer [CM4 V1.20 STEP](https://dl.radxa.com/cm4/docs/hw/radxa_cm4_3d_stp_v1.20.zip), component bounding boxes (not physical measurements), cross-checked with the [Rockchip package brief](https://www.rock-chips.com/uploads/pdf/2024.3.18/191/RK3576%20Brief%20Datasheet.pdf) and module schematic:

| Reference geometry | Nominal dimension |
|---|---:|
| CM4 PCB thickness | 1.20 mm |
| RK3576 package footprint | 17.20 × 16.10 mm |
| RK3576 top relative to module PCB bottom | 2.30 mm |
| Tall modeled top-side component relative to module PCB bottom | 2.90 mm |
| Board-to-board mated gap: proposed DF40C-100DP / [DF40C-100DS](https://www.hirose.com/en/product/p/CL0684-4033-4-51) | 1.50 mm |
| Nominal SoC top / tall component from carrier top | 3.80 / 4.40 mm |

The 1.5 mm mating option is manufacturer-specified for that receptacle; verify all three actual connectors, tolerance and module underside clearance before selecting it. The STEP model minimum extent is approximately 1.20 mm below the module PCB bottom; a 1.5 mm gap leaves only ~0.30 mm nominal underside clearance at that extent. No populated carrier components beneath the SoM except mating connectors and specifically verified clear features. Other modelled and actual package heights, tolerances, fasteners, component keep-outs and thermal loading still need review.

Propose a **6 mm total upper envelope from carrier PCB top to inner housing roof**, including the controlled pad gap and clearance, rather than a tall heatsink and separate clearance. For a nominal 3.8 mm SoC top and roof at 6.0 mm, reserve about 1.4 mm metal boss depth plus 0.8 mm compressed pad as a geometry example (select actual pad and compression allowance after pressure/tolerance review). Do not touch adjacent taller components, press on the bare PCB or transmit load through B2B connectors. Use mechanical stops/main carrier standoffs, verify stiffness/preload, electrical insulation and pad aging, and keep the display/FPC and RF window clear. This can conduct heat directly to the fixed shell without disturbing the thermal joint during routine lower-side replacement.

For scale only, ideal gap-pad bulk resistance t/(kA) at 0.8 mm, 3 W/(m·K) and full 17.2×16.1 mm contact is about 0.96 K/W, or ~4.8°C at 5 W through that interface. Actual resistance includes nonuniform contact, package/spreading resistance, case-to-air, hot ambient and installation; it cannot be inferred from this calculation. Qualify full assembly at measured worst parked temperatures with capture+upload, SSD heat and reserve safety. Passive shell dissipation is not assumed sufficient at high ambient; use recording-prioritized thermal management and verified fallback if necessary.

### Separate vertical budgets

For a 20 mm body, the following proposed allocation totals 20.0 mm. The 6 mm upper envelope includes its thermal interface/clearance; actual component CAD and power/thermal measurements remain gates.

| Layer (bottom to top) | Budget |
|---|---:|
| Lower enclosure wall | 1.8 mm |
| Lower noncontact clearance | 1.2 mm |
| Bottom maximum stack (M.2 socket, SSD components and removable SSD spreader; reserve if fully under PCB) | 4.8 mm |
| Carrier PCB | 1.6 mm |
| Upper component envelope including mated B2B, SoM, shell boss/pad contact and UI/power clearance | 6.0 mm |
| Shared stack contingency (allocate where actual component stack needs it) | 2.8 mm |
| Upper enclosure wall | 1.8 mm |
| **Total** | **20.0 mm** |

The unallocated stack is 2.8 mm at 20 mm body height; the 18 mm stretch target leaves only 0.8 mm. Reallocate locally only after actual OLED/FPC, SSD, energy module and housing height fit are verified. If the reserve, shell interface or thermal envelope requires more, use the 22–25 mm variant instead of reducing actual safety margin. Model exact mated connector height and SSD double-sided thickness, insertion angle, thermal-pad compression, case flatness, screw heads, cable exits and reservoir retention; do not place a large energy store or display on top of another component without a separate local stack budget. Fit the replaceable SSD and lower insulated spreader together without pressing on populated components or blocking its screw.

Route heat from the CM4 to the fixed upper shell/spreader via a controlled-compression thermal interface. Route the SSD through its own removable low-profile insulated spreader/clip to a fixed chassis rail or an independently qualified convection path; do not depend on user-cover compression or a permanent pad bonded to the service cover. Keep energy storage away from the highest sustained heat flux; use independent temperature sensing for SSD/SoM/reservoir as required and qualify enclosure temperature with concurrent capture and upload. A shared confined cavity cannot be assumed to cool both faces adequately. Validate the antenna edge independently of both spreaders. Maintain real creepage/clearance and stack-up, RF keep-outs, USB/PCIe signal return reference, board via fanout and shielding. If cap size, thermal or stack budgets fail, expand the body or use the separately protected power fallback; never trade recording reliability for an aspirational size.

### Service split: fixed thermal assembly and replaceable modules

- **Fixed upper housing/chassis:** structural frame with board fasteners, CM4 heat spreader and electrically insulating thermal pads against the housing, controlled pressure/stops and accessible factory-service fasteners. This side is not intended for routine removal. Opening the lower service cover must not change CM4 mounting preload or break its thermal interface. Provide electrically safe clearance from metal, a separate RF-transparent window and protection for external connectors.
- **Shell-mounted OLED:** retain the panel behind the fixed housing's viewing window/bezel using a bracket or validated retention method. Route a short FPC/FFC to a locking connector on the carrier with bend-radius and abrasion clearance, strain relief and separate connector access during factory service. Select a pinout/voltage/controller compatible with the intended I²C/SPI interface; see [display selection #82](https://github.com/lmxx1234567/xiaomiauto_usb/issues/82) for low-power, high-temperature optical-stack requirements and candidate 0.96-inch monochrome ZIF panel. No through-cover bending or cable disconnection when replacing SSD/reserve. Keep the panel and ribbon off the main hot path. The end-cap is a housing projection, not a carrier footprint or a display module glued to the PCB. Refer to the exterior design in the allocation drawing; preserve the uninterrupted metal region and its internal contact boss.
- **Lower service cover:** a non-structural removable panel with locating hooks and a small number of captive machine screws into durable inserts (or an independently qualified secure latch). No loose screws, self-tapping plastic threads, adhesive thermal pads or display wiring on this cover. Include anti-rattle retention, safe finger clearance and captive access to SSD fixing screw and reserve connector. Carry connector insertion loads through the fixed chassis, not the cover. The internal carrier stays attached to the fixed frame when the cover is open.
- **Replaceable SSD:** mount the internal M.2 to the bottom, with screw/retainer accessible after removing the lower cover. Design the removable spreader or spring clip so the user can release it independently of the fixed CM4 thermal path and restore its qualified thermal contact; do not depend on pulling apart sticky pads fixed to the service cover. Validate the SSD insertion/removal angle and screw tool access, including the exact two-sided SSD package and insulating clearances.
- **Replaceable energy reserve:** provide a keyed, shrouded, mechanically retained protected module, accessible from the same service side. A low-profile supercapacitor module is preferred unless measured duty/power justifies a certified temperature-rated protected battery. No bare cells or exposed charged terminals; require approved shutdown, unplugging and safe stored-energy isolation before replacement. Not hot-swappable. Keep protection, cell balancing, charge/discharge temperature limits and safe discharge/verification within the qualified design; no ordinary consumer Li-ion battery in parked-vehicle heat. If the 4.8 mm under-PCB budget is insufficient, investigate the corner bay with a carrier notch to use local vertical space. Calculate available bay depth from body walls, fixed frame/insulation, lid display/ribbon zone and service clearance; keep module physically and thermally isolated from OLED and heat path. Do not assume an actual reserve can fit until the measured energy and package are selected.
- **Acceptance:** with the enclosure unpowered and reserve safely isolated, remove only the lower cover, replace representative SSD and reserve modules, and reassemble repeatedly without touching upper fasteners, shifting OLED/FPC, disturbing CM4 pad compression, trapping cables or compromising electrical insulation. Check SSD thermal contact, connector insertion, cover retention/vibration/noise, and data integrity and temperatures after reassembly. Full fixed side disassembly remains a maintenance procedure, not a routine upgrade.

## Product status and controls

Proposed three low-current indicators, driven from measured application states rather than implied success. Color labels describe the intended hardware; pattern provides a second distinction independent of color.

| Indicator | Pattern | Meaning |
|---|---|---|
| Capture (green) | Slow pulse / steady / brief pulse | Starting / media ready for host capture / observed write activity. Media ready is not proof a particular event was recorded. |
| Network (blue) | Off / slow pulse / steady / fast pulse / distinct two-pulse acknowledgment | Offline / setup or association / station path validated / upload active / receipt durably verified. Never conflate upload completion with a verified receipt. |
| Fault (amber) | Steady or repeating pattern | Actionable error; OLED supplies category, with priority to recording/power/storage failure. Offline alone is not a capture failure. |

Dim or turn off noncritical indicators after inactivity. Drive high-frequency activity through rate-limited aggregate events rather than per-write blinking; retain a documented accessible fault pattern without OLED. Hardware watchdog/thermal safety must not depend on UI output.
- OLED: show storage available, capture readiness, Wi-Fi state, queued event count, most recent verified receipt status and actionable fault/temperature. No network name, password, exact private file path or footage. Display can be turned off without affecting capture.
- Short press wakes the display; proposed ≥3 s hold and release requests local Wi-Fi setup only through the [onboarding policy](wifi-onboarding.md). Debounce, release detection and lockout prevent accidental repeated requests; confirm timing and accessibility with actual switch hardware. Recovery/reset is separate/recessed, with explicit local confirmation for destructive operations. Power-fail input is distinct from user controls.

## Next evidence before component freeze

1. Hardware interface/pin cross-check including complete reference pin table, power domains, boot strapping and Type-C role behavior; verify exact industrial wireless module.
2. Source capability/current profile and actual load rail measurements; compare reserve mass/height/ESR and average recharge feasibility. Determine if cold-start meets upstream power authorization before enumeration.
3. Select SSD based on measured simultaneous recording and backup; validate sustained throughput, thermal and power fail behavior. Avoid premature connector or SSD capacity freeze.
4. Native STEP assembly/placement and clearance review; choose a fabricator stack-up, schematic ERC, PCB DRC and separate power/signal/thermal review. No fabrication files or purchases from this architecture study alone.
5. On final hardware rerun USB, recording, isolated network setup, power fail, independent restore, thermal/EMC and full vehicle qualification.

References: [Radxa CM4 product brief, dimensions](https://dl.radxa.com/cm4/docs/radxa_cm4_product_brief.pdf), [hardware design download](https://docs.radxa.com/en/som/cm/cm4/download), [USB capability](https://docs.radxa.com/en/som/cm/cm4/hardware-use/usb), [TI protected supercapacitor architecture](https://www.ti.com/tool/PMP30693), [example industrial SSD](https://transcend-info.com/embedded/product/embedded-ssd-solutions/mte662p-mte662p-i).
