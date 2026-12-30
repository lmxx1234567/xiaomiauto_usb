# Isolated snapshot lifecycle (disposable bench only)

A single trusted producer owns a dedicated Btrfs source subvolume containing
only `disposable.img`. Never mount the actively exported backing image locally.
The producer must separately verify recording/power/temperature safety.

## Headroom

```sh
xiaomiauto-usb storage-headroom SOURCE/disposable.img INBOX --reserve-mib 1024
xiaomiauto-usb storage-plan snapshot SOURCE/disposable.img INBOX 00000000000000000001 --reserve-mib 1024 > snapshot.sh
sh -n snapshot.sh
```

The plan checks headroom again before it creates any staging directory.
It holds if estimated free bytes are not strictly greater than the new
image's logical size plus **all retained image logical sizes** (including
unpublished snapshots) plus the configured reserve. This deliberately
overestimates unallocated future COW growth; for a 128 GiB image and two
retained 128 GiB copies, the next candidate requires more than 384 GiB
estimated free in addition to the reserve. A smaller bench may acquire
one view at a time, release a consumed view and re-check. The estimate is
not a guarantee: statvfs does not prove Btrfs metadata availability, concurrent
allocation, fragmentation or field recording headroom. No deletion or
USB disconnect is performed on a reserve hold.

## Reconcile after interruption

A numbered directory with READY must still pass live mount identity checking;
use the existing `storage-plan remount` plan. For a valid isolated snapshot
left in `.publishing-SEQUENCE` before atomic publication:

```sh
xiaomiauto-usb storage-plan resume-publish INBOX 00000000000000000001 > resume.sh
sh -n resume.sh
```

This only resumes an already-created read-only isolated snapshot, checks exFAT
without repair, verifies the mount and publishes the same sequence. It refuses
to bypass a lower unfinished staging directory; if no isolated image exists
or filesystem validation fails, retain the residue for inspection. Neither
the consumer nor a new publication may skip the unfinished lower sequence.

Only release an already consumed isolated view, using the producer cursor:

```sh
xiaomiauto-usb storage-plan release INBOX 00000000000000000001 --consumed-sequence 00000000000000000001 --confirm-disposable > release.sh
sh -n release.sh
```

After operator review, run the plan only on the disposable bench. Release
records RELEASING and syncs before unmount/delete. An already-consumed
interrupted release can be retried even when its subvolume or view was
removed. An unexpected mount or directory entry is a hold, never an excuse
to unmount/delete unrelated data. A consumed view does not itself prove an
event was archived. The cursor must come from the actual queue, and the
producer must retain enough successive views to establish stable events.

The hosted storage regression measures retained exclusive COW bytes, tests
actual lower free space with a bounded disposable filler before creating staging, recovers a
valid staging snapshot, reproduces an interrupted consumed release, and
retains/rechecks the original and archived content. Check actual CI outcomes;
these are controlled filesystem interruption equivalents, not physical power
cut or live-recording qualification.


## Descriptor-pinned snapshot access

For the Linux read-only exFAT view, the verified mount retains the actual
directory descriptor and exposes its descriptor-rooted path instead of
the mutable mountpoint. Candidate parsing and staging use this pinned
root; the MP4 probe opens the regular file and passes that descriptor to
Linux ffprobe rather than resolving the path again in a separate process.
Recheck the verified mount before/after candidate processing, staging,
cursor and observation commit. A detected detach/replacement fails closed;
the serial observation transaction rolls back uncommitted metadata and the
existing durable-spool recovery semantics remain intact.

The hosted disposable Btrfs/exFAT test replaces an isolated view's mount
path during a prepared scan, checks that the pinned view and ffprobe still
reference the old bytes, rejects staging under the stale observation,
preserves the prior observation, restores the old mount, and then stages
and independently restores a new valid snapshot. This closes the root
pathname substitution gap in the isolated view path, not every production
medium-removal race. The mount identity check also rejects an observed nested
mount, including a same-filesystem bind; hosted tests insert a bind before
and during a scan and verify that the prior observation survives. This is a
fail-closed check at the existing scan and commit boundaries, not atomic
protection against a privileged process changing mounts between checks. The
actual removable-media adapter must additionally fence identity/generation
and in-flight durable archive and cleanup operations. See [media-service.md](media-service.md).
