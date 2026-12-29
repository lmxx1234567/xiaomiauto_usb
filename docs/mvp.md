# M0 software prototype

This is a **bench-only software milestone**, not an installable in-car
product. It does not access the live recording volume or presume a Xiaomi
folder layout. No vehicle support or performance gate is claimed.

## Run

Python 3.11+ on Linux. The standard library is sufficient for the MVP.
The pre-existing MP4 scenario runner also needs FFmpeg.

```sh
python3 -m unittest -v
python3 -m sim scenarios/recovery.json
python3 -m sim scenarios/integrity.json
```

To try the filesystem/SQLite/NAS subprocess path with real byte fixtures:

```sh
mkdir -p runs/mvp/view/sample
python3 - <<'PY'
from pathlib import Path
from sim.model import manifest, encode
p=Path("runs/mvp/view/sample")
files={"front.mp4":b"a"*400000, "rear.mp4":b"b"*370000}
for name,data in files.items():
    (p/name).write_bytes(data)
(p/"manifest.json").write_bytes(encode(manifest("sample",files)))
PY
python3 -m mvp observe runs/mvp/queue runs/mvp/view snapshot1
cp -a runs/mvp/view runs/mvp/view2
python3 -m mvp observe runs/mvp/queue runs/mvp/view2 snapshot2
python3 -m mvp transfer runs/mvp/queue --local runs/mvp/nas --allow --quota 10000000 --max-chunks 1
python3 -m mvp transfer runs/mvp/queue --local runs/mvp/nas --allow --quota 10000000
python3 -m mvp status runs/mvp/queue
python3 -m mvp restore runs/mvp/nas demo sample runs/mvp/restored
diff -r runs/mvp/view/sample runs/mvp/restored
```

Use a fresh runs directory for another trial. The examples use invented
files, not valid MP4 media. "Snapshot" is a caller-supplied identity:
production must obtain genuinely isolated immutable views. The synthetic
manifest is a closure marker. Missing or invalid manifests are never
eligible. Two consecutive views with matching bytes and different IDs are
required. Keep source and queue on disjoint paths. The queue never removes
source data; matching NAS receipts release only the spool.

The receiver verifies and syncs every file before same-filesystem publication
and syncs both rename parents before returning a receipt. Interruption can
leave visibly appended but unsynced staging data; status and reused-offset
responses re-sync those bytes and directory entries before reporting an
offset. This preserves the v1 protocol and per-chunk durability boundary.
During normal writes only the file and its immediate parent are synced for
each successful chunk; directory ancestry and the marker are synced when
established by a receiver process. A restart re-establishes those boundaries.
Fault-injection tests exercise failed file/directory sync, restart and lost
receipt reconciliation on disposable files, not physical power interruption.
A conflicting event key cannot replace an archive; the conflicting spool is
quarantined without blocking later pending events. SQLite tracks pending,
verified, last verification, attempted payload, framed request bytes, reserved
budget and warnings. Orphaned durable spools reconcile after restart.

For a future private NAS test, the receiver supports a bounded JSON-lines
protocol over an SSH subprocess. Use a dedicated unprivileged account with
its own archive directory, a preverified pinned host key and dedicated key
restricted to a forced command (no PTY, forwarding or interactive shell).
The forced command must be a fixed installed wrapper executing
`python3 -m mvp serve /absolute/dedicated/backup` with the repository installed
read-only; do not interpolate `SSH_ORIGINAL_COMMAND`. Use the existing private
tunnel rather than any public port forwarding.

```sh
python3 -m mvp transfer QUEUE --ssh PRIVATE_HOST --user BACKUP_USER \
  --known-hosts VERIFIED_HOST_KEYS --identity PRIVATE_KEY --allow --quota BUDGET_BYTES
```

This is a development interface. SSH host identity and restricted account
must be tested on a disposable receiver before qualification. No private
hostnames or keys belong in the repo. The budget charges the complete
serialized outbound request before transmission plus configurable per-request
overhead, including retries. It is **not** measured carrier usage: framing,
SSH handshakes, inbound messages, tunnel overhead and retransmissions require
an interface-level byte counter in T03. Current base64 framing may limit
throughput; T03 must compare to the reference transport. A bounded cooperative worker checks recording/thermal headroom before staging,
and rechecks all signals before opening a connection. It fails closed on unknown inputs; `--allow` is a manual bench permit, **not**
an unattended scheduler.

