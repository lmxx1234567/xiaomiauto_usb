#!/usr/bin/env bash
# Root on an ephemeral hosted runner ONLY. Never use a physical disk.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted && $(id -u) == 0 ]] || {
  echo "CI storage qualification requires a disposable GitHub hosted runner" >&2
  exit 2
}
work=$(mktemp -d /tmp/xiaomiauto-ci-storage.XXXXXXXX)
outer="$work/outer.img"
fs="$work/fs"
live="$work/live"
mkdir "$fs" "$live"
cleanup() {
  local original=$?
  set +e
  umount "$live" 2>/dev/null
  # A failed publication may have left a mounted view inside its staging dir.
  if mountpoint -q "$fs"; then
    for view in "$fs"/inbox/*/view "$fs"/inbox/.publishing-*/view; do
      if mountpoint -q "$view"; then umount "$view" || original=1; fi
    done
    umount "$fs" || original=1
  fi
  if ! mountpoint -q "$live" && ! mountpoint -q "$fs"; then
    rm -rf -- "$work"
  else
    echo "Retaining failed mount in $work on disposable runner" >&2
    original=1
  fi
  exit "$original"
}
trap cleanup EXIT
# Format only the freshly created regular file; mount -o loop allocates its own
# loop, never select or reconfigure an existing block device.
( set -o noclobber; : > "$outer" )
truncate -s 1G "$outer"
test -f "$outer" && test ! -L "$outer"
mkfs.btrfs -q -f "$outer"
mount -t btrfs -o loop,nosuid,nodev,noexec "$outer" "$fs"
btrfs subvolume create "$fs/source"
mkdir "$fs/inbox"
image="$fs/source/disposable.img"
inbox="$fs/inbox"
one=00000000000000000001
two=00000000000000000002
three=00000000000000000003
xiaomiauto-usb usb-prepare "$image" --size-mib 128
write_fixture() {
  mount -t exfat -o loop,nosuid,nodev,noexec "$image" "$live"
  printf '%s\n' "$1" > "$live/test.txt"
  # Distinct durations make the subprocess descriptor proof discriminating.
  cp "$work/$1-probe.mp4" "$live/probe.mp4"
  local event="$live/MiCam/SentryClips/fixture-event"
  if [[ ! -d "$event" ]]; then
    mkdir -p "$event"
    for camera in Front Back LeftBack RightBack; do
      cp "$work/fixture.mp4" "$event/2026-01-01_01-00-00_$camera.mp4"
    done
    printf '{"synthetic":true}\n' > "$event/loc.json"
  fi
  # Force real retained COW extents when the live image is changed in place.
  dd if=/dev/urandom of="$live/cow.bin" bs=1M count=8 conv=notrunc status=none
  sync -f "$live"
  umount "$live"
}
publish() {
  xiaomiauto-usb storage-plan snapshot "$image" "$inbox" "$1" --reserve-mib 64 > "$work/publish.sh"
  sh "$work/publish.sh"
  test -f "$inbox/$1/READY"
  mountpoint -q "$inbox/$1/view"
  findmnt -n -M "$inbox/$1/view" -o OPTIONS | tr , '\n' | grep -Fx ro
}
release() {
  xiaomiauto-usb storage-plan release "$inbox" "$1" --consumed-sequence "$1" --confirm-disposable > "$work/release.sh"
  sh "$work/release.sh"
  test ! -e "$inbox/$1"
}
ffmpeg -hide_banner -loglevel error -f lavfi -i testsrc2=size=160x120:rate=10 -t 1 -c:v mpeg4 "$work/fixture.mp4"
ffmpeg -hide_banner -loglevel error -f lavfi -i testsrc2=size=160x120:rate=10 -t 2 -c:v mpeg4 "$work/changed-probe.mp4"
cp "$work/fixture.mp4" "$work/original-probe.mp4"
write_fixture original
publish "$one"
test "$(cat "$inbox/$one/view/test.txt")" = original
before_hash=$(sha256sum "$inbox/$one/view/cow.bin" | cut -d ' ' -f 1)
# Crash-equivalent state before READY/rename: valid isolated snapshot remains.
umount "$inbox/$one/view"
mv -- "$inbox/$one" "$inbox/.publishing-$one"
rm -- "$inbox/.publishing-$one/READY"
if xiaomiauto-usb storage-plan snapshot "$image" "$inbox" "$two" --reserve-mib 64 > "$work/unexpected.sh"; then
  echo "Later publication must not bypass earlier crash residue" >&2
  exit 1
