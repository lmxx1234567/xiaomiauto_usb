# Software development

Current releases remain bench previews; this guide describes the backup software, not vehicle-qualified firmware. It does not access the live recording volume or presume a Xiaomi
folder layout. No vehicle qualification is claimed.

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

Inspect `runs/demo/nas/archive/one/` and the final JSON trace. The scenario simulates offline queueing, source overwrite, interrupted upload and a lost receipt. These are synthetic development fixtures; no vehicle, privileged mounts or network access are needed. For physical development, see the [hardware guide](hardware.md), [synthetic USB host guide](validation.md#synthetic-usb-host), and [package build and verification](deployment.md).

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

For a private, disposable NAS test, the receiver supports a bounded JSON-lines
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
an interface-level byte counter in T03. T03 compares the default Base64 path with optional binary transport. A bounded cooperative worker checks recording/thermal headroom before staging,
and rechecks all signals before opening a connection. It fails closed on unknown inputs; `--allow` is a manual bench permit, **not**
an unattended scheduler.



## Offline simulation

The reference model uses explicit JSON steps and synthetic event markers; no actual vehicle layout, sockets or physical power transitions are implied. Unit tests also cover the actual queue/receiver adapters. Consult the requirements for remaining fault and field coverage.

### Timeline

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

## Experimental MiCam candidate profile

Public SU7 observations suggest `MiCam/SentryClips`; see
[prior research](validation.md#prior-public-evidence). A testable adapter is now available via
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
detection and full durable spool verification. The optional positive media-probe cache requires full current content hashing; no metadata-only integrity shortcut is used.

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
[isolated storage recovery](storage.md) for the conservative COW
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

For a non-default SSH port use `--ssh-port` and a pinned known-hosts entry for the corresponding bracketed port form. The isolated hosted SSH test uses a fresh loopback-only server, disposable keys and fixed forced command; verifies wrong host pin and unauthorized client rejection, shell denial, reconnect and full archive restore. Do not run it on user/NAS SSH infrastructure. A consumed provider cursor is not the same as a verified archive receipt; warnings report possible low-space/source-rotation gaps.

## Synthetic signal replay and payload throttling

`xiaomiauto-usb signal-replay` runs the explicit fixture
`scenarios/signals.json` through the calibratable observation filter, real
worker, SQLite queue and isolated receiver. It exercises separate power,
snapshot, USB headroom, temperature, hotspot, internet, NAS and quota states;
weak link, loss/flapping, missing samples, restart and time gaps; a declared
lock flag is annotation only. Thresholds and byte limits in the fixture are
synthetic, **not calibrated safe YU7 values**. Recovery requires consecutive
fresh affirmative observations. Negative or unknown signals hold immediately.
A new process starts with no recovered readiness.

The optional unsigned integer `payload_budget_bytes` in a fresh signal record
caps the current tick's acknowledged-transfer budget; 0 defers, invalid values
are unknown/deferred, and absence keeps the existing chunk budget. The worker
reports allow, defer or throttle and reason; it rechecks before connecting and
before each request. A mid-tick lower budget pauses instead of overshooting the
new per-tick limit in further requests; an already in-flight chunk cannot be
recalled. Per-tick limit is not a carrier byte meter or a guaranteed bit/s
rate. Real provider calibration and independent interface accounting remain
required. Do not feed synthetic affirmative observations to a vehicle worker.

## Optional whole-interface usage guard

On the dedicated Linux board, the independent kernel interface counter ledger
reads RX + TX bytes for the selected interface, without modifying networking.
It conservatively includes unrelated traffic on that interface, and is not
the carrier's billed byte count. First use requires an explicit conservative reconciled usage baseline. At
a UTC month rollover with proven continuous counters, all bytes since the last
prior-period sample are conservatively charged to the new month and work can
resume automatically. If continuity is unknown, a fresh reconciled baseline
is required. Unknown identity,
counter reset, or missing sample pauses transfers. Restarting the worker or
ledger cannot silently clear an existing usage value. A reset that happened
and recovered to larger counters between polls is not necessarily detectable.
Use a dedicated metered interface where practicable.

```sh
# Example on a disposable bench; set a confirmed/conservative total from
# the independent meter, not an arbitrary zero for a pre-used allowance.
xiaomiauto-usb interface-meter --ledger BENCH/meter.sqlite --interface lo   --limit 104857600 --reconciled-used 0
xiaomiauto-usb interface-meter --ledger BENCH/meter.sqlite --interface lo   --limit 104857600
```

Configure the optional daemon arguments `--meter-ledger`,
`--meter-interface`, `--meter-limit` together; `--meter-guard` reserves
4 MiB by default. The independent meter can only restrict the external quota
signal and never turns a false/unknown quota into true. Existing application
frame accounting remains independent. It cannot guarantee no carrier
overshoot from concurrent outside traffic, in-flight frames or billing
differences; those need physical calibration and a guard below the plan limit.
Actual hosted Linux loopback counter assertions require exposed kernel sysfs;
a development container that lacks sysfs explicitly skips only that test.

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

## Matched performance experiments

Defaults are unchanged. Enable these flags only on a separate disposable configuration and use the same payload, scheduling, full SHA checks, quota, durability and receiver scope for a matched control. Revert by stopping and restarting with the original flags; do not alter a running baseline. In-flight bounded requests may complete.

| Option | Boundary |
|---|---|
| `--parallel` | One scanner and one uploader with independent SQLite connections. Prepared result bounded to 256 entries / 16 MiB of manifests; stages preempt new frames, retaining all durable locks, verification and cursor rules. A failed scanner stops the daemon. |
| `--parallel --priority-stage` | Prioritize unstaged candidates, but validate every inventory and hash on each distinct pinned view. A bounded positive duration/probe cache is reused only after matching full current file SHA and size with matching profile and executable identity; invalid mount clears it. Early publication still uses independent durable spool SHA and original commit/cursor semantics. |
| `--large-chunks` | Sender and dedicated receiver opt-in; exact authenticated capability allows 1 MiB, otherwise 256 KiB. Serialized JSON frame ceiling 4 MiB vs 2.5 MiB legacy. 4 MiB tick cap and smaller policy limits unchanged; legacy standalone `--max-chunks N` still caps to N × 256 KiB/request count. |
| `--binary-frames` | Explicit pinned SSH only, dedicated binary receiver; bounded versioned raw payload plus JSON metadata, exact precharge and no automatic fallback. |
| `--binary-frames --large-chunks --wide-binary` | Dedicated receiver also explicitly enables wide binary; up to 4 MiB per frame, same 4 MiB tick cap, timeout and precharge/receipt semantics. Not a default. |
| `--reuse-status` | Requires pinned SSH wide binary options; one-use in-memory offset checkpoint bound to same manifest, budget, session, quota period and exact receiver ACK. Invalid/missing reply, hold, scan, expiry, path/adapter change or new connection requires fresh STATUS. No stored offsets or weaker receiver fsync. |

Use both endpoints for negotiation tests; the sender cannot change the remote command. Status fields, acknowledged offsets and frame bytes do not establish verified archive goodput. No larger-than-negotiated chunks, unbounded speculative work, or integrity shortcuts. The following runs are synthetic only; the relevant scripts create independent disposable test data and restores.

```sh
python3 -m bench.transfer_scale
python3 -m bench.media_probe
python3 -m bench.priority_stage --old-events 8 --repeats 3
python3 -m bench.binary_framing compare --size-mib 32 --repeats 3
python3 -m bench.binary_framing compare --wide --size-mib 32 --repeats 3
python3 -m bench.binary_framing compare --status-reuse --size-mib 128 --repeats 3
```

Repeat on actual physical DUT under matched [T02–T05](requirements.md#acceptance-procedures) capture/transfer load before claiming a performance gate. Compare independent restores, queue latency, recording throughput and flush tails, CPU/RSS, temperature and backlog. The [native file/frame benchmark](../bench/native_io/README.md) excludes transport and durability and cannot by itself justify native data-plane migration. See the [detailed prior experiment reference](https://github.com/lmxx1234567/xiaomiauto_usb/blob/9a769f7ff8243ef28800f593938782b3844e491e/docs/software.md) and the live owning issues (#47, #53, #73) for exact historical controls and measurements.
