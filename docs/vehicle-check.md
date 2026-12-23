# Vehicle and bench evidence sheet

[Release requirements](requirements.md) · [Acceptance tests](acceptance.md)

Use one report per model, firmware and board revision. Record only relative times and anonymous aliases. Exclude video, precise location, VIN, plates, network identifiers and secrets.

## Source test

- Model / year / trim / firmware / manual edition and page ______
- Supported media, port, capacity, speed, filesystem, partitions, formatting steps ______
- Back up and retain the original drive. Only format a blank spare. Stop writing and remove it per the manual while parked.
- Capture a baseline directory tree. Compare routine driving footage with three independent vehicle-confirmed events in a permitted setting. Do not provoke impacts. Inspect read-only before manual export. If necessary, repeat after export and compare.

| Sample | Relative time | Automatic or exported | Sanitized path, size, mtime | Views, duration, index, playback |
|---|---|---|---|---|
| Driving | | | | |
| Sentry 1 | | | | |
| Sentry 2 | | | | |
| Sentry 3 | | | | |

## Power and hotspot

Verify that the meter preserves negotiation speed. Log without opening doors or waking the car through its app. An uninterrupted observation only establishes a lower bound. Start with a laptop on the vehicle hotspot and a small synthetic upload. Disable other routes and repeat with the board. Measure upstream throughput to the NAS separately from local Wi-Fi link rate.

| Phase | Observation and USB power interval | Lowest V / peak A | Hotspot association / internet / tunnel | NAS writable seconds / MB per second |
|---|---|---|---|---|
| Unlock and boot | | | | |
| Locked, sentry off | | | | |
| Locked, sentry on | | | | |
| After event | | | | |
| Next unlock | | | | |

Record automatic restart, Wi-Fi band, tethering limits, relay or direct connection, metered bytes, daily new GB, daily transfer capacity and maximum offline days. Distinguish missing observations from observed outages.

## Bench qualification

- [ ] Record host, board, kernel, cable, power supply, SSD, drive capacity, UDC negotiated speed and boot-to-ready time.
- [ ] Measure P1 and P60 as defined in [design](design.md). Test sustained reads and writes separately with working sets larger than physical memory and SSD cache. Use direct I/O or controlled flushing. Capture latency as well as rolling rates.

| Condition | Minimum rolling 60 s read / write MB/s | P99 / max latency | Temperature / peak power | Errors / resets |
|---|---|---|---|---|
| Reference drive | | | | |
| Gadget alone | | | | |
| 2 h with snapshots, hashing and upload | | | | |
| Hot, near capacity, reconnecting | | | | |

- [ ] Test 20 random power cuts on expendable media. Verify acknowledged durable writes, partial-event rejection, restart reconciliation and restored hashes.
- [ ] Validate rated components and enclosure in controlled conditions within their safe limits. Test cold start at −25 °C and sustained load after thermal stabilization at 70 °C. Record internal and ambient temperatures. Mark missing evidence explicitly.

## Pilot

Start with recording alone. Enable uploads only after the baseline passes. Check 10 cold starts and at least 10 matched events over 7–14 days, including all views. Compare timestamps and gaps, meter usage and restore hashes. Stop on disconnects, missed recordings, power faults or thermal warnings. Safely restore the original drive. Report pass, fail or untested per condition.
