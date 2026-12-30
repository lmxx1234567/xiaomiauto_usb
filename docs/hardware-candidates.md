# M0 hardware shortlist and candidate bench BOM (unqualified)

The objective is a true USB 3 peripheral negotiated at 5 Gbit/s or faster, with
independent data storage, 2.4/5 GHz client Wi-Fi, separate system storage,
reliable power loss recovery and a documented operating envelope. This is
a **paper selection for the bench**, not a purchase instruction or declaration
of automotive qualification. Actual YU7 capture and power evidence remain
later qualification gates; software development does not wait for those tests.

| Candidate (exact revision to confirm) | USB peripheral evidence | Storage / network | Vendor ambient rating | Disposition |
|---|---|---|---|---|
| Radxa CM4 RK3576J industrial SoM + CM4 IO v1.10 | Type-C OTG/HOST, 5 Gbit/s specified; documented USB device-mode procedure; schematic separates OTG and PCIe; real UDC negotiation untested | M.2 2280 NVMe, separate onboard eMMC, optional integrated Wi-Fi 6 | Industrial combination −40 to 85 °C | Preferred bench candidate: strong power-path documentation and separate DC power |
| Firefly ROC-RK3588J-RT PCB v1.1 | USB3 Type-C OTG/DP; upstream board DTS supports dual role, DWC3 OTG and role switching; actual speed untested | M.2 2242 SATA/NVMe (verify stock firmware's mode; default SATA reported), eMMC, independent 2230 Wi-Fi slot | −40 to 85 °C | Alternative; separate wide-voltage DC input, actual USB-C power-policy qualification required |
| ROCK 4D RK3576J v1.12 | USB-A upper OTG port; hardware schematic and optional peripheral overlay; stock device tree evidence defaults to host | PCIe2 x1 FPC-to-NVMe adapter, onboard Wi-Fi | Industrial −40 to 85 °C | Bench fallback only until VBUS source and cable safety proved; do not use generic A-to-A cable |
| FriendlyELEC NanoPC-T6 PCB 2301 / LTS 2310 | USB-C device-mode documentation; upstream Type-C role switch and independent PCIe lanes | PCIe3 x4 M.2 2280; M.2 E-key Wi-Fi | 0 to 70 °C | Room-temperature bench only; fails cold requirement on paper |

## Preferred bench configuration

| Component | Candidate |
|---|---|
| System module | Radxa CM4 RK3576J industrial, 4 GB RAM, 32/64 GB eMMC and integrated Wi-Fi option (exact industrial SKU, radio and antenna rating to confirm) |
| Carrier | CM4 IO v1.10 with 12 V DC input |
| Data SSD | Transcend TS512GMTE662P-I or TS1TMTE662P-I, M.2 2280 industrial NVMe; wide-temperature version, hardware PLP, rated 3.4 W operating (not maximum current) |
| Bench supply | Current-limited regulated 12 V, nominal 2 A or higher if measured startup/peak load calls for it; no vehicle-power connection until qualified |
| Data cable | Known 5 Gbit/s data cable matched to verified host/Type-C roles and mechanical strain relief; verify complete VBUS direction behavior |
| Enclosure | Rigid insulated mount, thermal spreader/heatsink and metal enclosure evaluated in chamber; verify antenna signal and component/accessory ratings |

The CM4 IO v1.10 schematic (sheets 3, 4, 19) routes PCIe independently of the
Type-C OTG path. FUSB302 handles USB-C role control, and FPF2595UCX is a
VBUS load switch with reverse-current blocking specified by its manufacturer.
This is a useful board-level design clue, **not** evidence that every power
state is safe: the forward direction, default USB-C power source preference,
reset, VBUS presence detection and transient overlap all require measurement.
Do not connect a potentially sourcing board to a powered host until verified.
Advertised PCIe lanes and SSD peak ratings do not prove sustainable system
performance; measure negotiated PCIe width and USB link on the exact SKU.

## Alternative configuration

Firefly PCB v1.1 and RK3588J industrial, 4 GB + eMMC; the manufacturer lists
9–36 V input and 13.2 W maximum board consumption, but adding SSD/Wi-Fi can
change peaks. Use only a current-limited bench supply until vehicle envelope,
transient/load-dump and sleep behavior are characterized. The upstream board
DTS has an OTG-capable controller, a separate SATA and WLAN PCIe controller,
as well as a role preference for sourcing VBUS; the last is another reason
to verify power roles. If using the default SATA configuration, use an
industrial 2242 Transcend TS512GMTS580P or TS1TMTS580P (PLP, −40 to 85 °C;
vendor operating consumption 0.73 W, not maximum). Verify exact SSD SKU and
TBW. Candidate industrial WLAN module Advantech AIW-166K3 (AX210 family,
M.2 E-key) requires validation of ARM firmware, drivers, antenna and
dual-band association.

## Board and SSD evidence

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

## Production carrier

See the [compact production carrier allocation](carrier-design.md) for provisional pin groups, power and energy budgets, and the planning envelope. It does not replace the physical bench gates.

## Required bench gates, not passed by this comparison

1. Verify exact industrial board/SoM/accessory revisions and all component ratings.
2. Inspect actual UDC/device tree, board power roles and VBUS current in each
   power sequence on protected bench equipment. No backfeed or unsafe source
   negotiation; do not assume the car USB port can power the complete assembly.
3. Measure cold-start USB readiness and negotiated 5 Gbit/s on reference host,
   SSD link, sustained read/write separately and during snapshots/backups per T02.
4. Measure idle, inrush and simultaneous recording/transfer peak, voltage sag,
   temperatures and available heat rejection; compare with actual vehicle envelope.
5. Repeat power-loss recovery and thermal tests on expendable media within
   verified component limits. Calculate service life from measured daily host
   writes and the exact SSD's rated host TBW. Test Wi-Fi client both bands and
   compare effective upload throughput under recording load.
6. Keep the original drive intact and do not claim vehicle suitability until
   T01/T02/T03/T06/T07 and final 30-day qualification pass.

## Raspberry Pi 5 as a reusable development bench

A Raspberry Pi 5 (including the 16 GB model) is suitable for exercising
ConfigFS mass-storage enumeration, isolated backing-image workflows, queue
recovery and NAS synchronization before procuring the industrial candidate.
The [official OTG whitepaper, section Raspberry Pi 4 and 5](https://pip-assets.raspberrypi.com/categories/685-app-notes-guides-whitepapers/documents/RP-009276-WP-1-Using%20OTG%20mode%20on%20Raspberry%20Pi%20SBCs.pdf#page=7)
confirms the BCM2712 native peripheral port is the USB-C power connector;
its PCIe-attached USB controller is host-only. The native controller is USB
2.0, with a 480 Mbit/s line rate (60 MB/s theoretical before overhead).
Therefore the Pi 5 can **never qualify USB-001/002/003** using its stock
peripheral port, regardless of CPU, RAM, or NVMe speed. Do not connect it to
a vehicle as a qualified recorder. Use a dedicated disposable backing file,
not the active disk or a mounted live volume. Confirm the USB-C power/data
arrangement and current limits on a protected bench; do not improvise two
independent supplies or assume the vehicle can power a Pi 5. A separately
booted test image and the official `dtoverlay=dwc2,dr_mode=peripheral`
configuration are suitable for the bench. Prefer ConfigFS; verify the actual
UDC with `/sys/class/udc` before binding.

This bench option validates functionality only and does not change the
industrial CM4/Firefly qualification plan or the 150 MB/s acceptance target.
