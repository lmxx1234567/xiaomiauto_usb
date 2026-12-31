# Hardware and industrial design

[Requirements and acceptance](requirements.md) · [Physical validation](validation.md) · [Mechanical sources and BOM](../hardware/enclosure/README.md)

The appliance needs a USB SuperSpeed **peripheral** interface, independent system/eMMC storage, replaceable NVMe data storage and dual-band client Wi-Fi. Component selection below is not automotive qualification. Confirm actual part numbers and every rating, not just a SoM datasheet.

## Reference platform

| Candidate (exact revision to confirm) | USB peripheral evidence | Storage / network | Vendor ambient rating | Disposition |
|---|---|---|---|---|
| Radxa CM4 RK3576J industrial SoM + CM4 IO v1.10 | Type-C OTG/HOST, 5 Gbit/s specified; documented USB device-mode procedure; schematic separates OTG and PCIe; actual commercial CM4 prototype negotiated 5 Gbit/s; industrial SKU not tested | M.2 2280 NVMe, separate onboard eMMC, optional integrated Wi-Fi 6 | Industrial combination −40 to 85 °C | Selected reference topology: strong power-path documentation and separate DC power |
| Firefly ROC-RK3588J-RT PCB v1.1 | USB3 Type-C OTG/DP; upstream board DTS supports dual role, DWC3 OTG and role switching; actual speed untested | M.2 2242 SATA/NVMe (verify stock firmware's mode; default SATA reported), eMMC, independent 2230 Wi-Fi slot | −40 to 85 °C | Alternative; separate wide-voltage DC input, actual USB-C power-policy qualification required |
| ROCK 4D RK3576J v1.12 | USB-A upper OTG port; hardware schematic and optional peripheral overlay; stock device tree evidence defaults to host | PCIe2 x1 FPC-to-NVMe adapter, onboard Wi-Fi | Industrial −40 to 85 °C | Bench fallback only until VBUS source and cable safety proved; do not use generic A-to-A cable |
| FriendlyELEC NanoPC-T6 PCB 2301 / LTS 2310 | USB-C device-mode documentation; upstream Type-C role switch and independent PCIe lanes | PCIe3 x4 M.2 2280; M.2 E-key Wi-Fi | 0 to 70 °C | Room-temperature bench only; fails cold requirement on paper |

The reference CM4 IO board supports independent USB-C OTG and PCIe. The industrial RK3576J and temperature-rated SSD remain candidates; current prototype results used a commercial CM4 and SSD. The original industrial candidate SSD was Transcend MTE662P-I (wide-temperature M.2 2280 with PLP); validate the exact capacity's endurance and peak power. The independent protected 12 V bench supply and proper 5 Gbit/s data cable are not an approved vehicle-power topology. The reference FUSB302/FPF2595 role and VBUS switching require reset, reverse current, role, inrush and transient measurement. Never join independent supplies directly or connect a sourcing board to a powered host.

Raspberry Pi 5 has stock USB2 peripheral capability (native USB-C, 480 Mbit/s line rate) and cannot qualify the recording throughput target as a gadget. Its USB3 host ports may exercise a DUT on a separately powered, disposable setup; see [host test guidance](validation.md#synthetic-usb-host).

## Physical prototype evidence

<img src="images/cm4-bench.png" width="480" alt="CM4 IO prototype with internal NVMe SSD and cooling">

Illustrative prototype; not an assembly drawing.

### Device under test

| Component | Observed |
|---|---|
| Compute module | Radxa CM4 RK3576, 2 GB RAM, 32 GB eMMC |
| Carrier | Radxa CM4 IO V1.10 family |
| OS/software | Debian 12 R6, kernel 6.1.84-13-rk2410-nocsf; engineering package |
| Storage | Asgard AN3 2 TB NVMe; PCIe 2.0 ×1; Btrfs on independent SSD; root filesystem remains on eMMC |
| Exposed USB storage | 832 GiB (893,353,197,568 bytes) exFAT image, internal SSD only; no physical flash drive required |
| Power and role | Independent 12 V supply; Type-C device/sink, self-powered USB descriptor; VBUS circuit reviewed, reverse current not instrumented |
| Cooling | Existing PWM fan; observed idle stop; 50/60/70/80°C increasing thresholds with 5°C decreasing hysteresis; original kernel protection retained |

### Standalone USB file throughput

Mac host, USB mass-storage gadget (writable private bench LUN; FUA enabled). Initial cable negotiated 480 Mbit/s; replacement cable negotiated SuperSpeed (5 Gbit/s) at both ends. Safe host eject emptied the removable logical unit; the same image was checked read-only and reloaded before re-enumeration. This is a reconnect behavior to handle in a product, not proof of unattended recovery.

The smoke test created a unique file in the verified exFAT mount, using 8 MiB blocks of random data repeated across the working set and Darwin `F_NOCACHE`, with `fsync` and successful `F_FULLFSYNC` at write completion. Readback included hashing; each owned test file was removed only after the test. The 16 GiB run calculated throughput from completed bytes with one-second stepped full 60-second windows including the final full window. Decimal MB/s; duration includes final write sync.

| Working set | Write average | Write min full 60s | Read average | Read min full 60s | Integrity |
|---|---:|---:|---:|---:|---|
| 4 GiB | 181.00 MB/s (23.729 s) | N/A | 219.14 MB/s (19.599 s) | N/A | SHA-256 match |
| 16 GiB | 192.23 MB/s (89.369 s) | 181.19 MB/s | 233.00 MB/s (73.732 s) | 232.78 MB/s | SHA-256 match |

No additional DWC3 reset/disconnect or NVMe I/O error was observed in the kernel log during the timed runs after re-enumeration. Spot measurements during the larger run reached CPU thermal zone 44.4°C and SSD 43°C; fan PWM remained 0 at the sampled points. Post-test SMART critical warning and media errors were zero. These are spot checks rather than worst-case thermal measurements.

WLAN enumeration and dual-band scanning were observed; association, antenna performance and in-car signal remain unqualified. The standalone Mac file test is not a Linux direct-I/O, SSD-cache exhaustion or concurrent qualification. A subsequent [120-segment synthetic concurrent run](https://github.com/lmxx1234567/xiaomiauto_usb/issues/53#issuecomment-8235554344) independently restored 60 GB across 40 events; flush tails and other acceptance gates still prevent qualification. See [#33](https://github.com/lmxx1234567/xiaomiauto_usb/issues/33) and [#11](https://github.com/lmxx1234567/xiaomiauto_usb/issues/11) for current aggregate evidence. Do not infer that the vehicle writes or the supply/thermal envelope has been validated.

## Compact production appliance

The [custom carrier #26](https://github.com/lmxx1234567/xiaomiauto_usb/issues/26) is under design review; [the KiCad draft](https://github.com/lmxx1234567/xiaomiauto_usb/pull/99) is not manufacturing-qualified. Target a 110 × 60 mm double-sided carrier and 116 × 66 × 20 mm nominal enclosure (~153 cm³), excluding cable/plug clearances. An 18 mm stretch height is contingent on actual stacks; increase thickness rather than remove safety margins.

| Function | Design target |
|---|---|
| Vehicle interface | USB-C sink/UFP, USB2 fallback, both SuperSpeed orientations, VBUS detection and ESD; no DP alt mode or source VBUS. |
| Recording storage | Independently switched PCIe Gen2 ×1 M-key 2280 NVMe; independent eMMC for system, identity and pairing. |
| Wireless | Integrated dual-band WLAN with a qualified antenna lead and nonmetallic RF window away from the heat spreader, display and high-speed routes. |
| User interface | Shell-mounted low-power status OLED (short locked FPC), three low-duty LEDs, debounced wake/setup button, separate recovery control and power-fail input. |
| Maintenance | Protected UART/reset/boot/test pads for factory recovery, no destructive reset by default. Omit nonessential HDMI, DP display, camera, hub, general headers and wired-network ports. |

![Nominal double-sided allocation](../hardware/carrier/placement.svg)

- Keep a continuous fixed upper metal heat-spreading face (76 mm-width nominal) and a separate 40 mm status end cap with optical and thermal isolation. Use controlled compression insulating thermal pads and a shell boss to contact the SoC; preserve standoffs, tolerances, electrical clearance and RF keep-outs. The 6 mm upper envelope is a design allocation, not a validated thermal result.
- Board-mounted module and lower removable 2280 SSD are on opposing faces. Use an insulated removable SSD spreader independently of the fixed upper thermal path. Lower service cover uses captive fasteners or a qualified secure latch; opening must not disturb module preload, OLED/FPC or RF window. Verify direct service access, vibration, rattling, cable retention and repeated reassembly.
- Place a protected, replaceable energy reserve in a separate local z-stack, not over populated hot components. Prefer appropriately rated supercapacitor if measured energy and load permit. No bare cells, charge access, consumer Li-ion in parked heat, or hot swapping. Require approved shutdown, unplugging and safe stored-energy isolation before service. Verify capacitance/ESR at rated temperature, charge budget, undervoltage and reverse current. A nominal reserve bay is not proof of fit or safe hold-up.
- Status reports media readiness (not proof an event was captured), Wi-Fi state, queue depth, last durable verified receipt, thermal/space/fault state; no footage, credential or private location/identifiers. Short press wakes; intentional long press-and-release requests only the [local onboarding policy](design.md#local-wi-fi-onboarding). Verify actual display operating bounds, button debounce and fail-safe thermal/watchdog independence.

### Review before fabrication

1. Establish exact 300-contact module pin map, NC disposition and power direction/straps against official V1.20 module documentation and the actual selected module. Retain required grounds and references; verify all three mated connectors and exact package CAD. Do not use historical preliminary pin groups as the production pinout.
2. Measure vehicle port capability and actual idle, cold start, peak concurrent load, inrush, sag, reverse current and energy needed for recovery. Protected current limits, brownout and power sequencing precede supply topology or storage reserve freeze.
3. Review native schematic ERC, PCB DRC and connectivity, actual manufacturer stack-up, USB/PCIe controlled impedance, reference continuity, M.2 link and power, ESR, thermal, antenna and mechanical clearance. Obtain verified BOM/assembly and supplier manufacturing outputs; a draft DRC run alone does not establish readiness.
4. Run T02–T06 with exact assembly/power/SSD across rated conditions, then T07 vehicle pilot and full T08 only after prior gates pass. Measure actual daily SSD writes and endurance. Stop on recording gaps, unsafe temperatures or power behavior.

Older component candidates and nominal placement calculations remain traceable in the [former candidate comparison](https://github.com/lmxx1234567/xiaomiauto_usb/blob/9a769f7ff8243ef28800f593938782b3844e491e/docs/hardware-candidates.md) and [early carrier study](https://github.com/lmxx1234567/xiaomiauto_usb/blob/9a769f7ff8243ef28800f593938782b3844e491e/docs/carrier-design.md); the latter is explicitly provisional and superseded by the evolving schematic, not a fabrication source. See [prototype enclosure #25](https://github.com/lmxx1234567/xiaomiauto_usb/issues/25), [display #82](https://github.com/lmxx1234567/xiaomiauto_usb/issues/82), and [drive replacement #92](https://github.com/lmxx1234567/xiaomiauto_usb/issues/92).

## Manufacturer references

- [CM4 product specs](https://docs.radxa.com/en/som/cm/cm4),
  [USB port and OTG](https://docs.radxa.com/en/som/cm/cm4/hardware-use/usb),
  [CM4 IO v1.10 schematic](https://dl.radxa.com/cm4/cm4-io-board/docs/hw/radxa_cm4_io_schematic_v1.10.pdf),
  [CM4 SoM v1.20 schematic](https://dl.radxa.com/cm4/docs/hw/radxa_cm4_schematic_v1.20.pdf),
  [FPF2595 data sheet](https://www.onsemi.com/pdf/datasheet/fpf2595-d.pdf).
- [Transcend MTE662P-I](https://transcend-info.com/embedded/product/embedded-ssd-solutions/mte662p-mte662p-i):
  use the `-I` wide-temperature SKU, not the standard extended-temperature
  version; TBW advertised is maximum-capacity rating, not every SKU.
- [Firefly product specs](https://www.t-firefly.com/products/roc-rk3588j-rt-industrial-single-board-computer),
  [board spec PDF](https://download.t-firefly.com/Spec/Mainboards/ROC-RK3588-RT_ROC-RK3588J-RT_Specification_EN.pdf),
  [upstream DTS](https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux.git/+/master/arch/arm64/boot/dts/rockchip/rk3588-roc-rt.dts),
  [default SATA documentation](https://wiki.t-firefly.com/en/ROC-RK3588-RT/usage_sata.html),
  [MTS580P industrial SATA](https://transcend-info.com/embedded/product/embedded-ssd-solutions/mts580p),
  [Advantech AIW-166](https://www.advantech.com/en-us/products/1-2r51yz/aiw-166k1-aiw-166k2/mod_a587dd65-ea22-4186-9f45-edac5919740f).
- [ROCK 4D spec](https://docs.radxa.com/en/rock4/rock4d),
  [v1.12 schematic](https://dl.radxa.com/rock4/4d/docs/hw/Radxa_ROCK_4D_SCH_V1.12.pdf),
  [USB port](https://docs.radxa.com/en/rock4/rock4d/hardware-use/usb-type-a),
  [FPC connector](https://docs.radxa.com/en/rock4/rock4d/hardware-use/fpc-connector),
  [mainline board patch](https://marc.info/?l=devicetree&m=175129780811860&w=2),
  [Radxa UMS guide](https://docs.radxa.com/en/e/e25/radxa-os/ums). Do not copy
  the example's FUA-ignore setting into a recording design.
- [NanoPC-T6 specs](https://wiki.friendlyelec.com/wiki/index.php/NanoPC-T6),
  [2301 schematic](https://wiki.friendlyelec.com/wiki/images/9/97/NanoPC-T6_2301_SCH.PDF),
  [upstream DTS](https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux.git/+/master/arch/arm64/boot/dts/rockchip/rk3588-nanopc-t6.dtsi).
