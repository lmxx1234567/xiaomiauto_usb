# Release requirements

These are targets awaiting qualification. The **Required** column defines the release gate. Stretch targets guide engineering choices. A dash means no separate stretch target. IDs are stable across edits.

An owner-supplied manual excerpt recommends a branded USB device with at least 128 GB, stable reads and writes of at least 150 MB/s each, and an operating range of −25 °C to 70 °C for driving recording. The project adopts these recommendations. All other thresholds, test windows and margins below are engineering choices. Confirm the relevant manual edition before claiming vehicle support.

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

The supported envelope includes the maximum offline interval, event volume, hotspot allowance, minimum usable transfer window and reserved recording capacity. Exceeding it must raise a visible warning. Include every failed observation in the report. See [acceptance procedures and story mapping](acceptance.md).
