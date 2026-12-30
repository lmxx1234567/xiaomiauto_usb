# System design

[Release requirements](requirements.md) · [Acceptance tests](acceptance.md)

The design below is proposed. The simulator implements a subset of the [interfaces](../contracts/README.md). Protect the vehicle write path even if every network service fails.

## Data source decision

| Observation | Decision |
|---|---|
| Automatically written sentry events can be matched to the vehicle timeline | Prototype a USB mass storage gadget. Compare all segments and camera views. |
| Files appear only after export | Support backup after export and disclose the manual step. |
| Only internal storage or a dedicated card slot is available | Stop the USB deployment and evaluate supported export or download options. |
| Data exists but is not independently playable | Verify original-byte preservation separately from restore and playback through supported software. |
| Power and hotspot availability never overlap | Measure the next wake cycle. If backlog keeps growing, unattended backup is unproven. |

Driving footage alone cannot establish sentry support. Never delete recordings from the active volume or wake a parked vehicle to force a transfer.

## Hardware and USB path

A vehicle manual excerpt recommends a quality USB device of at least 128 GB, stable reads and writes each at or above 150 MB/s, and an operating range of −25 °C to 70 °C for driving recording. Record the model, edition and page before generalizing. The excerpt establishes neither the vehicle's negotiated USB speed nor its recording bitrate.

- Verify SuperSpeed 5 Gbit/s or faster **peripheral** operation in the schematic, device tree, UDC driver and negotiated link. USB 2.0 tops out at 480 Mbit/s before overhead, below the 1.2 Gbit/s payload target. Host-only USB 3 ports cannot qualify a board.
- Prefer separate system media and a high-endurance NVMe SSD with independent PCIe lanes. Budget space for the exposed volume, snapshots and offline events. Check cache exhaustion, write endurance, peak current, inrush, low voltage, cable losses and thermal throttling. Verify component operating ratings and sensor locations.
- Use short data cables, secure mounting, passive cooling and backfeed protection. Do not join independent power supplies directly. Bench supplies and prototypes require separate qualification before vehicle use.
- Boot minimal Linux and configure ConfigFS mass storage before networking. Restrict mount and USB privileges to a dedicated service. Compare host-side reads and writes with a known-good drive. Measure maximum rolling one-second and 60-second aggregate write rates P1 and P60 in decimal MB/s. Include metadata and flushes.
- Bench target for minimum rolling 60-second throughput is read ≥150 and write ≥max(150, 1.5 × P60) MB/s, measured separately. The rolling window and margin are engineering choices. Replay bursts and record P99 and maximum flush latency. A slower vehicle port requires a separate continuity assessment.

## Storage and event boundaries

The vehicle is the sole writer. Never mount the live backing volume on the device. Evaluate a Btrfs snapshot of the backing image mounted through a read-only loop device. A snapshot may contain incomplete writes or stale filesystem metadata. Skip inconsistent views, avoid automated repair and never disconnect a recording host for backup. Fall back to explicit host release if online consistency cannot be proven.

Compare successive views separated by the measured finalization interval. Check completion markers, segment and view membership, content stability and media integrity. Hold unknown layouts for review after firmware updates. Copy confirmed events into independently durable staging before releasing a snapshot. Bound retained blocks because unrelated driving footage also causes churn. Preserve recording space, warn when capture falls behind and report missed events where detectable.

## Connectivity, scheduling and NAS

See the [local Wi-Fi onboarding design](wifi-onboarding.md) for the temporary setup AP and station handoff, and [paired binary transport](paired-transport.md) for the optional tailnet/trusted-LAN path.

Use a configured vehicle hotspot as a client. Evaluate a private tunnel such as Tailscale or an existing VPN and rsync over SSH with pinned host identity and a restricted receiver. Do not expose NAS administration, SMB or SSH to the internet. Store secrets outside the repository. Keep the uploader unprivileged and use SQLite for restart reconciliation. Throttle background reads, checksums and uploads on storage latency, thermal pressure or low power. Alert on prolonged backlog without logging filenames or location.

Estimate transferable GB/day as measured end-to-end MB/s × usable connected seconds / 1000. Remove boot and connection time. At 5 MB/s a daily 2 GB requires 400 seconds. Two minutes deliver only 0.6 GB. Measure tunnel overhead, retransmissions and the monthly tethering allowance. Keep a metered budget and queue work across resets. Plan NAS capacity for the retention period plus independent snapshots. Validate restores before declaring a backup usable.

## References

[TeslaUSB](https://github.com/marcone/teslausb), its [snapshot logic](https://github.com/marcone/teslausb/blob/HEAD/run/make_snapshot.sh) and [archive loop](https://github.com/marcone/teslausb/blob/HEAD/run/archiveloop) inform the design. Recheck licensing before adopting external code. Review the Linux [mass storage gadget](https://docs.kernel.org/usb/mass-storage.html) and [ConfigFS](https://docs.kernel.org/usb/gadget_configfs.html) documentation.
