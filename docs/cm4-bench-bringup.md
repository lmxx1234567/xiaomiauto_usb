# CM4 physical bench bring-up

**2026-12-30 (China time) · preliminary bench evidence, not vehicle qualification**

<img src="images/cm4-bench-2026-12-30.png" width="480" alt="Powered Radxa CM4 IO prototype with active cooler and blue NVMe SSD">

Owner-provided bench photo, background softened and Ethernet identifier obscured with image editing. Small component details may differ from the original; do not use the illustrative photo as a mechanical or electrical reference. No final enclosure or vehicle installation is shown.

## Device under test

| Component | Observed |
|---|---|
| Compute module | Radxa CM4 RK3576, 2 GB RAM, 32 GB eMMC |
| Carrier | Radxa CM4 IO V1.10 family |
| OS/software | Official Debian 12 R6, kernel 6.1.84-13-rk2410-nocsf; Bench11.2 package verified and installed |
| Storage | Asgard AN3 2 TB NVMe; PCIe 2.0 ×1; Btrfs on independent SSD; root filesystem remains on eMMC |
| Exposed USB storage | 832 GiB (893,353,197,568 bytes) exFAT image, internal SSD only; no physical flash drive required |
| Power and role | Independent 12 V supply; Type-C device/sink, self-powered USB descriptor; VBUS circuit reviewed, reverse current not instrumented |
| Cooling | Existing PWM fan; observed idle stop; 50/60/70/80°C increasing thresholds with 5°C decreasing hysteresis; original kernel protection retained |

## Preliminary host throughput

Mac host, USB mass-storage gadget (writable private bench LUN; FUA enabled). Initial cable negotiated 480 Mbit/s; replacement cable negotiated SuperSpeed (5 Gbit/s) at both ends. Safe host eject emptied the removable logical unit; the same image was checked read-only and reloaded before re-enumeration. This is a reconnect behavior to handle in a product, not proof of unattended recovery.

The smoke test created a unique file in the verified exFAT mount, using 8 MiB blocks of random data repeated across the working set and Darwin `F_NOCACHE`, with `fsync` and successful `F_FULLFSYNC` at write completion. Readback included hashing; each owned test file was removed only after the test. The 16 GiB run calculated throughput from completed bytes with one-second stepped full 60-second windows including the final full window. Decimal MB/s; duration includes final write sync.

| Working set | Write average | Write min full 60s | Read average | Read min full 60s | Integrity |
|---|---:|---:|---:|---:|---|
| 4 GiB | 181.00 MB/s (23.729 s) | N/A | 219.14 MB/s (19.599 s) | N/A | SHA-256 match |
| 16 GiB | 192.23 MB/s (89.369 s) | 181.19 MB/s | 233.00 MB/s (73.732 s) | 232.78 MB/s | SHA-256 match |

No additional DWC3 reset/disconnect or NVMe I/O error was observed in the kernel log during the timed runs after re-enumeration. Spot measurements during the larger run reached CPU thermal zone 44.4°C and SSD 43°C; fan PWM remained 0 at the sampled points. Post-test SMART critical warning and media errors were zero. These are spot checks rather than worst-case thermal measurements.

## Wireless observation

WLAN hardware enumerates and scans; without the external antenna, strongest observed home-network scan RSSI was −46 dBm at 5 GHz and −63 dBm at 2.4 GHz. Not associated; no Wi-Fi throughput or in-car signal test. External antenna routing/clearance must be considered in final enclosure. Network identifiers are deliberately omitted.

## Boundaries and remaining work

- Mac file-level uncached host I/O is not a Linux direct-I/O qualification; the gadget and backing NVMe may cache. No controlled cold remount, SSD-cache exhaustion, full durability, or 2-hour recording/backup concurrency was asserted.
- 832 GiB was chosen to fit the conservative full-logical-size snapshot reserve; an actual full-volume write has not been performed. Efficient COW capacity budgeting remains a product improvement.
- Run Pi 5 reference calibration and formal T02–T06 with recording, snapshot and encrypted receiver concurrency. Confirm vehicle hotspot, actual YU7 file closure/write rate, reverse-current measurements and vehicle thermal behavior before qualification.

[Hardware setup #32](https://github.com/lmxx1234567/xiaomiauto_usb/issues/32) · [Performance qualification #33](https://github.com/lmxx1234567/xiaomiauto_usb/issues/33) · [Pi 5 bench guide](pi5-host-bench-zh.md)
