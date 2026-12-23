# M0 hardware shortlist (unqualified)

Do not purchase solely from this table. CAP-001 and the field power envelope
are first gates. The goal is a USB **peripheral** at 5 Gbit/s with independent
storage and dual-band Wi-Fi. Host-only ports cannot meet it.

| Part | Preferred field candidate | Alternative bench candidate |
|---|---|---|
| SBC | Radxa ROCK 4D v1.12 industrial RK3576J, 4 GB | FriendlyELEC NanoPC-T6, 2301 schematic revision, 4 GB |
| USB | Upper USB-A port advertised OTG/5 Gbit/s; actual device-mode link and VBUS/backfeed protection TBD | USB-C USB3 with device-mode documentation; Linux UDC SuperSpeed measurement TBD |
| Storage | PCIe Gen2 x1 FPC-to-M.2 M-key adapter; separate eMMC/UFS system | Independent M-key PCIe3 x4, E-key Wi-Fi; separate eMMC system |
| Wi-Fi | Onboard Wi-Fi 6; verify 2.4/5 GHz client, firmware and temperature | Supported RTL8822CE module, antenna; verify driver, rated temperature |
| Temperature | Vendor lists industrial SKU −40 to 85 °C. Confirm **exact** board SKU and all accessories, SSD and enclosure ratings | Vendor specifies 0 to 70 °C: **cannot qualify −25 °C**, bench only |
| Power | Separate 5 V input, vendor recommends 3 A for typical complete board. Actual inrush and peak load TBD | Separate regulated 12 V bench supply; peak load TBD |
| Candidate data SSD | 512 GB or 1 TB industrial high-endurance NVMe with published −40 to 85 °C operating rating and TBW; exact SKU pending measured recording and snapshot workload | Spare NVMe on bench, report exact SKU and endurance; not vehicle qualified |
| Cable/enclosure | Manufacturer-approved OTG data cable and verified backfeed protection; nonconductive mounting, heat spreader, strain relief | USB3 C data cable, separate protected bench supply and enclosure |

Sources: [ROCK 4D product](https://docs.radxa.com/en/rock4/rock4d),
[USB-A port](https://docs.radxa.com/en/rock4/rock4d/hardware-use/usb-type-a),
[FPC](https://docs.radxa.com/en/rock4/rock4d/hardware-use/fpc-connector),
[schematics](https://docs.radxa.com/en/rock4/rock4d/download),
[power](https://docs.radxa.com/en/rock4/rock4d/getting-started/quickly_start),
[UMS](https://docs.radxa.com/en/e/e25/radxa-os/ums),
[NanoPC-T6 wiki](https://wiki.friendlyelec.com/wiki/index.php/NanoPC-T6),
[T6 schematic](https://wiki.friendlyelec.com/wiki/images/9/97/NanoPC-T6_2301_SCH.PDF).

The ROCK 4D PCIe Gen2 x1 link has 500 MB/s theoretical payload capacity before
protocol/implementation overhead. This does not prove 150 MB/s concurrent
recording and backup. Device tree/UDC checks and actual USB speed remain open
on both boards. Do not connect two powered host ports with a generic A-to-A
cable. Use only a supported peripheral cable/power arrangement verified by
schematic review and current measurement.