fi
xiaomiauto-usb storage-plan resume-publish "$inbox" "$one" > "$work/resume-publish.sh"
sh "$work/resume-publish.sh"
test -f "$inbox/$one/READY"
test "$(sha256sum "$inbox/$one/view/cow.bin" | cut -d ' ' -f 1)" = "$before_hash"
exclusive_before=$(btrfs filesystem du -s --raw "$inbox/$one/snapshot/disposable.img" | awk 'NR==2{print $2}')
write_fixture changed
publish "$two"
test "$(cat "$inbox/$one/view/test.txt")" = original
test "$(cat "$inbox/$two/view/test.txt")" = changed
test "$(sha256sum "$inbox/$one/view/cow.bin" | cut -d ' ' -f 1)" = "$before_hash"
test "$(sha256sum "$inbox/$two/view/cow.bin" | cut -d ' ' -f 1)" != "$before_hash"
exclusive_after=$(btrfs filesystem du -s --raw "$inbox/$one/snapshot/disposable.img" | awk 'NR==2{print $2}')
[[ "$exclusive_before" =~ ^[0-9]+$ && "$exclusive_after" =~ ^[0-9]+$ ]]
test "$exclusive_after" -gt "$exclusive_before"
printf 'COW retained exclusive bytes before=%s after=%s\n' "$exclusive_before" "$exclusive_after"
# Actual mounted-view pathname replacement must never redirect a pinned scan.
# Both views are pre-existing isolated readonly snapshots on the disposable
# runner. Restore the original mount before the normal qualification resumes.
PYTHONPATH=/usr/lib/xiaomiauto-usb python3 - "$work" "$inbox/$one" "$inbox/$two" <<'PY_PIN'
import subprocess,sys
from pathlib import Path
from xiaomiauto_usb.snapshot_mount import verified_view,SnapshotMountUnavailable
from xiaomiauto_usb.micam import Profile,probe_duration,event_manifest
from xiaomiauto_usb.queue import Queue,local_transport
from xiaomiauto_usb.manifest import verify
from xiaomiauto_usb.receiver import Receiver
from xiaomiauto_usb.timing import TickTiming
work,a,b=map(Path,sys.argv[1:])
profile=Profile.load("/usr/lib/xiaomiauto-usb/contracts/examples/micam-candidate-profile.json")
queue=Queue(work/"pin-queue")
view=a/"view"
clip=Path("MiCam/SentryClips/fixture-event/2026-01-01_01-00-00_Front.mp4")
def cmd(*args):
    subprocess.run(args,check=True,timeout=10,capture_output=True)
def is_mounted():
    return subprocess.run(["mountpoint","-q",str(view)],timeout=5).returncode==0
def swap():
    cmd("umount","-l",str(view))
    cmd("mount","-t","exfat","-o","loop,ro,nosuid,nodev,noexec",
        str(b/"snapshot/disposable.img"),str(view))
