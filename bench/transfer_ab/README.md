# Restricted SSH transfer A/B benchmark (issue #47)

**Disposable synthetic lab only.** This is a comparison harness, not production
software, a vehicle qualification, a Wi-Fi/USB benchmark, or a live NAS tool.
It does not modify any application source or settings. Never run it in the
active recorder workspace or on an occupied/production disk. All SSH
connections bind to loopback, with new temporary keys, pinned host identity,
key-only authentication, disabled forwarding, and a fixed forced receiver
command. Do not change the address or use a real account key. No credential or
key is included. The temporary working directories (including generated keys)
are automatically removed on normal completion.

## Reproduce

Requirements: isolated Linux on a writable disposable filesystem, an
unprivileged user permitted to launch a rootless OpenSSH server; Python 3.11+,
Git, tar, ssh-keygen, SSH client and /usr/sbin/sshd. No sudo, service restart,
system SSH configuration, or public listener. The isolated server uses its own
config with UsePAM no because the cloud test is rootless; if your environment
rejects rootless SSH, stop rather than change account/system settings. Only
the preparation command accesses public GitHub. For the optional candidate
scan probe also install FFmpeg and ffprobe, and have at least 6 GB free.

Copy this harness directory to a new disposable workspace on the intended
filesystem; run the following commands from that directory. Do not use this
on the in-progress baseline. All output paths must be new.

```sh
./prepare_sources.sh
python3 run_ab.py --mib 64 --rounds 3 --out idle-new.jsonl
python3 run_ab.py --mib 64 --rounds 3 --background 25 --out concurrent-new.jsonl
# Optional independent scanner probe (1.5 GB source event, separate from transfer):
python3 scan_probe.py > scan-new.json
```

The transfer benchmark works in the script directory (roughly 384 MB
peak regular-file allocation at 64 MiB event size, plus source checkout and
logs; guard requires at least 512 MiB free). It uses a new private trial folder
for every invocation and removes only the lab folder it owns. The optional
scanner probe creates two independent fixture copies and one durable spool,
about 4.5 GB in total; its guard reserves 6 GB free. It is not a real snapshot
of an actively mounted image. All payloads are deterministic synthetic bytes.

The preparation script checks exact source revisions:

| Phase | Source commit |
|---|---|
| Bench11.2 release baseline | db12eea024b25cf8c59501986395f3a75e726015 |
| PR #48 (durable receiver offset + reduced dir sync) | 30638c0228733df6b8e16542fe9946a239991a35 |
| PR #49 (persistent bounded SSH) | c288bee59d14238b7be2d5c80afc566db9d1bec2 |
| PR #50 (both ends opt in to 1 MiB chunks) | cd89b8d96a981d8373111643272a6ca1db472c52 |

## Method

- Identical manifest and 64 MiB (67,108,864 bytes) deterministic pseudorandom
  payload: four 16 MiB regular files. Fresh queue, receiver, and restore
  directory each trial. Every independent SHA256 and final receipt match.
- Three counterbalanced trials per revision per condition (24 final trials).
  The daemon's existing 16 × 256 KiB byte budget is 4 MiB at every revision.
  #50 explicitly enables both sender and receiver; defaults remain unchanged.
  All runs use the actual Queue, daemon, receiver, SSH and fsync calls from
  their selected source trees.
- Timer spans the daemon invocation through the final verified receipt and
  connection closure. Staging/restore timing is recorded separately.
  Goodput = independently verified unique payload bytes / elapsed seconds,
  in decimal MB/s. The first SSH STATUS timing includes authentication and
  receiver initialization; no repeated session is silently shared across
  trials. Negative wrong-host-pin, wrong-key, forced-command probes run
  before each condition's timed trials.
- Sender precharge/other SQLite commit timings and receiver real file/dir
  fsync counts/time are instrumented without disabling durability. Receiver
  hash timing and sender request elapsed time are recorded. Request timing
  includes receiver sync/hash and transport plus parsing; do not add these
  overlapping components. The monitor's extra request decoding and timer
  calls are included in wall time. No cache clearing or power-cut claim.
