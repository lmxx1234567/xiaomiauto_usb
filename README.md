# XiaomiAuto USB

**An open-source smart SSD enclosure for Xiaomi EVs, designed to preserve important recordings before they are overwritten.**

Dashcams continuously record to a finite storage device. Once it fills, older recordings are overwritten, and valuable evidence can disappear before the owner has a chance to save it.

XiaomiAuto USB combines vehicle-facing USB storage with a backup appliance designed around Xiaomi's recording formats. The goal is to identify important events and automatically archive their complete original files to the owner's NAS over the vehicle's Wi-Fi hotspot. Verified archives can be retained indefinitely, independently of the car's recording cycle.

[Roadmap](docs/roadmap.md) · [Project board](https://github.com/users/lmxx1234567/projects/3/views/1) · [Releases](https://github.com/lmxx1234567/xiaomiauto_usb/releases) · [Contribute](#contribute)

## Product goals

- **Plug in and forget.** A compact enclosure with an internal, replaceable NVMe SSD appears to the car as standard USB storage. Normal recording and playback should continue without modifying the vehicle.
- **Understand Xiaomi recordings.** Interpret the vehicle's directory and file formats, identify key events, and preserve the original video segments, camera views and associated metadata together.
- **Keep a complete, durable archive.** Back up complete events before they are overwritten. Verify each file on the NAS using SHA-256, preserve originals and never replace a verified event with conflicting data.
- **Resume automatically.** Queue recordings locally when connectivity is unavailable, resume interrupted transfers, and reconcile acknowledgements without creating duplicate archives.
- **Keep the owner in control.** Use a private connection to a self-hosted NAS, with no mandatory third-party cloud or subscription. The owner controls archive retention and can restore original files.
- **Make the device easy to live with.** One-time Wi-Fi and NAS setup, reliable offline recording, and a compact enclosure with status visibility, power protection and thermal management.

Recording always takes priority over backup. The first release focuses on sentry events, not continuous upload of all driving footage. Automatic delivery depends on the vehicle providing sufficient power and connectivity; the supported offline and overwrite limits will be documented.

## How it works

```mermaid
flowchart LR
    Car[Xiaomi EV] --> SSD[USB storage / NVMe]
    SSD --> Events[Complete event detection]
    Events --> Queue[Durable local queue]
    Queue -->|Resumable private transfer| NAS[Owner's NAS]
    NAS --> Archive[Verified event archive]
    NAS -->|Verified receipt| Queue
```

The backup reads isolated, read-only views without modifying the source. A matching NAS receipt marks an event as backed up.

## Current progress

The core recording-to-archive pipeline works on a physical prototype. **No vehicle has been qualified for unattended use yet.**

| Workstream | Delivery status |
| --- | --- |
| Device software | Debian package, USB storage emulation, candidate Xiaomi MiCam format parsing, complete-event grouping, durable queue and resumable transfer are implemented. |
| NAS receiver | Source, Dockerfile, Compose deployment, AMD64 and ARM64 container images, verified archive publication and restore are available. |
| Reference hardware | Radxa CM4 with an internal NVMe SSD has demonstrated USB 3.0 connectivity at 5 Gbit/s. A printable prototype enclosure and parts list are available. |
| Concurrent recording and backup | [Physical tests](https://github.com/lmxx1234567/xiaomiauto_usb/issues/53#issuecomment-8235554344) independently restored 60 GB across 40 synthetic events with matching SHA-256. Recording latency and concurrent qualification remain open. |
| Compact production hardware | [Custom carrier design](https://github.com/lmxx1234567/xiaomiauto_usb/pull/99), compact enclosure, power protection, thermal path and status display are in development. Not ready for manufacturing. |
| Vehicle compatibility | Automatic sentry capture, actual directory layouts, power availability, hotspot behavior and long-term reliability remain to be validated on a real vehicle. |

<img src="docs/images/cm4-bench.png" width="420" alt="Reference CM4 prototype with internal NVMe storage and cooling">

*Reference hardware prototype; the final appliance will use a compact custom carrier.*

[Download the latest engineering release](https://github.com/lmxx1234567/xiaomiauto_usb/releases) for device software, NAS deployment assets and prototype CAD. Release tags indicate maturity; there is no vehicle-qualified installation image yet.

## Roadmap

1. Complete concurrent recording and backup qualification, including recovery from interruptions and sustained performance.
2. Validate automatic capture and connectivity on the first documented Xiaomi vehicle and firmware combination.
3. Complete the compact production board, power and thermal validation, enclosure and owner setup experience.
4. Demonstrate long-term unattended operation with independently verified event restoration.

See the [live project board](https://github.com/users/lmxx1234567/projects/3/views/1) and [acceptance requirements](docs/requirements.md) for the current gates.

## Contribute

We welcome Xiaomi EV owners, embedded hardware engineers, storage and networking developers, and anyone interested in self-hosted systems.

- **Vehicle owners:** help document original-drive recording layouts and power/hotspot behavior for specific vehicle and firmware combinations. Start with [capture #1](https://github.com/lmxx1234567/xiaomiauto_usb/issues/1), [connectivity #2](https://github.com/lmxx1234567/xiaomiauto_usb/issues/2), and the [Chinese field test guidance](docs/validation.md#owner-test-zh).
- **Hardware engineers:** review the [custom carrier #26](https://github.com/lmxx1234567/xiaomiauto_usb/issues/26), source power budget, protection, thermal design, enclosure and component selection.
- **Software engineers:** help improve [recording-safe event staging #53](https://github.com/lmxx1234567/xiaomiauto_usb/issues/53), [durable transfer #47](https://github.com/lmxx1234567/xiaomiauto_usb/issues/47), [SSD replacement #92](https://github.com/lmxx1234567/xiaomiauto_usb/issues/92), [Wi-Fi setup #46](https://github.com/lmxx1234567/xiaomiauto_usb/issues/46) and [private connectivity #60](https://github.com/lmxx1234567/xiaomiauto_usb/issues/60).
- **QA and documentation contributors:** help reproduce failures, verify restoration, improve deployment instructions and document compatibility.

Pick an [open issue](https://github.com/lmxx1234567/xiaomiauto_usb/issues) and share a reproducible result or proposed change. Distinguish simulation, physical prototype and vehicle evidence; follow the [contributor instructions](AGENTS.md) and never publish real footage, credentials or private vehicle identifiers. Do not install an unqualified design in a vehicle.

## Documentation

[Vision](VISION.md) · [System design](docs/design.md) · [Requirements and acceptance](docs/requirements.md) · [Storage](docs/storage.md) · [Software development](docs/software.md) · [NAS deployment](server/README.md) · [Hardware development](docs/hardware.md) · [Deployment and releases](docs/deployment.md) · [Validation](docs/validation.md)

## License

The project's original source code, documentation, mechanical CAD sources and generated enclosure designs are available under the [MIT License](LICENSE). Use, modify, distribute and commercialize them freely, provided copyright and permission notices are retained. The project is provided as is, without warranty.

Third-party software, vendor drawings/models, trademarks and referenced materials retain their respective rights and terms. This is an independent community project inspired by [TeslaUSB](https://github.com/marcone/teslausb), with no affiliation with Xiaomi or Tesla.
