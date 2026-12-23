# Integration agreements v1

These boundaries allow each workstream to start with local test doubles. The example uses invented media names. Vehicle-specific detection belongs in the parser.

| Producer → consumer | Agreement |
|---|---|
| USB → storage | One active writer. Offer a snapshot identifier, immutable read-only root and explicit release. An invalid view cannot produce a completed event. |
| Parser → queue | Supply original files plus a UTF-8 manifest. Persist the staged copy and queue entry before releasing the view. |
| Signals → scheduler | Track power, hotspot association, internet, NAS access, quota and recording pressure separately. Unobserved signals remain unknown. An optional nonnegative payload budget limits each tick; unknown/invalid budget holds, absence uses the configured default. |
| Scheduler → uploader | Each decision includes a reason and maximum payload bytes. Zero suspends background transfer. Recording never waits for upload. |
| Uploader → NAS | Stage under a device and event key. Verify all declared sizes and SHA-256 hashes. Publish by same-filesystem rename only after verification. |
| NAS → uploader | Return the SHA-256 of the exact manifest bytes after durable publication. A matching receipt releases the queued copy. Never delete the source volume's files. |

## Manifest

See the [synthetic example](examples/manifest.json). Version 1 uses opaque device and event IDs and a nonempty array of files sorted by name. Each file has a unique relative name, byte count and lowercase SHA-256. Reject absolute paths, traversal, symlinks and undeclared files. Preserve the exact manifest bytes for retries. The simulator uses simple ASCII identifiers and a single device.

An identical key and manifest returns the original receipt without retransmitting. A different manifest at the same key is a conflict. Quarantine it without replacing a valid archive. Derive stable IDs using more than wall time or a recyclable filename.

## Lifecycle

Observed → incomplete or eligible → staged → transferring → verifying → acknowledged. Timeouts return to staged. Recover partial transfers by confirmed offsets and final hashes. A lost receipt triggers reconciliation before retry. Keep credentials outside manifests and logs. A disconnected hotspot provides no proof of lock state.

The simulator models the protocol on trusted synthetic data. Production durability, hostile input validation and authentication remain separate acceptance items.
