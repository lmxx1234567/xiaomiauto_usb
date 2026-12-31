# Project roadmap

[Project board](https://github.com/users/lmxx1234567/projects/3/views/1) · [Open issues](https://github.com/lmxx1234567/xiaomiauto_usb/issues?q=is%3Aissue%20is%3Aopen) · [Milestones](https://github.com/lmxx1234567/xiaomiauto_usb/milestones)

The [requirements and acceptance criteria](requirements.md) are the source of thresholds and evidence gates; the GitHub board is the current source of task status. Independent design, software and validation preparation may proceed in parallel. Physical work on the same DUT must be serialized.

## Milestones

| Gate | Outcome |
|---|---|
| M0 · Feasibility | Establish source availability and hotspot behavior; validate the offline design with synthetic events and a reference hardware BOM. |
| M1 · Bench | Assemble the prototype and demonstrate USB and fail-closed snapshot/backup operation, concurrent recording, independent restore, power interruption and thermal behavior. |
| M2 · Pilot | Compare the original drive, recording alone and recording with backup on one documented vehicle/firmware configuration following safe bench evidence. |
| M3 · Release | Freeze the configuration, meet every required threshold, and complete 30 consecutive days of unattended operation. |

## Workstreams

- **Capture and connectivity**: [#1](https://github.com/lmxx1234567/xiaomiauto_usb/issues/1), [#2](https://github.com/lmxx1234567/xiaomiauto_usb/issues/2), [#12](https://github.com/lmxx1234567/xiaomiauto_usb/issues/12).
- **Recording-safe performance and endurance**: [#11](https://github.com/lmxx1234567/xiaomiauto_usb/issues/11), [#33](https://github.com/lmxx1234567/xiaomiauto_usb/issues/33), [#47](https://github.com/lmxx1234567/xiaomiauto_usb/issues/47), [#53](https://github.com/lmxx1234567/xiaomiauto_usb/issues/53).
- **Production hardware and media service**: [#25](https://github.com/lmxx1234567/xiaomiauto_usb/issues/25), [#26](https://github.com/lmxx1234567/xiaomiauto_usb/issues/26), [#82](https://github.com/lmxx1234567/xiaomiauto_usb/issues/82), [#92](https://github.com/lmxx1234567/xiaomiauto_usb/issues/92).
- **Owner setup and transport**: [#46](https://github.com/lmxx1234567/xiaomiauto_usb/issues/46), [#60](https://github.com/lmxx1234567/xiaomiauto_usb/issues/60), [#73](https://github.com/lmxx1234567/xiaomiauto_usb/issues/73).

A field observation, offline fixture, physical prototype test, and qualified vehicle release are distinct evidence levels. Link reproductions and accepted issue evidence; never close qualification by proxy. Keep user information out of public reports as described in [AGENTS.md](../AGENTS.md).

## Documentation map

| Document | Purpose |
|---|---|
| [Requirements](requirements.md) | Stable requirement IDs, acceptance procedures T01–T08 and evidence template. |
| [System design](design.md) | Architecture, networking, pairing and onboarding. |
| [Hardware](hardware.md) | Reference platform evidence, production carrier, enclosure and power/thermal design gates. |
| [Storage](storage.md) | Isolated snapshots, recovery and replaceable media contracts. |
| [Software development](software.md) | Local tests, parser, daemon, signals and optional measured performance experiments. |
| [Deployment](deployment.md) | Verified artifacts, test device install, gadget plans, release workflow. [NAS guide](../server/README.md) covers receiver installation. |
| [Validation](validation.md) | Field test sheets, Chinese owner card, synthetic host and evidence limits. |
| [Roadmap](roadmap.md) | Current project contribution and integration structure. |

The former detailed documents, including retired release instructions and early hardware allocations, remain available in the [previous documentation tree](https://github.com/lmxx1234567/xiaomiauto_usb/tree/9a769f7ff8243ef28800f593938782b3844e491e/docs). Their test evidence remains version-specific.

### Migrating older links

Links in older issues or release notes may name retired files on `main`. Use the maintained section below, or the exact [previous documentation tree](https://github.com/lmxx1234567/xiaomiauto_usb/tree/9a769f7ff8243ef28800f593938782b3844e491e/docs) for the version-specific text. Links already pinned to release tags or commits remain unchanged.

| Former documentation | Maintained destination |
|---|---|
| `acceptance.md` | [Requirements: acceptance procedures](requirements.md#acceptance-procedures) |
| `bench12.md`, `package.md`, `release.md` | [Deployment and releases](deployment.md) |
| `carrier-design.md`, `cm4-bench-bringup.md`, `hardware-candidates.md` | [Hardware](hardware.md) |
| `media-service.md`, `storage-recovery.md` | [Storage lifecycle](storage.md) |
| `paired-transport.md`, `wifi-onboarding.md` | [System design: paired transport](design.md#optional-paired-transport) and [onboarding](design.md#local-wi-fi-onboarding) |
| `field-research.md`, `owner-test-zh.md`, `pi5-host-bench-zh.md`, `vehicle-check.md` | [Validation](validation.md), [Chinese field card](validation.md#owner-test-zh), [synthetic host](validation.md#synthetic-usb-host) |
| `simulator.md` | [Software: offline simulation](software.md#offline-simulation) |
