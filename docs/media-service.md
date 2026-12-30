# Replaceable recording media and durable identity

Status: offline reference fixture for [#92](https://github.com/lmxx1234567/xiaomiauto_usb/issues/92), not an implemented drive adapter. The compact appliance has independent boot/configuration storage and a replaceable recording SSD ([#25](https://github.com/lmxx1234567/xiaomiauto_usb/issues/25), [#26](https://github.com/lmxx1234567/xiaomiauto_usb/issues/26)).

## Service boundary

| State | Required behavior |
|---|---|
| No verified mount, failed or unknown medium | Hold recording/backup/cleanup; retain per-medium last-known pending state. Do not infer an empty volume. |
| Commissioning | Explicit owner service action after safe shutdown and storage-energy isolation; persist a pending record before selecting the verified candidate. Never automatically format or recover a different medium. |
| Selected, validated medium | The live mount and sole-writer isolation must be proven separately; use only this medium's COW/views, scan cursor and immutable queue/spool/receipt scope. |
| Known but inactive medium | Preserve pending work and cursor; require explicit safe reselection. A failed candidate can be canceled without deleting its record or the prior medium's backlog. |

Keep appliance identity, boot configuration, network profile, NAS pairing and
appliance-wide traffic policy on independent durable system storage. The
recording medium holds its own source data, snapshot/COW state and pending
payload copies. Maintain a boot-side registry of explicitly commissioned
identities and last-observed summaries; these summaries are not live counts
when a medium is absent. Unknown counts remain unknown, never zero.

The actual adapter must pin verified physical/namespace and filesystem
identity plus the appliance's commissioning record. A path, label, mtime,
size, copied filesystem UUID or a product descriptor alone is insufficient.
Fence actual mount handles, gadget backing, spool and snapshot generation
through each operation, including concurrently arriving receipts; verify safe
power-off removal, replacement and restore before vehicle qualification.
Never place the only copy of configuration or private keys on the replaceable
recording SSD or publish actual media identifiers.

## Offline reference and acceptance

`sim/media_service.py` uses a FULL-synchronous SQLite boot-side registry
with synthetic appliance labels and an injected mount-proof oracle. A
commissioning record and selected medium are updated transactionally; an
interrupted or canceled candidate cannot become ready implicitly. Only the
exact verified candidate can complete; competing commissions permit one
pending transition, and the prior medium's cursor and summary survive.
Transfer summary changes do not move the scan cursor.

The fixture uses a SHA-256 namespace over the synthetic medium binding and
validated original event identity for the existing v1 event field, while
retaining the same appliance/device identity. This is a candidate mapping,
not a production migration or proof that source event identities are unique
within a medium. Existing archives and receipts are untouched.

`tests/test_media_service.py` uses two disposable filesystem roots and the
actual local Queue and Receiver: A has a verified archive and pending event;
B remains held until commissioning, including reopening across the pending
boundary. B reuses the same original event name and content as A but has a
different manifest digest. Replaying A's receipt must fail and preserve B's
spool. Complete and independently restore B, reselect A and recover its
pending event; independently verify all restored files and retained source
manifests. Other cases exercise unknown/missing/clone-like identity mismatch,
abrupt process exit, canceled candidate, competing commission and an injected
transaction failure that rolls back selection. Run
`python3 -m unittest tests.test_media_service -v`.

The fixture does not probe or format a block device, implement hardware
identity attestation, mount fencing, actual reference media commissioning,
safe service power/energy isolation, embedded secret management or live
gadget control. Its separate synthetic queues do not establish the required
unified appliance-wide traffic accounting across SSD replacement. A
production adapter must prevent stale work after a selection change, retain
the quota and credential state across replacement, and reconcile queue/view
state before declaring readiness. These gates remain open.


## Linux pinned-mount reference

The separate `sim/media_mount.py` read-only fence checks an exact mounted
root, filesystem/device and commissioning marker supplied by an independently
verified local adapter. It pins the directory descriptor and Linux mount ID,
opens relative components with no symlink following, requires regular
single-link files on the same mount, and rechecks both the original pinned
mount and the current mountpoint before and after access. An ordinary
directory, nested bind mount (even on the same filesystem device), missing
mount, replaced path, changed marker, symlink or hardlink is not a successful
read. This does not itself prove physical SSD identity.

The hosted storage workflow uses an isolated private mount namespace and
two fresh tmpfs filesystems, never a block device. It deliberately detaches
the first disposable mount while a file descriptor is open and mounts a
second at the same path with a cloned marker. The pinned descriptor still
references A's original bytes, while the context must reject successful
return and the old mount expectation; a fresh independently selected B
expectation can read only B. The negative controls include the same-device
nested bind mount and a non-mount path. This establishes a local kernel
mechanism, not physical media qualification. The production scanner,
process-bound probes, queue/receipt reconciliation and cleanup still need
a generation/mount fence across the actual durable commit; the fixture
does not alter an existing gadget or receiver.

## Appliance-wide stream ceiling across replacement

The composed offline test `tests/test_media_budget.py` uses the same
boot-side `StreamMeter` ledger across two disposable medium-local queues
and real authenticated local socketpair archive sessions. Medium A
independently restores an event. B starts with a fresh queue and no
medium-local usage; its newly opened session uses the existing boot
ledger. A cap one byte below B's first bounded request reservation allows
the charged setup but rejects the archive request before it reaches the
receiver. B's source and pending spool remain intact. A new trusted
accounting period (not a media change) permits the restore; previous
charges remain recorded and cannot be used again by rolling time back.

The boot-side ceiling is the authoritative conservative stream reservation
in this fixture; do not add the separate Queue counters as actual usage.
The existing Queue accounting is deliberately unchanged. This demonstrates
a composition with a shared durable ceiling, not a production unified
carrier meter, actual pairing, real route or independent boot-device
qualification. A live implementation must apply one consistent appliance
budget to every authorized data/control path, including failed setup and
reconnect, and preserve it across upgrade and media service. Run
`python3 -m unittest tests.test_media_budget -v`.
