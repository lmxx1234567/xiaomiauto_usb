# Parallel development and integration gates

Each row can start immediately. The last column states what must be true before the result can be used in a vehicle. GitHub issue labels identify workstreams. Milestones identify integration gates.

| Area and story | Start independently | Handoff and integration dependency |
|---|---|---|
| [area:vehicle #1](https://github.com/lmxx1234567/xiaomiauto_usb/issues/1) · [#2](https://github.com/lmxx1234567/xiaomiauto_usb/issues/2) | Compare USB files before manual export. Independently log power and hotspot transitions. | Supply sanitized directory trees to events, timing traces to state and upload, and power limits to hardware. |
| [area:hardware #3](https://github.com/lmxx1234567/xiaomiauto_usb/issues/3) | Compare board schematics, SSD endurance, power paths and enclosure options. | Deliver a bench BOM to USB. Check the measured vehicle power envelope before installation. |
| [area:usb #4](https://github.com/lmxx1234567/xiaomiauto_usb/issues/4) | Automate gadget setup, teardown and host tests on disposable images. | Hand storage the image lifecycle and state the pressure metrics. Physical qualification needs a SuperSpeed peripheral board. |
| [area:storage #5](https://github.com/lmxx1234567/xiaomiauto_usb/issues/5) | Exercise partial writes and wraparound on a local disk image. | Provide isolated views and a release protocol. Validate crash behavior against the USB writer. |
| [area:storage #92](https://github.com/lmxx1234567/xiaomiauto_usb/issues/92) | Model explicit medium commissioning, interrupted replacement, isolated pending work and receipt/cursor scope. | Preserve appliance identity and prove two-media replacement/recovery before user-service hardware qualification. |
| [area:events #6](https://github.com/lmxx1234567/xiaomiauto_usb/issues/6) | Group synthetic segments, views and metadata. | Emit a stable manifest. Enable vehicle-specific rules only after #1 confirms the layout. |
| [area:state #7](https://github.com/lmxx1234567/xiaomiauto_usb/issues/7) | Replay noisy and missing signals and implement scheduling decisions. | Feed upload a reason and byte budget. Calibrate with #2 and USB latency results. |
| [area:upload #8](https://github.com/lmxx1234567/xiaomiauto_usb/issues/8) | Exercise persistence, retry and quota accounting with a local sink. | Connect the hotspot and tunnel adapters. Match receipts with #9 before releasing queued copies. |
| [area:nas #9](https://github.com/lmxx1234567/xiaomiauto_usb/issues/9) | Validate manifests and atomic publication in temporary directories. | Provide a restricted receiver and restore test. Confirm transport interoperability with #8. |
| [area:sim #13](https://github.com/lmxx1234567/xiaomiauto_usb/issues/13) | Extend the in-process simulator with test subprocesses and loopback networking. | Supply repeatable failure injection to QA and run identical scenarios against real software adapters. |
| [area:sim #31](https://github.com/lmxx1234567/xiaomiauto_usb/issues/31) | Pi 5 USB-A Host simulator: deterministic multi-camera write, delayed close, retention, synthetic path traces and package. | Software tests can proceed without hardware. |
| [area:hardware #32](https://github.com/lmxx1234567/xiaomiauto_usb/issues/32) | Human verifies exact ordered CM4/IO, separate power, wiring and disposable SSD, then hands over remotely accessible fixture. | Manual assembly only; no real YU7 needed. |
| [area:qa #33](https://github.com/lmxx1234567/xiaomiauto_usb/issues/33) | Verify Pi 5 host performance ceiling and benchmark CM4 under recording and encrypted backup. | Requires #32 physical link for final measurement; deliver T02–T06 evidence to #11. |
| [area:qa #10](https://github.com/lmxx1234567/xiaomiauto_usb/issues/10) | Define independent assertions and negative cases using the simulator. | Own the bench and vehicle reports in [#11](https://github.com/lmxx1234567/xiaomiauto_usb/issues/11) and [#12](https://github.com/lmxx1234567/xiaomiauto_usb/issues/12). |

## Milestones

1. **M0 · Feasibility and interfaces.** Run the two vehicle investigations in parallel with board selection and offline software tests. The first software demo is a synthetic multi-view event that survives an outage, is published once and can be restored. If only manual export works, document that limitation and reassess unattended capture before committing to hardware.
2. **M1 · Bench integration.** Join the gadget and snapshot path to the software demo. Measure sustained throughput under concurrent backup, thermal behavior and power loss recovery. Use the [bench checklist](vehicle-check.md#bench-qualification).
3. **M2 · Vehicle pilot.** With an approved power and thermal envelope, compare the original drive, recording alone and recording with backup enabled. Publish a compatibility report tied to the vehicle and firmware version, including rollback instructions.
4. **M3 · Unattended release qualification.** Complete [30 consecutive days of unattended operation](https://github.com/lmxx1234567/xiaomiauto_usb/issues/14), reconcile the full cohort and publish the measured operating envelope.

## Integration dependencies

GitHub's **Blocked by** relationships track the prerequisites for each qualification gate. Prototype work and test preparation can begin while a gate is blocked.

```mermaid
flowchart LR
    Components["Hardware, software and regression tests #3–#10"] --> Bench["Bench qualification #11"]
    Host["Pi 5 simulated host #31"] --> Physical["Physical benchmark #33"]
    Assembly["Human CM4 assembly #32"] --> Physical
    Physical --> Bench
    Field["Vehicle evidence #1 and #2"] --> Pilot["Vehicle pilot #12"]
    Bench --> Pilot
    Pilot --> Release["30-day qualification #14"]
    Sim["Simulator extensions #13"] -. supports .-> Components
```

The simulator extensions (#13, #31) and host-only preparation can progress independently. Use a verified reference host with the CM4 device; a macOS host and the [optional Pi 5/Linux host](pi5-host-bench-zh.md) are distinct test environments. Host compatibility, negotiated link rate and sustained durable write performance must be established on the actual selected host. The dotted line indicates shared test tooling.

## Story tracking

[Project board](https://github.com/users/lmxx1234567/projects/3/views/1) · [Critical issues](https://github.com/lmxx1234567/xiaomiauto_usb/issues?q=is%3Aissue%20is%3Aopen%20label%3Apriority%3Acritical) · [All milestones](https://github.com/lmxx1234567/xiaomiauto_usb/milestones)

Use one `area:*` label for ownership and one priority label for triage. Milestones determine when work is due.

| Label | Meaning |
|---|---|
| `priority:critical` | Resolve an uncertainty that could prevent capture or interrupt recording. |
| `priority:high` | Deliver the backup path, regression checks or qualification evidence. |
| `priority:normal` | Extend test coverage alongside the core delivery path. |

Use an issue for each independently testable story. Record blockers with native issue dependencies, assign the contributor and link the implementing PR. Close only when the story's acceptance evidence is attached. Keep Labels and Milestone visible when reviewing the board.

Use [stable requirement IDs](requirements.md) and attach [acceptance evidence](acceptance.md) to the owning issue. The [milestone list](https://github.com/lmxx1234567/xiaomiauto_usb/milestones) groups stories by release gate.