## Evidence matrix

| Workstream | Implemented in this prototype | Remaining |
|---|---|---|
| #6 parser | Synthetic manifest validation, two independent view IDs, conflict detection | Real layout, view closure, media validation (T01) |
| #7 policy | Fail-closed decision model and bounded cooperative worker | Fresh sensor adapter, throttling, automatic loop |
| #8 queue | SQLite, durable spool, offsets, conservative application accounting | Meter interface, automatic reconnect, throughput |
| #9 receiver | Strict paths, SHA-256, fsync+rename, idempotent receipt, restore | Restricted SSH/TLS route qualification, adversarial and full-disk tests |
| #10/#13 QA | Actual subprocess transfers, TCP loopback drops, filesystem/SQLite and worker tests | Process crash at every boundary, real scenario adapter parity |
| #4/#5 USB | Reviewable lab-only gadget-plan generator | SuperSpeed UDC, safe power, disposable image snapshot consistency |
| #1/#2 field | Owner test cards | Measured source and hotspot evidence |
| #11/#12/#14 | Not tested | Bench, pilot and fixed-config 30-day test |

No requirement is marked release-passed solely on this evidence.

## Experimental MiCam candidate profile

Public SU7 observations suggest `MiCam/SentryClips`; see
[prior research](field-research.md). A testable adapter is now available via
the explicit [candidate profile](../contracts/examples/micam-candidate-profile.json).
Its nested event folders, timestamp grammar, four camera suffixes, sidecar
allowlist and minimum clip duration are engineering assumptions, **not**
confirmed YU7 facts. Adjust the profile after actual data is available; keep
the vehicle-specific mode disabled by default.

```sh
python3 -m mvp.demo --out runs/micam-demo
python3 -m unittest -v
```

The demo creates real test-pattern MP4s (two segments × four views), plus an
invented metadata sidecar. It scans two separate fixture snapshots while
offline, durably queues one event, removes the disposable source fixtures,
then transfers and restores the original nine files. Missing camera tracks,
unknown sidecars, corrupt MP4s, a missing sentry directory and a flat layout
are held. A later changed file under an already staged event ID is a conflict.
Source directories are never written. FFprobe checks readable MP4 video tracks
and a configured minimum duration; this neither proves full decoded media
integrity nor proves real event closure. Inventory/group checks and media
probes are early negative filters before payload hashing: rejected partial
events need not read their full contents. Every accepted candidate still
hashes every file in each independent immutable view, including already
staged event names, and must satisfy the existing two-view proof, conflict
detection and full durable spool verification. No metadata cache is used.

To run the candidate adapter against already-isolated test views:

```sh
python3 -m mvp observe QUEUE VIEW1 snapshot1 --candidate-profile contracts/examples/micam-candidate-profile.json
python3 -m mvp observe QUEUE VIEW2 snapshot2 --candidate-profile contracts/examples/micam-candidate-profile.json
```

Do not point it at a live backing volume. A physical USB snapshot adapter
still needs validation; test results are synthetic, and CAP-001/EVT-001 are
not yet release-passed.

## Continuous software worker

`python3 -m mvp.daemon` supplies the process loop for a trusted external
snapshot and signal provider. For a disposable test inbox, publish
directories with strictly increasing 20-digit sequence numbers, such as
`00000000000000000001/view/` and `00000000000000000002/view/`; use the fixture provider to create
`READY` and `FIXTURE` files beside each view only after the immutable source view
is genuinely available. For actual loop views select loop mode (the default);
the exact live read-only mount and backing image must verify before observation
and cursor acknowledgement. An unmounted READY view is held for recovery. Do not use symlinks or link a live recording volume.
The daemon records the last processed sequence in SQLite after staging returns.
An incomplete lower sequence is not skipped; the provider must supply
monotonic sequences, manage view storage and release acknowledged snapshots. See
[isolated storage recovery](storage-recovery.md) for the conservative COW
reserve check, interrupted publication and release reconciliation.

The policy provider atomically replaces a private JSON signal file with
`observed_at_unix` (seconds) and explicit Boolean observations:

