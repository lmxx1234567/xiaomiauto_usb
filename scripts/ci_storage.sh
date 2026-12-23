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
  sync -f "$live"
  umount "$live"
}
publish() {
  xiaomiauto-usb storage-plan snapshot "$image" "$inbox" "$1" > "$work/publish.sh"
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
write_fixture original
publish "$one"
test "$(cat "$inbox/$one/view/test.txt")" = original
write_fixture changed
publish "$two"
test "$(cat "$inbox/$one/view/test.txt")" = original
test "$(cat "$inbox/$two/view/test.txt")" = changed
# Destroy only the NEW disposable image's contents for a negative test.
truncate -s 0 "$image"
truncate -s 128M "$image"
xiaomiauto-usb storage-plan snapshot "$image" "$inbox" "$three" > "$work/publish.sh"
if sh "$work/publish.sh"; then
  echo "Invalid filesystem was accepted" >&2
  exit 1
fi
test ! -e "$inbox/$three"
test ! -e "$inbox/.publishing-$three/READY"
test "$(cat "$inbox/$one/view/test.txt")" = original
test "$(cat "$inbox/$two/view/test.txt")" = changed
release "$one"
release "$two"
echo "Qualified Btrfs/exFAT isolation, atomic publish, rejection and release on the hosted Linux runner"
