# Backup software

Current releases remain bench previews; this guide describes the backup software, not vehicle-qualified firmware. It does not access the live recording volume or presume a Xiaomi
folder layout. No vehicle support or performance gate is claimed.

## Run

Python 3.11+ on Linux. The archive protocol uses the standard library.
The pre-existing MP4 scenario runner also needs FFmpeg.

```sh
python3 -m unittest -v
python3 -m sim scenarios/recovery.json
python3 -m sim scenarios/integrity.json
```

For a standalone, credential-free recovery walkthrough using generated MP4 clips, use a fresh output directory:

```sh
python3 -m sim scenarios/recovery.json --out runs/demo
python3 -m xiaomiauto_usb.demo --out runs/micam-demo
```

Inspect `runs/demo/nas/archive/one/` and the final JSON trace. The scenario simulates offline queueing, source overwrite, interrupted upload and a lost receipt. These are synthetic development fixtures; no vehicle, privileged mounts or network access are needed. For physical development, see the [CM4 bring-up guide](cm4-bench-bringup.md), [synthetic USB host guide](pi5-host-bench-zh.md), and [package build and verification](package.md).

To try the filesystem/SQLite/NAS subprocess path with real byte fixtures:

```sh
mkdir -p runs/archive-demo/view/sample
python3 - <<'PY'
from pathlib import Path
from sim.model import manifest, encode
p=Path("runs/archive-demo/view/sample")
files={"front.mp4":b"a"*400000, "rear.mp4":b"b"*370000}
for name,data in files.items():
    (p/name).write_bytes(data)
(p/"manifest.json").write_bytes(encode(manifest("sample",files)))
PY
python3 -m xiaomiauto_usb observe runs/archive-demo/queue runs/archive-demo/view snapshot1
cp -a runs/archive-demo/view runs/archive-demo/view2
python3 -m xiaomiauto_usb observe runs/archive-demo/queue runs/archive-demo/view2 snapshot2
python3 -m xiaomiauto_usb transfer runs/archive-demo/queue --local runs/archive-demo/nas --allow --quota 10000000 --max-chunks 1
python3 -m xiaomiauto_usb transfer runs/archive-demo/queue --local runs/archive-demo/nas --allow --quota 10000000
python3 -m xiaomiauto_usb status runs/archive-demo/queue
python3 -m xiaomiauto_usb restore runs/archive-demo/nas demo sample runs/archive-demo/restored
diff -r runs/archive-demo/view/sample runs/archive-demo/restored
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
`python3 -m xiaomiauto_usb serve /absolute/dedicated/backup` with the repository installed
read-only; do not interpolate `SSH_ORIGINAL_COMMAND`. Use the existing private
tunnel rather than any public port forwarding.

```sh
python3 -m xiaomiauto_usb transfer QUEUE --ssh PRIVATE_HOST --user BACKUP_USER \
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
python3 -m xiaomiauto_usb.demo --out runs/micam-demo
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
python3 -m xiaomiauto_usb observe QUEUE VIEW1 snapshot1 --candidate-profile contracts/examples/micam-candidate-profile.json
python3 -m xiaomiauto_usb observe QUEUE VIEW2 snapshot2 --candidate-profile contracts/examples/micam-candidate-profile.json
```

Do not point it at a live backing volume. A physical USB snapshot adapter
still needs validation; test results are synthetic, and CAP-001/EVT-001 are
not yet release-passed.

## Continuous software worker

`python3 -m xiaomiauto_usb.daemon` supplies the process loop for a trusted external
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
python3 -m xiaomiauto_usb.daemon --queue QUEUE --inbox INBOX --snapshot-kind fixture --signals SIGNALS_JSON \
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
`N × 256 KiB` as well as the request count. No larger chunk is supported by the legacy command.
The opt-in JSON receiver admits up to a 4 MiB serialized request frame (legacy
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

## Optional pipeline timing (disposable bench)

For diagnosing serialized scan/upload duty, append
`--timing-log /absolute/disposable/logs/pipeline-new.jsonl` to the existing
reviewed **separate bench** daemon invocation. The parent directory must
exist; the file must be new and outside the queue, snapshot inbox, local
receiver and configured input paths. Keep the diagnostic on a suitable
separate log filesystem; do not write to an active exported image or real
recording/NAS path. No flag means no timing file and unchanged stdout result
JSON. This does not enable parallel workers, alter locking, reduce safety
checks or change chunk size/quotas.

The private mode-0600 diagnostic is versioned aggregate JSONL, one row per
daemon iteration, flushed with ordinary writes outside the queue lock
(no diagnostic fsync; not a durability or receipt authority). It is capped
at 32 MiB and stops logging if the cap/write fails, without changing capture
or transport decisions. A final incomplete line after an interruption is
not a result; use the ordinary queue/receipt/restore and producer logs as
authoritative evidence. No filenames, event IDs, hashes, addresses, keys,
raw signal contents or exception text are recorded. The numeric provider
sequence is included only for a chosen snapshot.

For a synthetic per-event timing comparison only, supply an additional
`--proof-key-file /absolute/disposable/logs/run.key`. Generate a fresh
32-byte random key per run in a private directory (`umask 077; openssl rand
-out run.key 32`); the key must be a regular file owned by the daemon user,
mode 0600, outside the queue/inbox/receiver and input paths. The same private
key may be used in the independent restore checker to correlate a verified
manifest without publishing its identifiers or digest. Each record contains
an HMAC-SHA256 token over the **32 raw bytes** of the manifest SHA-256, stage
(`observed`, `staged`, or `verified`), payload bytes and monotonic/Unix
nanosecond timestamps. The observation and stage times follow the SQLite
commit, and verified follows the durable receipt commit. Recovered spools
are not labelled as newly staged. A tick is limited to 256 records; check
`event_proofs_dropped` and the 32 MiB log limit before interpreting results.
This correlation is diagnostic only: verify the independent archive, host
closure journal and full file hashes; do not infer successful transfer from
the token. No key, manifest digest, name or path is written to the log.
Keep the key and detailed log private, never reuse a key across runs, and
report only aggregate measurements on issue threads. Without the extra flag,
the existing aggregate JSONL schema and default operation are unchanged.

- `start/end_mono_ns`, `start/end_unix_ns` align host and device observations;
  compare elapsed time on monotonic clocks. Include the gap between
  iterations (poll/defer sleep) when computing overall duty. A clock offset
  and uncertainty are still needed for independent host closure timestamps.
- `phases` maps phase to accumulated elapsed nanoseconds and call count.
  `capture_window`, `view_acquire`, `observe`, `discover`,
  `candidate_inventory`, `media_probe`, and `candidate_hash` expose the
  actual immutable view path. `source_hash_bytes` counts successfully
  completed candidate hash reads, not every underlying disk byte or a cache
  hit. Rejected partial views still have media/inventory timing.
- `observe_lock_wait/held`, `pending_lock_wait/held`,
  `transfer_lock_wait/held`, `cursor_lock_wait/held` and recovery phases
  cover the existing queue lock; nested timings overlap. Stage phases
  separate copy, manifest write, spool verification, file/dir fsync and
  rename/parent sync. `staged_payload_bytes` and `stage_commit_*_ns` occur
  only after the actual successful observation DB commit, not when its
  pending row is inserted. `cursor_commit_*_ns` is separately recorded
  after successful provider cursor commit. An incomplete iteration may have
  phase measurements without a commit stamp.
- `upload_window`, `spool_read`, `payload_encode`, `request_prepare`,
  `precharge_commit`, `request` and `request_status/put/commit` show
  occupied request/RPC time, including receiver work and SSH first-request
  authentication, not physical link utilization. Approximate application
  request duty = sum of `request.ns` / (last iteration end − first iteration
  start on monotonic clock); do not add nested operation timings.
  `charged_*_bytes` are conservative durable precharges; observed valid PUT
  ACK bytes can differ from unique payload (lost ACK/retries); only
  `verified_receipt_payload_bytes` after successful matching receipt DB
  commit is the per-event verified payload total, independently restore
  against the host journal. `receipt_commit_*_ns` marks this transition.
  An idle/held iteration has no request time.
- Snapshot creation, source/headroom check, fsck, READY publication and view
  release belong to the independent trusted producer. Align its logs with
  numeric sequence and capture/commit times; this flag does not instrument
  or launch these privileged commands. Hardware I/O/CPU/memory/thermal
  counters and USB path evidence remain external.

Use matched timed versus untimed synthetic runs to check diagnostic overhead.
This instrumentation is not a physical latency pass, a guarantee of
network duty or a reason to change a running baseline. Related #47/#53.

### Opt-in continuous P1 scheduler

For disposable bench runs, append `--parallel` to the existing daemon command.
The default remains the serial scheduler; remove the option and restart to
revert. One scanner owns its own SQLite connection, pinned immutable view and
cursor. One uploader owns the transport, interface meter and quota accounting.
The scanner prepares a bounded result (256 entries / 16 MiB of manifest
bytes) off the metadata lock, then gives stage publication priority over new
network frames; an already-issued bounded request may finish. All durable
copy/verification/fsync/rename/receipt operations retain the original locks.
Signal loss, unavailable views and failed stage operations never acknowledge
an unprocessed snapshot. A failed scanner stops the parallel daemon and leaves
recovery to the next start. Do not run two daemon owners on one queue.

With `--timing-log`, JSONL rows contain a `role` of `scanner` or `uploader`;
tick counters are independent per role, so sum phase durations separately
and use wall timestamps for overlap. The normal serial format is unchanged.
Finite `--iterations` limits ticks independently for each role and is for
diagnostics, not an automatic backlog drain; inspect verified receipts and
pending events separately. The option is not vehicle-qualified; verify actual
recording, complete restored SHA inventories, queue latency, throughput and
backlog in a disposable physical run (#47, #53) before enabling it by default.

### Experimental priority staging

Append `--priority-stage` together with `--parallel` for a separate matched
benchmark. Candidate identities from the queue only determine scan order:
unrecorded candidates first, already-staged/verified records later. Every
candidate still undergoes complete inventory validation and content hashing in
the same pinned immutable view. A scanner-local, bounded positive media-probe
cache is used only for verified pinned views: a previous path and size merely
select hash-first ordering, and a newly computed full SHA-256 and size must
match before a successful duration result is reused. New/changed clips are
probed normally. The exact profile, executable identity and current duration
threshold remain part of the check. A failed mount identity check clears the cache. It is not persisted, is not an
observation, and cannot advance a cursor, replace independent views or skip
spool verification. Incomplete inventory still fails before hashes and
unchanged media in a non-pinned fixture is never cached by the queue. Do not
enable this mode for a running baseline.

Each newly validated candidate is applied under the existing durability lock
and any eligible pending spool is committed before scanning older candidates.
The uploader may resume during subsequent validation. Failed/aborted views
leave their cursor unchanged; an early durable stage remains recoverable
and an identical snapshot ID cannot count as another independent observation.
Missing/invalid observation cleanup is delayed until the complete view has
been scanned. All candidate limits, stage verification, same-name conflict
handling and receipt/accounting rules remain in force. The 256-entry inventory
limit is checked before early staging; if the aggregate 16 MiB manifest
limit is exceeded later, no cursor is acknowledged, even if valid early
stages already committed. Restart without the option to revert to P1.

Timing mode adds `first_stage_commit_*_ns` and retains
`stage_commit_*_ns` as the last durable stage timestamp in a scan. They
may precede late validation, even when a later error prevents cursor commit.
Staged bytes count only committed payload. `media_probe_reused` counts positive
results reused after full current hashing; `source_hash_bytes` still counts
all hashed source bytes. Reproduce a matched synthetic diagnostic with
`python3 -m bench.media_probe`. The hosted storage test also checks two
actual read-only exFAT views and an independent archive restore. This optimization targets repeated probe overhead and
queue latency, not reduced total content-read work. The actual CM4 recording/restore,
queue latency, sustainable goodput and thermal gates remain open.

Run a local matched diagnostic with
`python3 -m bench.priority_stage --old-events 8 --repeats 3`.
It creates private temporary synthetic MP4 views and cloned queue states,
alternates scheduler order, verifies the staged manifest and checks that
both schedulers probe/hash exactly the same source bytes and files.
Compare the first durable stage time and full scan time separately.
It does not exercise USB recording, remote upload or CM4 timing.

### Binary framing control (measurement only)

`python3 -m bench.binary_framing compare --size-mib 32 --repeats 3` compares
the existing Base64 JSON transport against an explicit raw-binary request
format with the same source, full hashes, durable receiver, chunk size,
tick budget and quota overhead. Each trial restores and independently
verifies the archive. The local command uses subprocess pipes, not SSH.
The isolated OpenSSH CI harness repeats the comparison with the same
pinned host/client keys and restricted forced command, binding only
loopback. Application frame bytes are not network or carrier bytes.

The experimental format has a fixed version marker and bounded network-byte-
order header/payload lengths. Metadata remains JSON, payload is raw bytes;
responses remain JSON with an explicit binary version field. Malformed,
truncated or mismatched frames fail closed. The exact serialized frame and
overhead are durably charged before send. No protocol autodetection,
fallback, public listener, Tailscale login, or additional trust assumption
is introduced. To run a separate concurrent recording diagnostic, explicitly
append `--binary-frames` to a daemon command configured with pinned
`--ssh` and a dedicated binary receiver entry. It works with the existing
serial/parallel scheduler and optional priority staging, preserving the
normal capture, quota, frame permission, timeout and receipt logic.
A mismatched peer fails closed (no automatic protocol fallback); use only
a dedicated experimental receiver, never a production service. The CLI
rejects `--binary-frames` without SSH. The receiver entry remains a bench
command and normal daemon and container defaults remain unchanged.
This experiment does not qualify the eventual paired LAN/tailnet transport
or vehicle performance.

For a separate binary-only chunk coalescing experiment, run
`python3 -m bench.binary_framing compare --wide --size-mib 32 --repeats 3`.
It compares 1 MiB and 4 MiB maximum raw binary payloads with the same
4 MiB transfer-tick budget, alternating isolated queues and destinations.
An explicit sender and receiver opt-in (`--wide-binary` for the fixed
benchmark receiver, plus `--large-chunks`) is required; the daemon enables
it only with explicit `--binary-frames --large-chunks --wide-binary` and
pinned SSH credentials. The legacy command does not support it. Malformed or unsupported advertisement
never increases the legacy limit. Each frame is still precharged in
a durable transaction before send, each part is synced before acknowledgement,
and every tick reconciles STATUS. Policy remains checked before each frame;
the experimental maximum in-flight PUT grows from 1 MiB to 4 MiB (bounded by
the existing request timeout and tick budget), so this
is not a production policy/thermal or vehicle qualification. Full SHA-256
restore, interruption, quota and pinning tests remain required before any
future default change.

For native-language component profiling, see the [native file/frame benchmark](../bench/native_io/README.md).
It excludes transport and durability operations; the results cannot qualify the native data plane or change the default sender.

### Adjacent status reuse (explicit experiment)

`--reuse-status` is an independent opt-in for the wide binary pinned SSH
bench only (requires `--ssh --large-chunks --binary-frames --wide-binary`).
Normally each bounded tick requests STATUS, which syncs every existing part
and its directory tree. This experiment keeps one in-memory, one-use offset
checkpoint after a healthy partial tick, using the last validated STATUS and
only exact receiver acknowledgements for subsequent PUTs. It is bound to the
same manifest, budget, frame mode, quota period and still-live borrowed SSH
process. A missed/changed/invalid response, policy hold or capture priority,
adapter failure, expiry, new session, or changed checkpoint key prevents
reuse. Scanner interruptions invalidate the checkpoint without cancelling
in-flight requests. No offsets are saved to disk or shared between sessions.

Every transmitted PUT and COMMIT is still individually checked by policy,
precharged durably before transmission, and processed by the unchanged
receiver. The receiver validates the expected offset and syncs data before
acknowledgement; an offset mismatch forces reconciliation. Independent full
file SHA-256, receiver durability, receipt verification, and source retention
remain mandatory. No new control message, expanded tick, or default change.
The optional timing log counts `status_reused` and actual `request_status`;
compare the same payload, receiver and mode against the default control.
For an isolated matched file/subprocess comparison with independent restore:

```sh
python3 -m bench.binary_framing compare --status-reuse --size-mib 128 --repeats 3
```

Loopback results are a protocol comparison, not vehicle or concurrent
archive goodput qualification.