```json
{
  "observed_at_unix": 0,
  "power": true,
  "snapshot_safe": true,
  "recording_headroom": true,
  "thermal_headroom": true,
  "hotspot": false,
  "internet": false,
  "nas": false,
  "quota": true
}
```

Zero is intentionally stale; the provider must supply a freshly observed
time. Missing, future, stale or non-Boolean signals fail closed. Actual
vehicle sensor thresholds and snapshot lifecycle remain unqualified.

```sh
python3 -m mvp.daemon --queue QUEUE --inbox INBOX --snapshot-kind fixture --signals SIGNALS_JSON \
  --candidate-profile contracts/examples/micam-candidate-profile.json \
  --local NAS_TEST_DIRECTORY --quota 10000000 --reserve 0 --iterations 10
```

Omit `--iterations` for continuous operation. Use only disposable fixtures
with `--reserve 0`; choose a real reserve before hardware use. The worker
stages offline when the capture signals permit, pauses transfer on network
holds, rechecks policy each chunk, and resumes pending work without repeating
processed sequences. A dedicated lock prevents two daemon instances on the
same queue. The worker performs bounded batches of at most 16 chunks and checks fresh
policy before every request. The receiver independently verifies file hashes
before publication, while the sender validates inventory and sizes during
normal transfer and rehashes the spool on a receiver corruption report. No
connection is opened on idle polls. SSH daemon mode may reuse a single pinned
connection across adjacent healthy partial ticks; it still queries remote
status at every tick and checks all policy/byte constraints before each
request. Receipt, hold, error, idle, shutdown, or a new source scan closes the
connection. An unused connection expires after at most five seconds, reuse
ends at sixty seconds (an in-flight request retains its existing timeout).
No OpenSSH control multiplexing or cached offsets are used. The local adapter
and standalone transfer command retain per-tick/process behavior.

For isolated chunk-size A/B tests only, both endpoints may opt in:
append `--large-chunks` to the fixed receiver command (`xiaomiauto-usb serve
/absolute/disposable/archive --large-chunks`) and to the sender's `daemon`
or `transfer` command. The local adapter's opt-in starts its own explicitly
enabled disposable receiver. SSH receiver configuration remains administrator
controlled; the sender never changes the remote command. Defaults are still
256 KiB. Only an exact authenticated status capability of 1,048,576 bytes
allows 1 MiB chunks, and only with sender opt-in; absent, malformed or
unsupported capability falls back to 256 KiB (ambiguous duplicate JSON keys
are rejected). New receivers advertise the
optional field only when enabled; old clients ignore it. Both keep the same
manifest, offsets, per-frame precharge, fsync-before-ACK and receipt checks.
The daemon's **4 MiB maximum payload per tick** and any smaller policy limit
remain unchanged, and standalone `--max-chunks N` still caps payload at
`N × 256 KiB` as well as the request count. No larger chunk is supported.
Only an opt-in receiver admits up to a 4 MiB serialized request frame (legacy
limit 2.5 MiB); receiver validates actual decoded payload separately. A
failed frame does not silently retry at a larger size. The opt-in increases
only the maximum single in-flight request (1 MiB), which still has the original
request timeout and cannot be revoked halfway through. Measure throughput and
recording interference on a disposable bench before adopting this setting.
The producer cursor acknowledges a consumed
view, not an archived event; possible low-space/source-rotation gaps are latched
in status. Reauthentication after holds/scans, base64 framing and staging I/O remain throughput
concerns pending T03/T04/T02 measurements.

Run `python3 -m bench.transfer_scale` for a 100 MiB local subprocess bench.
Review evidence: 25 receiver starts across 400 payload chunks, zero repeated
sender hash bytes during transfer, no starts on three idle polls, and a
byte-verified archive. Cloud filesystem timing is not vehicle throughput.


For an isolated SSH verification in the hosted CI job, the test starts a
dedicated loopback OpenSSH server with disposable host and client keys and a
fixed forced receiver. A wrong server pin or unauthorized client key must
fail; a shell command must not execute with the restricted key. The queue
then resumes after a partial encrypted transfer and verifies the archive.
The test is guarded against execution on normal machines and does not alter
user/NAS SSH configuration. Production account permissions and the vehicle
tunnel remain separate qualification. For a non-default server port use
`--ssh-port` and pin the host entry in the corresponding bracketed port form.