try:
    with verified_view(a) as pinned:
        assert queue.observe(pinned,"one",profile=profile)["held"]==1
    # A mount nested under the verified root can redirect a relative path.
    # Test same-device and other-device binds before a scan and a bind
    # inserted after candidate validation, before observation application.
    target=view/clip.parent
    device=target.stat().st_dev
    for source,same_device in ((target,True),(b/"view"/clip.parent,False)):
        cmd("mount","--bind",str(source),str(target))
        try:
            assert (target.stat().st_dev==device)==same_device
            assert subprocess.run(["mountpoint","-q",str(target)],timeout=5).returncode==0
            try:
                with verified_view(a):
                    raise RuntimeError("nested mount accepted")
            except SnapshotMountUnavailable:
                pass
        finally:
            cmd("umount",str(target))
    nested_inserted=False
    def nest():
        global nested_inserted
        cmd("mount","--bind",str(target),str(target))
        nested_inserted=True
    try:
        with verified_view(a) as pinned:
            try:
                queue.observe(pinned,"two",profile=profile,_bench_before_apply=nest)
            except SnapshotMountUnavailable:
                assert nested_inserted
                assert subprocess.run(["mountpoint","-q",str(target)],timeout=5).returncode==0
                assert queue.status()["pending"]==0
                assert queue.db.execute("SELECT DISTINCT view FROM observations").fetchall()==[("one",)]
                raise
            raise RuntimeError("nested mount accepted during observe")
    except SnapshotMountUnavailable:
        assert nested_inserted
    finally:
        if subprocess.run(["mountpoint","-q",str(target)],timeout=5).returncode==0:
            cmd("umount",str(target))
    with verified_view(a):
        pass
    print("ISOLATED_NESTED_SNAPSHOT_PASS same_device_rejected=1 other_device_rejected=1 "
          "midscan_rejected=1 prior_observation_preserved=1 unmount_recovery_valid=1")
    rejected=False
    try:
        with verified_view(a) as pinned:
            try:
                queue.observe(pinned,"two",profile=profile,_bench_before_apply=swap)
            except SnapshotMountUnavailable:
                # The descriptor still returns A rather than the substituted B.
                assert (Path(pinned)/"test.txt").read_text().strip()=="original"
                assert (view/"test.txt").read_text().strip()=="changed"
                assert abs(probe_duration(Path(pinned)/"probe.mp4")-1)<0.01
                assert abs(probe_duration(view/"probe.mp4")-2)<0.01
                assert queue.status()["pending"]==0
                assert queue.db.execute("SELECT DISTINCT view FROM observations").fetchall()==[("one",)]
                raise
            raise RuntimeError("replacement accepted during observe")
    except SnapshotMountUnavailable:
        rejected=True
    finally:
        if is_mounted():
            cmd("umount",str(view))
        cmd("mount","-t","exfat","-o","loop,ro,nosuid,nodev,noexec",
            str(a/"snapshot/disposable.img"),str(view))
    assert rejected
    with verified_view(b) as pinned_b:
        assert queue.observe(pinned_b,"two",profile=profile)["staged"]==1
        body,obj=event_manifest(Path(pinned_b)/clip.parent,profile)
    with local_transport(work/"pin-nas") as transport:
        assert queue.transfer(transport,quota=10_000_000,allow=True)=="verified"
    Receiver(work/"pin-nas").restore(obj["device"],obj["event"],work/"pin-restored")
    assert verify(work/"pin-restored")==body
    cache_queue=Queue(work/"probe-cache-queue")
    try:
        cache_queue.timing=TickTiming(1)
        with verified_view(a) as pinned:
            assert cache_queue.observe(pinned,"one",profile=profile,
                _bench_before_apply=lambda:None,_priority_stage=True)["held"]==1
        assert cache_queue.timing.phases["media_probe"]["count"]==4
        first_bytes=cache_queue.timing.counters["source_hash_bytes"]
        cache_queue.timing=TickTiming(2)
        with verified_view(b) as pinned:
            assert cache_queue.observe(pinned,"two",profile=profile,
                _bench_before_apply=lambda:None,_priority_stage=True)["staged"]==1
        assert cache_queue.timing.counters["media_probe_reused"]==4
        assert cache_queue.timing.counters["source_hash_bytes"]==first_bytes
        assert "media_probe" not in cache_queue.timing.phases
        with local_transport(work/"probe-cache-nas") as transport:
            assert cache_queue.transfer(transport,quota=10_000_000,allow=True)=="verified"
        Receiver(work/"probe-cache-nas").restore(obj["device"],obj["event"],work/"probe-cache-restored")
        assert verify(work/"probe-cache-restored")==body
        print("ISOLATED_MEDIA_PROBE_CACHE_PASS full_hashes=1 verified_pin=1 independent_restore=1")
    finally:
        cache_queue.db.close()
    print("ISOLATED_SNAPSHOT_PIN_PASS old_bytes_pinned=1 stale_observe_rejected=1 "
          "prior_observation_preserved=1 replacement_probe_pinned=1 independent_restore=1")
finally:
    queue.db.close()
PY_PIN
# Lower actual available space on the disposable Btrfs filesystem with a
# bounded, allocated filler OUTSIDE the recording and inbox directories.
# Keep at least the computed reserve margin, never pack the filesystem full.
headroom=$(xiaomiauto-usb storage-headroom "$image" "$inbox" --reserve-mib 64)
fill_bytes=$(python3 - "$headroom" <<'PY_SPACE'
import json,sys
r=json.loads(sys.argv[1])
assert r["allowed"],r
print(r["estimated_available_bytes"]-r["required_bytes"]+16*1024*1024)
PY_SPACE
)
fallocate -l "$fill_bytes" "$fs/ci-reserve-filler"
sync -f "$fs"
xiaomiauto-usb storage-plan snapshot "$image" "$inbox" "$three" --reserve-mib 64 > "$work/low-space.sh"
if sh "$work/low-space.sh"; then
  echo "Insufficient actual COW headroom was accepted" >&2
  exit 1