- Idle vs concurrent: second condition adds an independent paced 25 MB/s
  writer to a 64 MiB file ring on the same ext4 filesystem, syncing every
  second and at stop. Measured actual rate 24.97–25.61 MB/s; no actual USB
  host, loop/Btrfs snapshot, or network traffic beyond loopback. All other
  trial conditions unchanged. A small raw-write stream is not equivalent
  to vehicle recording, source scanning, or physical storage contention.

## Results

Isolated x86_64 cloud Linux, Python 3.12.16, OpenSSH 10.0p2, ext4 workspace;
real filesystem sync syscalls but virtual storage persistence not physically
qualified. OpenSSH uses genuine encryption and host-key pinning.

| Revision | Idle verified MB/s, median (range) | Concurrent MB/s, median (range) | New SSH sessions per trial | PUTs per 64 MiB |
|---|---:|---:|---:|---:|
| Bench11.2 | 15.78 (14.11–18.22) | 18.22 (15.85–18.97) | 16 | 256 |
| #48 | 17.83 (17.05–18.23) | 18.55 (17.41–19.29) | 16 | 256 |
| #49 | 35.22 (31.47–35.77) | 39.94 (39.07–41.04) | 1 | 256 |
| #50 | 52.51 (48.24–53.32) | 54.70 (51.98–55.48) | 1 | 64 |

Relative improvement: 3.33× idle and 3.00× concurrent for #50 versus
Bench11.2. All 24 receipts and independent four-file restores matched (1.61 GB
of synthetic data archived/restored across trials). The concurrent medians
being slightly higher is cloud run variation, not a claimed speedup from
background writes. No real CM4 performance is inferred.

Idle per-trial medians (seconds, timings overlap as described):

| Revision | Wall | First STATUS | SQLite commits | Receiver file+dir fsync | Receiver hash |
|---|---:|---:|---:|---:|---:|
| Bench11.2 | 4.253 | 1.840 | 0.449 | 0.435 | 0.054 |
| #48 | 3.764 | 1.768 | 0.454 | 0.262 | 0.046 |
| #49 | 1.905 | 0.129 | 0.479 | 0.261 | 0.053 |
| #50 | 1.278 | 0.113 | 0.157 | 0.085 | 0.042 |

The #48 directory sync count falls from 1,097 to 406 per trial; #49 amortizes
16 connections into one; #50 cuts PUT count 256→64 and SQLite commits
322→130. With #50, median request time is 0.712 s (PUT 0.536 s), receiver sync
+ verification hash 0.127 s included therein, sender SQLite commit 0.157 s,
and roughly 0.41 s is residual sender processing, lifecycle and monitor
overhead. Serialized frame bytes remain 89.54 MB for 67.11 MB payload
(roughly 33.4% amplification); serialization/strict per-frame accounting
remains worth profiling, not weakening durability.

Independent 1.5 GB four-view candidate scan fixture: first observation took
1.105 s (source hash 0.856 s, four probes 0.245 s); second took 11.128 s to
durably stage (source hash 0.894 s, spool hash 1.161 s, probes 0.224 s, rest
copy/sync/other); two subsequent already-staged observations still read the
full 1.5 GB and probed all four files, taking 1.197/1.102 s with zero new stage.
This confirms repeated candidate work on ext4, not CM4 or Btrfs timings.
Do not infer content equality from metadata or skip the independent-view
validation without a safe proof.

Raw sanitized counters: [idle](results/idle-64mib.jsonl),
[concurrent](results/concurrent-64mib.jsonl), [scanner](results/scan-1.5gb.json).
Neither this test nor an idle transport benchmark satisfies T02/T03/T06.
Measure the same package variants on separate CM4 bench configurations after
the current baseline ends, preserving physical capture, encrypted route,
snapshot, queue, and independent restore evidence.

## Candidate early-rejection check (issue #53)

This independent test compares two identified parser revisions on a disposable
1.5 GB four-view complete fixture, a nearly 1.5 GB event with the final MP4
index missing, and a 1.125 GB event with one camera absent. The partial fixtures
share only unmodified synthetic file bytes for this read-only measurement;
they are not real Btrfs snapshots. Run as an unprivileged operator on an
isolated filesystem with at least 3 GB free, Python 3.11+, FFmpeg/ffprobe.
Use the old `src/pr50` tree prepared above and the reviewed candidate source
checkout; never use an active exported image or production data. The output
must be new.

