# Mechanical M0: low-profile COTS prototype and fit gauges

> **Current: [V2.3 engineering tray](v23/README_CN.md)** uses only four peripheral M2.5 PCB mounts and two passive dielectric compression stops; preserves V2.2 symmetric metal-post interfaces, unchanged lid and vent pattern. Earlier versions remain historical; physical fit and vehicle qualification remain pending.

**BENCH ONLY. Not vehicle-qualified; no physical board, printing, fitting, purchase or vehicle power work.** Glovebox shape, opening and available space are not measured. Dimensions are nominal millimetres.

## CAD deliverables
Install the pinned CadQuery version in requirements.txt; run `python3 enclosure.py exports`. Edit dimension constants and regenerate; use `python3 generate_3mf.py exports` with OpenSCAD, then `python3 validate_exports.py exports`. The repository tracks source and small validation records; exported geometry is generated locally. The separately delivered design ZIP includes all exports and a preview. Include the root [MIT License](../../LICENSE) when distributing the original project's generated enclosure designs; external vendor models are not relicensed. Import STL or 3MF in Bambu Studio as a generic model (3MF contains geometry only, no profile or G-code). STEP is for CAD editing. Print none without reviewing dimensions.

| Part | Bounding box | Purpose |
|---|---|---|
| cm4_io_tray + cm4_io_lid | 176 × 106 × 34 assembled | Low-profile open data-side and DC-end bench tray; carrier datum verified |
| fit_cm4_io_body | 176 × 106 × 34 | Body clearance |
| fit_cm4_io_with_cable | 211 × 141 × 34 | Planar allowance of 35mm on one long side and one end, NOT measured plug/bend radius |
| fit_pi5_side_bay_concept | 120 × 105 × 35 | Pure size concept for Pi 5 + side-by-side raw M.2 2280/adapter; no electrical or mounting design |
| fit_future_160x80x25 | 160 × 80 × 25 | Upper final target mockup |
| fit_future_150x75x20 | 150 × 75 × 20 | Lower final target mockup |

Use the frame first with all corners, orientation and opening clearance. These are open frames with posts, not continuous solid envelopes: use an expendable sheet/straightedge at the height to double-check interior obstructions and a sample plug/cable to check its three-dimensional route. No trial should force the compartment closed. A separate power box or cables may need more space than the gauge; locate separately.

