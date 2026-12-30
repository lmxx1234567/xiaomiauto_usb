# xiaomiauto_usb

Back up completed Xiaomi EV sentry events over the vehicle's Wi-Fi hotspot to a remote NAS. Recording takes priority. The NAS handles browsing, playback and retention.

**Development status** · The local simulator, bench software pipeline and initial physical CM4 USB3 bench have been demonstrated. No vehicle, board or firmware has been fully qualified. There is no installable car image yet.

[Product vision](VISION.md) · [Performance and reliability requirements](docs/requirements.md) · [Acceptance tests](docs/acceptance.md) · [Roadmap](docs/roadmap.md)

## Try a backup without a car

Use Python 3.11+ and FFmpeg on your PATH. No credentials, privileged mounts or network access are needed.

```sh
python3 -m unittest -v
python3 -m sim scenarios/recovery.json --out runs/demo
python3 -m sim scenarios/integrity.json
python3 -m xiaomiauto_usb.demo --out runs/micam-demo
```

The [Backup software](docs/software.md) also exercises a real filesystem, SQLite queue and receiver subprocess. For vehicle owners, start with the [Chinese field test cards](docs/owner-test-zh.md).

The first scenario generates MP4 clips for two views, queues them offline, simulates source overwrite, interrupts an upload and loses the first receipt. Inspect `runs/demo/nas/archive/one/` and the final JSON trace. Use a new output directory each run or omit `--out` for automatic cleanup.

## Bench package

Download the validated software package and CM4 IO enclosure CAD from [GitHub Releases](https://github.com/lmxx1234567/xiaomiauto_usb/releases). See the [release workflow and checksums](docs/release.md). These are bench previews, not vehicle-qualified releases.

See [Debian package build and verification](docs/package.md) for the portable Pi 5 / CM4 software preview. The [synthetic host bench guide](docs/pi5-host-bench-zh.md) covers USB host recording simulation and software replay without a vehicle.

## Self-hosted NAS receiver

See the [container and Compose guide](server/README.md) for deploying the receiver, pairing a device, upgrading and restoring archives. Offline server images are published with supported release tags.

## Physical prototype

<img src="docs/images/cm4-bench.png" width="400" alt="Radxa CM4 IO board with active cooler, NVMe SSD and USB cable">

*CM4 USB3 prototype (illustrative).*

The first physical bench uses a Radxa CM4, its IO board and an internal 2 TB NVMe SSD. A Mac host negotiated USB SuperSpeed (5 Gbit/s). The 16 GiB preliminary file-level run sustained minimum complete 60-second write/read rates of 181/233 MB/s with verified SHA-256. See [bench bring-up and measurement limits](docs/cm4-bench-bringup.md). Concurrent recording/backup performance and vehicle qualification remain open.

## How the proposed device works

```mermaid
flowchart LR
    Car[Vehicle USB host] --> Disk[Mass storage gadget]
    Disk --> View[Isolated read-only view]
    View --> Queue[Complete events in durable storage]
    Queue --> Link[Vehicle hotspot and encrypted tunnel]
    Link --> NAS[NAS staging and verification]
    NAS --> Archive[Published archive]
    NAS -->|Verified receipt| Queue
```

The first field test must establish whether sentry originals are written to USB automatically. A separate test measures the overlap between USB power, hotspot access and usable NAS connectivity. If the hotspot stops while parked, the device must resume when connectivity returns.

The project adopts the vehicle manual's recommendations for the exposed USB drive. Capacity must be at least 128 GB, sustained reads and writes must each reach 150 MB/s, and the device must operate from −25 °C to 70 °C. These targets still need physical verification.

## Join a workstream

- [Project board](https://github.com/users/lmxx1234567/projects/3/views/1) · [Roadmap and parallel stories](docs/roadmap.md) · [Issues](https://github.com/lmxx1234567/xiaomiauto_usb/issues) · [Milestones](https://github.com/lmxx1234567/xiaomiauto_usb/milestones)
- [System design](docs/design.md) · [Interface agreements](contracts/README.md)
- [Vehicle test sheet](docs/vehicle-check.md) · [Simulator and fault coverage](docs/simulator.md)

Pick an issue by its `area:*` label. Include a reproduction command and distinguish synthetic, bench and vehicle evidence. Follow [contributor instructions](AGENTS.md) and keep public evidence limited to reproducible technical details.

Independent community project inspired by [TeslaUSB](https://github.com/marcone/teslausb). No affiliation with Xiaomi or Tesla.

## License

The project's original source code, documentation, mechanical enclosure CAD sources and generated enclosure designs are available under the [MIT License](LICENSE). Commercial use, modification and redistribution are welcome; retain the copyright and permission notices in copies or substantial portions. The project is provided as is, without warranty, and the license does not qualify any design for vehicle use.

Third-party software, vendor drawings/models, trademarks and other referenced materials retain their respective rights and terms. When distributing project-derived software or enclosure design archives, include the original LICENSE file.
