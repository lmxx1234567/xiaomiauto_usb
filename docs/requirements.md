# Requirements and acceptance

These are targets awaiting qualification. The **Required** column defines the release gate. Stretch targets guide engineering choices. A dash means no separate stretch target. IDs are stable across edits.

A vehicle manual excerpt recommends a branded USB device with at least 128 GB, stable reads and writes of at least 150 MB/s each, and an operating range of −25 °C to 70 °C for driving recording. The project adopts these recommendations. All other thresholds, test windows and margins below are engineering choices. Confirm the relevant manual edition before claiming vehicle support.

## Capture and USB

| ID | Required | Stretch | Test |
|---|---|---|---|
| CAP-001 | Match at least three automatically captured sentry events to their complete USB file sets before any manual export. Exclude an ordinary driving sample. | — | T01, T07 |
| USB-001 | Expose ≥128 GB to the host and negotiate SuperSpeed ≥5 Gbit/s on a capable reference host. Record the actual car link separately. | 512 GB or 1 TB exposed, subject to vehicle limits | T02 |
| USB-002 | Sustained host read ≥150 MB/s | ≥250 MB/s | T02 |
| USB-003 | Sustained host write ≥max(150 MB/s, 1.5 × P60) both alone and during backup | ≥max(200 MB/s, 1.5 × P60) in both modes | T02 |
| USB-004 | Readable USB disk within 10 s of power-on in every cold start and within the vehicle's detection window | ≤5 s | T02, T07 |
| USB-005 | At least 2 h of concurrent recording, snapshots, hashing and upload with zero unexpected USB disconnects, timeouts or slow-drive alerts | 24 h | T02 |

P60 is the maximum rolling 60-second average of all vehicle writes including metadata in MB/s. Use decimal units. If P60 is unknown, a result at 150 MB/s is provisional. USB-002 and USB-003 use separate read and write runs. The vehicle may negotiate a slower link than the reference host.

## Hotspot, transfer and archive

| ID | Required | Stretch | Test |
|---|---|---|---|
| NET-001 | Support 2.4 and 5 GHz Wi-Fi. Automatically obtain a usable IP on the configured vehicle hotspot within 30 s of availability. | Wi-Fi 6 and ≤10 s | T03 |
| NET-002 | Resume a pending upload within 30 s of the full path becoming usable and the transfer policy permitting work | ≤5 s | T03 |
| NET-003 | Useful upload throughput ≥70% of the measured reference on the same route under normal recording load | ≥90% | T03 |
| NET-004 | Respect the configured metered budget, retain queued work at the limit and resume automatically after reset. Report accounted bytes and overhead. | — | T03, T04 |
| EVT-001 | Durably queue each complete eligible event within 60 s of final source closure while powered, with space and a valid source view available. Count snapshot and detection delays. | ≤10 s | T04, T07 |
| EVT-002 | Zero partial, unknown or missing-view events published. Detect changed content under a reused ID without overwriting a verified archive. | — | T04 |
| NAS-001 | Verify 100% of files by length and SHA-256 before publication. Require a matching receipt. Zero duplicate publications under replay. | — | T04, T05 |
| NAS-002 | Restore every archived test event including all expected views and metadata with zero byte mismatches against the source inventory | — | T05, T08 |
| SEC-001 | Authenticate the destination and encrypt traffic. Restrict receiver writes to the backup area. Reject unsafe paths and keep secrets out of reports and logs. | — | T05 |

## Hardware and reliability

| ID | Required | Stretch | Test |
|---|---|---|---|
| HW-001 | Complete assembly starts and operates across −25 °C to 70 °C ambient within component limits and USB performance gates | −40 °C to 85 °C with rated hardware | T06 |
| HW-002 | Stay within the documented and verified supply envelope at startup and peak load. No backfeed, brownout or unsafe temperature. | Single-port power and passive cooling | T06 |
| HW-003 | Document SSD endurance from measured daily writes including snapshot churn, staging and write amplification where applicable. Cover the declared service interval. | ≥5 years estimated life | T06 |
| REL-001 | Recover automatically after 20 controlled power interruptions. Preserve all confirmed durable data and reconcile outstanding receipts. | 1,000 interruptions | T04, T06 |
| REL-002 | Zero device-induced missing clips or recording interruptions across network, NAS, capacity and thermal stress within the qualified envelope | — | T02, T06, T07, T08 |
| REL-003 | 30 consecutive days unattended on one fixed configuration. After recovery, all eligible events are verified and restorable. No unexplained gaps. | — | T08 |
| OBS-001 | Report last verified event time, pending count, oldest pending age, transfer holds, space pressure and detected gaps. Retain status across restart. | — | T04, T08 |

The supported envelope includes the maximum offline interval, event volume, hotspot allowance, minimum usable transfer window and reserved recording capacity. Exceeding it must raise a visible warning. Include every failed observation in the report. See the [acceptance procedures and story mapping](#acceptance-procedures) below.


## Acceptance procedures

A pass applies only to the recorded build and test conditions. Physical prototype results are linked from the [validation guide](validation.md); no complete vehicle qualification is claimed. Simulation results describe only the tested reference paths.

## Release gates

| Gate | Evidence needed | Stories |
|---|---|---|
| M0 · Feasibility | T01 and initial T03 measurements, candidate BOM, offline T04 and T05 prototypes | #1–#10, #13 |
| M1 · Bench | T02 through T06 on the assembled prototype, including concurrent recording and failure injection | #11 |
| M2 · Pilot | T07 on a named vehicle and firmware, following a safe bench result | #12 |
| M3 · Release | T08 plus passing evidence for every required threshold | #14 |

### T01 — Source availability

**CAP-001** · [#1](https://github.com/lmxx1234567/xiaomiauto_usb/issues/1)

Use the [vehicle sheet](validation.md#source-test) to compare a driving clip and three confirmed sentry events before manual export. Record the complete set of files per event and the evidence of closure. If export is manual, report assisted capture and block unattended qualification.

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

Start with [synthetic scenarios](software.md#offline-simulation). Replay missing views, reused names, interrupted writes, wraparound, full storage, corrupted parts and lost receipts. Assert zero incomplete publications, one final directory per valid event, matching receipts and preserved original bytes. Confirm hold reasons, pending age and count before and after recovery. Trigger a low-space warning and verify the recording reserve.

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
[offline reference fixture](storage.md#replaceable-recording-media).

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