fi
test ! -e "$inbox/$three" && test ! -e "$inbox/.publishing-$three"
test "$(sha256sum "$inbox/$one/view/cow.bin" | cut -d ' ' -f 1)" = "$before_hash"
# Release only the newly created filler, not any source or snapshot.
rm -- "$fs/ci-reserve-filler"
btrfs filesystem sync "$fs"
xiaomiauto-usb storage-headroom "$image" "$inbox" --reserve-mib 64
# Reboot-equivalent detach with persisted READY + later valid snapshot.
umount "$inbox/$one/view"
worker_user=${SUDO_USER:?hosted runner invoking sudo required}
test "$(id -u "$worker_user")" != 0
chmod 0755 "$work"
install -d -m 0700 -o "$worker_user" "$work/worker"
signal="$work/signals.json"
queue="$work/worker/queue"
receiver="$work/worker/receiver"
profile=/usr/lib/xiaomiauto-usb/contracts/examples/micam-candidate-profile.json
daemon_once() {
  python3 - "$signal" <<'PY_SIGNAL'
import json,sys,time
from pathlib import Path
p=Path(sys.argv[1])
p.write_text(json.dumps(dict.fromkeys(("power","snapshot_safe","recording_headroom",
    "thermal_headroom","hotspot","internet","nas","quota"),True) |
    {"observed_at_unix":time.time()}))
PY_SIGNAL
  runuser -u "$worker_user" -- xiaomiauto-usb daemon --queue "$queue" --inbox "$inbox" --signals "$signal" \
    --snapshot-kind loop --candidate-profile "$profile" --local "$receiver" \
    --quota 10000000 --reserve 0 --iterations 1
}
assert_hold() {
  daemon_once | tee "$work/daemon.json"
  xiaomiauto-usb status "$queue" > "$work/status.json"
  python3 - "$work/daemon.json" "$work/status.json" <<'PY_HOLD'
import json,sys
from pathlib import Path
d,s=(json.loads(Path(p).read_text()) for p in sys.argv[1:])
assert d=={"capture":None,"transfer":"snapshot_mount_unavailable"},d
assert "last_snapshot_sequence" not in s["status"],s
assert s["verified"]==0 and s["pending"]==0,s
PY_HOLD
}
assert_hold
# Even a different read-only exFAT image mounted at the exact path must fail.
mount -t exfat -o loop,ro,nosuid,nodev,noexec "$inbox/$two/snapshot/disposable.img" "$inbox/$one/view"
assert_hold
umount "$inbox/$one/view"
xiaomiauto-usb storage-plan remount "$inbox" "$one" > "$work/remount.sh"
sh "$work/remount.sh"
# Re-open on every daemon invocation, exactly as after a process restart.
daemon_once
daemon_once
xiaomiauto-usb status "$queue" > "$work/status.json"
PYTHONPATH=/usr/lib/xiaomiauto-usb python3 - "$work" "$inbox/$one/view/MiCam/SentryClips/fixture-event" "$profile" "$two" <<'PY_VERIFY'
import json,sys
from pathlib import Path
from xiaomiauto_usb.micam import Profile,event_manifest
from xiaomiauto_usb.manifest import verify,digest
from xiaomiauto_usb.receiver import Receiver
work,event,profile=map(Path,sys.argv[1:4])
status=json.loads((work/"status.json").read_text())
assert status["verified"]==1 and status["pending"]==0,status
assert status["status"]["last_snapshot_sequence"]==sys.argv[4],status
body,manifest=event_manifest(event,Profile.load(profile))
receipt=Receiver(work/"worker/receiver").restore(manifest["device"],manifest["event"],work/"restored")
assert receipt==digest(body)
assert verify(work/"restored")==body
assert len(manifest["files"])==5
print("Reboot-equivalent detach/wrong backing fail-closed; remount and restart restored exactly five files")
PY_VERIFY
# Destroy only the NEW disposable image's contents for a negative test.
truncate -s 0 "$image"
truncate -s 128M "$image"
xiaomiauto-usb storage-plan snapshot "$image" "$inbox" "$three" --reserve-mib 64 > "$work/publish.sh"
if sh "$work/publish.sh"; then
  echo "Invalid filesystem was accepted" >&2
  exit 1
fi
test ! -e "$inbox/$three"
test ! -e "$inbox/.publishing-$three/READY"
test "$(cat "$inbox/$one/view/test.txt")" = original
test "$(cat "$inbox/$two/view/test.txt")" = changed
# Crash-equivalent release after persisted intent + actual unmount/delete.
# This is only after the worker has consumed and verified both views.
touch "$inbox/$one/RELEASING"
sync -f "$inbox/$one"
umount "$inbox/$one/view"
btrfs subvolume delete "$inbox/$one/snapshot"
sync -f "$inbox"
release "$one"
release "$one" # idempotent retry even after target has gone
release "$two"
echo "Qualified Btrfs/exFAT isolation, atomic publish, rejection and release on the hosted Linux runner"