## Sourced mechanical evidence, Radxa CM4 IO V1.10
Official [dimension drawing](https://dl.radxa.com/cm4/cm4-io-board/docs/hw/radxa_cm4_io_dimensions_drawing.pdf), [DXF top and bottom archive](https://dl.radxa.com/cm4/cm4-io-board/docs/hw/radxa_cm4_io_2d_dxf_v1.10.zip), [STEP V1.10 archive](https://dl.radxa.com/cm4/cm4-io-board/docs/hw/radxa_cm4_io_3d_stp_v1.10.zip). Vendor files not bundled; download from manufacturer.

- Drawing PCB **160 × 90**. STEP coordinates align long axis X from camera connectors toward DC end, Y from data-port edge toward opposite edge, Z=0 PCB bottom and Z=1.6 PCB top. STEP origin normalized by adding 3.5 to each horizontal coordinate (drawing's nominal datum; model edge tolerance ~0.03).
- STEP bare carrier 236 solids, overall X=−3.50…156.51, Y=−6.295…86.53, Z=−2.15…17.90, resulting **160.01 × 92.825 × 20.05**. Excludes SoM, NVMe, plugs, cables, heat spreader and enclosure.
- Selected 8 × nominal Ø2.6 carrier holes, STEP normalized centres: (3.50,3.50), (3.49,52.53), (11.00,8.03), (11.00,77.03), (61.50,3.53), (61.50,52.53), (145.00,8.03), (145.00,77.04). Four CM4 module holes and existing central standoff excluded. Drawing corroborates 3.5, 49, 58, 69 & 134 spacing; STEP provides model values, not manufacturing tolerance.
- Tallest STEP component group USB2 stacked connectors Z≈17.9, LAN Z≈15.15; maximum under-PCB protrusion 2.15mm. PCB bottom in tray at Z6, leaving 1.45mm nominal under-board protrusion clearance from the 2.4mm floor. Lid inner plane 31.6 gives nominal 7.7mm margin above tallest bare carrier component.
- Module and M.2 socket locations shown in official drawing/STEP. Plug body and cable service loops omitted. Full CM4 SoM+heat spreader and independent industrial NVMe M.2 2280 are NOT asserted to fit: add their exact installed CAD and antenna clearance to physical checks.
- Bare carrier exceeds 75–80mm final width and equals/exceeds 150–160mm length before enclosure. COTS cannot reach phone/power-bank footprint; a smaller custom carrier is the later path, not a resized case.

## Raspberry Pi 5 (software bench only)
Official [mechanical drawing](https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-mechanical-drawing.pdf): 85 × 56mm PCB, nominal 4 × Ø2.7 mounting holes at X=3.5/61.5 and Y=3.5/52.5; 58×49 pattern. Right-hand ports extend 3mm beyond PCB. USB-C centre 11.2 and micro-HDMI centres 25.8, 39.2 from left PCB edge. Drawing expressly says dimensions approximate/reference only, not production data; not all components shown. Ethernet/USB stack height not dimensioned. No board-specific Pi tray released; size mockup reserves a conceptual side bay for SSD adapter/FFC which must be selected and measured. Pi5 is USB2 gadget software bench, not evidence of the required 5Gbps vehicle interface or thermal qualification.

## Assembly and qualification limits
- Tray base/lid thickness 2.4mm, eight 5.5mm bosses with 2.8mm through-holes, intended for M2.5 fasteners for first test. Verify screw head/washer/PCB copper keepout, use insulated fasteners/standoffs and clearance under base (feet), do not force misaligned holes. Lid corner pilots Ø2.5 and clearance Ø3.3 for candidate M3 short screws; test before assembly. No thread engagement/insert strength qualification. Open side cutouts avoid inventing tight connector geometry and expose board: prototype bench only, no conductive loose objects, cover and strain-relieve wiring, disconnect power before lid removal or SSD service.
- Vents in lid/base; do not block or put flat on insulating carpet. Use metal spreader/conduction path and electrically insulated thermal interface as actual thermals require. No passive cooling margin or automotive compliance claimed. Measure simultaneous recording+transfer hotspot temperatures and worst ambient, including glovebox stagnant air. Perforations do not prove cooling.
- ASA or suitable PC blend is a candidate only after verifying exact filament manufacturer HDT/creep under load, printer profile, fumes ventilation and heat-cycle tests. PLA and ordinary PETG not recommended in hot car. Printed gauges only briefly, unpowered and removed after measuring. Automotive flammability/crash safety not claimed. Keep RF antenna away from metal and verify cable ratings.
- Use compatible 12V current-limited bench supply, separate off-device power/converter/hold-up module now. No car connection until VBUS roles, backfeed, transients and actual supply verified. Space/cooling for DC converter, input protection/fuse, reverse blocking and supercapacitor hold-up depend on measured peak power, voltage range, required shutdown energy and actual module/terminal bend radius. No assumed reserve size or ordinary lithium battery suitability for high-temperature glovebox. If hold-up required, size from measured load/shutdown time, rated supercapacitor temperature/voltage/ESR, balance/protect, qualify separately; no generic lithium powerbank approved.
- No enclosing dash wiring, drilling, permanent adhesive or vehicle operation. Verify access to module screws, SSD retention, antenna, power and USB before fit/thermal tests.

## Validation
CAD generation checks valid BRep and one connected solid. Each STL binary mesh checked for no degenerate triangles, every undirected edge appears exactly twice, and bounding boxes agree with CAD. STEP/3MF geometry accompany. OpenSCAD separately imports STL and exports 3MF. See exports/mesh_validation.txt and exports/metrics.json. Volume converted to equivalent grams at 1.24g/cm³ (not slicer prediction). Bambu Studio slicing, physical print, material behavior, installed component fit, cable routing, glovebox fit and qualification are not verified. Do not label this as a production enclosure.

Optional check: run `python3 check_vendor_fit.py '/path/Radxa CM4 IO V1.10.stp'`. All 236 official bare-carrier solids tested against tray and mounted lid; no intersections above 0.01 mm³ detected (exports/vendor_clearance.txt). This excludes add-on parts, manufacturing variation and actual fasteners. The 3MF archives were generated from the validated STL; generic Bambu Studio import has not been tested on a user computer.
