# Offline simulation

[Release requirements](requirements.md) · [Acceptance tests](acceptance.md)

Run the commands in the [README](../README.md). Python unit tests use byte fixtures. The scenario runner creates a one-second test pattern with FFmpeg, writes real MP4 bytes in two stages and uses a local receiver. The synthetic completion marker is a test convention. No real car layout is assumed.

## Timeline

A scenario is a JSON array. Each step advances only when invoked. An optional `expect` object checks any exact trace fields and exits nonzero on mismatch. Each trace row contains the step index, result, cumulative payload bytes sent, queued IDs and verified IDs.

| Operation | Inputs and effects |
|---|---|
| begin | Provide an event ID, optional views array (default front) and kind (sentry or drive). Writes the first half of every clip. |
| finish | Provide event and optional view. The last finished view seals a sentry event. |
| set | Change boolean power, hotspot, internet, nas, full, hot, busy or quota. Initially all paths and quota are available. Pressure and full flags start false. |
| tick | Stage eligible events and advance one transfer by up to limit bytes. Optional lose_ack drops the post-commit response. |
| overwrite | Remove one event from the simulated vehicle volume only. A staged copy survives. |
| corrupt | Flip a byte in a staged NAS part for the named event and view. |

Use fresh workspaces and trusted synthetic fixtures only. On simulated power loss, open clips are abandoned, ticks stop and queued files persist. This models logical interruption between steps. It cannot reproduce a torn physical write. The receiver and vehicle adapters can be supplied to `sim.model.Lab`. The CLI does not change host Wi-Fi, mount volumes or control real power.

## Coverage and gaps

| Domain | Exercised today | Next failure cases | Required evidence |
|---|---|---|---|
| Recording | Missing views, interrupted recording, driving clip exclusion, overwritten source | Delayed metadata, zero bytes, corrupt container, split events, burst events, OTA layout changes | Parser fixtures and sanitized real samples |
| Identity | Same ID with changed view, repeated scan | Clock rollback, timezone changes, duplicate timestamps, multi-vehicle collisions | Deterministic parser and receiver tests |
| Storage | Copy before overwrite, queued work across power cycles | Snapshot exhaustion, inode limits, read-only remounts, queue database damage, stale locks | Disposable filesystem and process tests |
| Network | Hotspot off, associated without internet, NAS offline, byte budget, quota pause | DHCP expiry, DNS failure, tunnel relay, flapping, packet loss, quota rollover, expired credentials | Loopback transport and field traces |
| Receiver | Full flag, partial upload, hash mismatch, lost receipt, conflict | Concurrent senders, crash during rename, permission denial, path traversal, NAS rollback, independent restore | Isolated receiver integration tests |
| Scheduling | Thermal and USB pressure pauses | Threshold oscillation, backlog starvation, stale sensors, reboot loops | Signal replay and sustained-load bench tests |
| Physical | Software-level power transitions only | Brownouts, USB resets, unstable cable, slow enumeration, thermal throttling, sudden power cuts | Instrumented bench and vehicle |

The local model runs without actual sockets or process termination. [Issue 13](https://github.com/lmxx1234567/xiaomiauto_usb/issues/13) tracks adapter isolation and loopback failures. [Issue 10](https://github.com/lmxx1234567/xiaomiauto_usb/issues/10) tracks independent regression assertions. Bench rates and operating temperature cannot be inferred from local timings.