```sh
python3 scan_reject_probe.py --baseline-source src/pr50 \
  --candidate-source /path/to/reviewed/source \
  --work-dir /path/to/disposable/lab --confirm-disposable \
  --out scan-reject-new.jsonl
```

Three counterbalanced repetitions on the same cloud ext4 fixture:

| Fixture | Old median (s) | Early reject median (s) | Bytes fully hashed old → new |
|---|---:|---:|---:|
| Complete, four valid views | 0.9911 | 1.0192 | 1,500,000,000 → 1,500,000,000 |
| Unclosed MP4 (missing final moov) | 1.0178 | 0.1927 | 1,499,999,108 → 0 |
| Missing camera | 0.6005 | 0.0001 | 1,125,000,000 → 0 |

Every complete observation returned the identical canonical manifest digest
and independently hashed all four files; every incomplete observation was
held. The new negative filter avoids reading large rejected candidates; it
does not change accepted full-content proof, staging, or same-name conflicts.
Raw [synthetic counters](results/scan-reject-1.5gb.jsonl). This isolates parser
work, not physical snapshot/queue latency, CM4 performance or a T04 pass.

### P1 fixture-only scan overlap probe

This is a bench experiment, not a daemon mode. Do **not** operate it on a real
vehicle, loop snapshot, production queue, or NAS. It creates its own throwaway
fixture inbox, queue and local receiver in an unprivileged temporary directory:

```sh
python3 -m bench.transfer_ab.scan_overlap_probe \
  --work-dir /path/to/disposable-workspace \
  --out /path/to/new-result.json --confirm-disposable
```

Requires the standard Python/FFmpeg/FFprobe dependencies, at least 2 GB free
and a new result path. Each of 12 default trials (3 per case/mode, alternating
order) uses 4 × 64 MiB padded synthetic MP4s and an independently staged 4 MiB
event. Full candidate inventory, probes and payload hashes are performed in
both modes. The second-view case also copies, verifies, syncs, renames and
commits the candidate. The pre-existing event is sent through the actual
receiver subprocess using the normal bounded transfer tick, durable quota
precharge, negotiated 1 MiB chunks and receipt; restore is independently
verified. In serial mode the complete scan precedes the identical upload tick;
in overlap mode the upload tick can execute during the pure scan. Stage and
transfer still use the same exclusive queue lock.

Measured isolated cloud results: [raw timings](results/scan_overlap_cloud.json).

| Case | Serial median | Overlap median | Elapsed reduction | Median worker-window overlap |
|---|---:|---:|---:|---:|
| First-view scan + upload | 0.482 s | 0.374 s | 22.5% | 0.121 s |
| Second-view scan/stage + upload | 0.818 s | 0.630 s | 23.0% | 0.117 s |

All 12 restored events passed their hashes; all 12 scans hashed 268,435,456
bytes. These are short synthetic local filesystem/process timings, not USB,
CM4, hotspot or vehicle data and not a prediction of sustained throughput.
The window intersection includes thread startup/lock waits, not pure wire
time; deterministic barrier tests separately demonstrate real receipt during
the scan and stage exclusion during a request.

The experiment holds one supervisor lock; one scanner owns its own Queue and
Inbox connection, the uploader owns the caller's Queue connection. It buffers
at most 256 scan results and 16 MiB encoded manifest bodies, with no copy or
SQLite operation while preparing them. It does not cache fingerprints, and
rechecks capture policy before applying the results. A failed scan cancels
new requests (an already-started bounded request can finish); failure or
interruption joins the scanner before unlocking. The existing source proof,
two-view and spool verification rules remain in force. The fixture runner uses
only a thread-safe synthetic signal provider and local receiver; live meter,
mount acquisition/teardown, independent scheduler fairness, role failures,
SIGTERM under long reads and bandwidth/thermal headroom still need dedicated
validation. In particular this probe does not implement a continuous dual
worker transfer scheduler, does not alter the default daemon mode and does
not change session reuse or tick limits. Do not adopt an overlapping product
default based on this experiment; measure P0 on the CM4 first.

Run deterministic barriers and failure tests with:

```sh
python3 -m unittest tests.test_scan_overlap -v
```

For historical pinned pre-rename source revisions, the A/B drivers intentionally use their original Python package name. Current product code uses `xiaomiauto_usb`; the cross-version parser probe selects the corresponding package from each explicitly supplied source tree.
