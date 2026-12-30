# Acceptance and evidence

Use [requirements](requirements.md) for thresholds. A pass applies only to the recorded build and test conditions. All physical results are currently **untested**. Simulation results describe the reference model only.

## Release gates

| Gate | Evidence needed | Stories |
|---|---|---|
| M0 · Feasibility | T01 and initial T03 measurements, candidate BOM, offline T04 and T05 prototypes | #1–#10, #13 |
| M1 · Bench | T02 through T06 on the assembled prototype, including concurrent recording and failure injection | #11 |
| M2 · Pilot | T07 on a named vehicle and firmware, following a safe bench result | #12 |
| M3 · Release | T08 plus passing evidence for every required threshold | #14 |

### T01 — Source availability

**CAP-001** · [#1](https://github.com/lmxx1234567/xiaomiauto_usb/issues/1)

Use the [vehicle sheet](vehicle-check.md) to compare a driving clip and three confirmed sentry events before manual export. Record the complete set of files per event and the evidence of closure. If export is manual, report assisted capture and block unattended qualification.

### T02 — USB and concurrent load

**USB-001, USB-002, USB-003, USB-004, USB-005, REL-002** · [#4](https://github.com/lmxx1234567/xiaomiauto_usb/issues/4), [#11](https://github.com/lmxx1234567/xiaomiauto_usb/issues/11)

Use a dedicated image and a reference host capable of exceeding the target. Record controller, negotiated speed, exposed bytes and cable. Time ten cold boots from applied power to a successful host read with networking disabled. Replay measured bursts and flushes. Run sequential reads and writes separately beyond RAM and SSD cache, then repeat writes during active snapshots, hashing and a backlogged encrypted transfer. Verify transfer progress during normal recording.

Log one-second byte counts, minimum rolling 60-second throughput, P99 and maximum flush latency, temperature, resets and alarms. Repeat near the capacity reserve. Report any throttling and stop on lost recording. A standalone SSD benchmark cannot qualify this path.

For host compatibility, test normal initial enumeration and existing mounted
write/flush continuity across a host session lock as separate cases; do not
treat them as equivalent or bypass the host's security policy. Verify the same
disposable media identity and independent restored SHA after an authorized
reconnect. Compare removable versus fixed local-media semantics under normal
host access only, retaining FUA, safe eject/recovery and the original image.
A fixed-medium experiment does not establish that a locked host will accept
new media. See [#66](https://github.com/lmxx1234567/xiaomiauto_usb/issues/66).

### T03 — Hotspot and transfer

**NET-001, NET-002, NET-003, NET-004** · [#2](https://github.com/lmxx1234567/xiaomiauto_usb/issues/2), [#7](https://github.com/lmxx1234567/xiaomiauto_usb/issues/7), [#8](https://github.com/lmxx1234567/xiaomiauto_usb/issues/8)

Use a controlled AP for both bands and confirm behavior on the vehicle's supported band. Timestamp hotspot availability, IP assignment, external reachability, tunnel readiness, receiver writability and first resumed payload byte with a monotonic clock. Repeat ten times and report the worst elapsed time for each limit. Log policy holds separately. Test a hotspot with no upstream, network flapping, an unavailable NAS and recovery after lock and wake.

Alternate at least three equal-duration reference and backup transfers using the same device, payload, tunnel route and NAS. Divide unique verified payload bytes per second by the matched reference rate. Report each pair and use the median ratio. Include retries in elapsed time. Test a small artificial quota, rollover and restart. Compare measured daily capacity against new events and document the backlog drain time.

For concurrent capture, report generated source bytes and unique verified
archive bytes **within the same recording window**, separately from any
post-recording drain. Distinguish in-window verified throughput, framed or
acknowledged transfer rate, and interface/carrier bytes; none is a substitute
for the others. Record outstanding events/bytes at the deadline, the longest
durable queue-entry delay, and independent SHA for archived and retained
pending events. Compare optional implementations with identical frames,
budgets, receiver durability and full restore checks; report CPU and peak
memory alongside throughput. See [#47](https://github.com/lmxx1234567/xiaomiauto_usb/issues/47),
[#53](https://github.com/lmxx1234567/xiaomiauto_usb/issues/53) and
[#73](https://github.com/lmxx1234567/xiaomiauto_usb/issues/73).

### T04 — Queue and failure replay

**NET-004, EVT-001, EVT-002, NAS-001, REL-001, OBS-001** · [#5](https://github.com/lmxx1234567/xiaomiauto_usb/issues/5), [#6](https://github.com/lmxx1234567/xiaomiauto_usb/issues/6), [#10](https://github.com/lmxx1234567/xiaomiauto_usb/issues/10), [#13](https://github.com/lmxx1234567/xiaomiauto_usb/issues/13)

Start with [synthetic scenarios](simulator.md). Replay missing views, reused names, interrupted writes, wraparound, full storage, corrupted parts and lost receipts. Assert zero incomplete publications, one final directory per valid event, matching receipts and preserved original bytes. Confirm hold reasons, pending age and count before and after recovery. Trigger a low-space warning and verify the recording reserve.

Use the actual parser, persistent queue and receiver for bench qualification. Timestamp final source close and durable queue commit. Kill and restart each isolated test process at staging, upload, publication and acknowledgment boundaries. Verify automatic recovery and account for every input. Virtual ticks cannot prove time limits or physical power safety.

**Recording-media replacement ([#92](https://github.com/lmxx1234567/xiaomiauto_usb/issues/92)).** On disposable SSD images, begin with
medium A holding one independently verified archive and one pending event.
Safely stop/detach A. Medium B must remain held until explicit commissioning;
interrupt commissioning once, reconcile, then capture and independently
restore a B event. Reinsert A deliberately and recover or clearly hold the
original pending event. Verify that appliance identity, Wi-Fi and NAS pairing
are unchanged, and A's receipts/cursors cannot authorize B cleanup or skip B
data. Missing, unrecognized or failing media must retain pending status, not
appear empty. No automatic formatting or hot-swap qualification. Repeat on
authorized physical media before final hardware release. See the
[offline reference fixture](media-service.md).

### T05 — Receiver and restore

**NAS-001, NAS-002, SEC-001** · [#9](https://github.com/lmxx1234567/xiaomiauto_usb/issues/9)

Reject mismatched host identity, invalid credentials, out-of-root writes, traversal, symlinks, extra files, missing files and altered hashes. Verify the restricted account and encrypted transport. Test duplicate submissions and interruption around atomic publication. Inspect logs for secrets. Restore into an empty directory and compare every path, size and SHA-256 to an independently preserved source inventory. Report mismatches, duplicates and missing items separately.

### T06 — Environment and power

**HW-001, HW-002, HW-003, REL-001, REL-002** · [#3](https://github.com/lmxx1234567/xiaomiauto_usb/issues/3), [#11](https://github.com/lmxx1234567/xiaomiauto_usb/issues/11)

Review operating ratings before chamber tests. Use a protected bench supply and expendable media. Measure idle, inrush and concurrent peak current, voltage sag and reverse current. Compare with the verified port budget. Test cold boot, intermediate temperatures and hot steady-state operation. Repeat T02 at the rated endpoints. Insufficient ratings block the affected test and release claim.

Randomize power cuts across writing, flush, snapshot, staging, transfer and receipt processing. Record injection points and check restored files, drive readiness and queue recovery after every cut. Distinguish in-flight data from acknowledged durable writes. Estimate service life using rated host TBW divided by measured daily host TB and 365. Use consistent units and avoid counting write amplification twice.

### T07 — Vehicle pilot

**CAP-001, USB-004, EVT-001, REL-002** · [#12](https://github.com/lmxx1234567/xiaomiauto_usb/issues/12)

Over 7–14 days, compare the original drive, the prototype alone and the prototype with backups. Check ten cold starts and at least ten confirmed events across all views. Record detection time, queue latency, write gaps, upload windows, traffic and alarms. Stop on abnormal power, thermal warnings, drive loss or a recording gap. Safely restore the original drive. Classify unexplained gaps as unresolved.

### T08 — Unattended release

**REL-002, REL-003, NAS-002, OBS-001** · [#14](https://github.com/lmxx1234567/xiaomiauto_usb/issues/14)

Freeze the configuration and declare the offline window, traffic allowance, daily load and drain deadline in advance. During 30 consecutive days, include routine vehicle shutdowns and reconnections. Require no operator recovery. Reconcile the independent event list, queue, receipts and restored files by the deadline. Count missing or extra events, views and duplicate publications. Re-run T05 restore checks for the full cohort. Restart the window after a reliability failure or build change.

## Report template

Duplicate one row per requirement and test combination. Use **Pass**, **Fail**, **Blocked** or **Untested**. Include a sanitized link to the observation and the measured value with units. A missing denominator, unresolved gap or untested required condition blocks release.

| Requirement | Test | Build / vehicle / firmware | Evidence level | Sample count | Observed / required | Result | Evidence / issue |
|---|---|---|---|---:|---|---|---|
| USB-003 | T02 | — | Bench | 0 | — / max(150, 1.5 × P60) MB/s | Untested | #11 |
