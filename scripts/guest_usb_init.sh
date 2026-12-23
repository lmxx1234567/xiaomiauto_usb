#!/bin/sh
# Runs only as PID 1 inside a networking-disabled throwaway initramfs guest.
set -eu
export PATH=/bin:/sbin
trap 'echo VIRTUAL_USB_FAIL; poweroff -f' EXIT
test "$$" = 1
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
sh /load-modules.sh
mount -t configfs none /sys/kernel/config
test -d /sys/class/udc/dummy_udc.0
test ! -e /sys/kernel/config/usb_gadget/xiaomiauto_bench
# Move only the seeded disposable file from initramfs into a fresh Btrfs
# filesystem created on a sparse RAM-backed regular file in this guest.
image=$(cat /image-path)
source=$(dirname "$image")
backing=$(dirname "$source")
test -f "$image"
test "$(ls -A "$source")" = disposable.img
mv "$image" /tmp/seed.img
rmdir "$source"
dd if=/dev/zero of=/tmp/outer.img bs=1048576 count=0 seek=512
mkfs.btrfs -q -f /tmp/outer.img
mount -t btrfs -o loop,nosuid,nodev,noexec /tmp/outer.img "$backing"
btrfs subvolume create "$source"
mv /tmp/seed.img "$image"
mkdir /frozen-view
now() { cut -d ' ' -f 1 /proc/uptime; }
probe() {
  result=
  for candidate in /sys/class/block/*; do
    test -d "$candidate" || continue
    test ! -e "$candidate/partition" || continue
    device_path=$(readlink -f "$candidate")
    case "$device_path" in */dummy_hcd.*/*) ;; *) continue ;; esac
    ancestor=$device_path
    while test "$ancestor" != /; do
      if test -f "$ancestor/idVendor" && test -f "$ancestor/idProduct" &&
         test -f "$ancestor/product" && test -f "$ancestor/serial" &&
         test -f "$ancestor/speed"; then
        if test "$(cat "$ancestor/idVendor")" = 1d6b &&
           test "$(cat "$ancestor/idProduct")" = 0104 &&
           test "$(cat "$ancestor/product")" = xiaomiauto-bench &&
           test "$(cat "$ancestor/serial")" = bench-only; then
          test -z "$result" || return 2
          result="$(basename "$candidate") $(cat "$ancestor/speed")"
        fi
        break
      fi
      ancestor=$(dirname "$ancestor")
    done
  done
  printf '%s' "$result"
}
attach_read() {
  started=$(now)
  sh /usb-up.sh
  count=0
  while :; do
    info=$(probe)
    if test -n "$info"; then
      name=$(printf '%s' "$info" | cut -d ' ' -f 1)
      speed=$(printf '%s' "$info" | cut -d ' ' -f 2)
      case "$name" in ''|*[!A-Za-z0-9_-]*) return 1 ;; esac
      if test -b "/dev/$name"; then break; fi
    fi
    count=$((count+1))
    test "$count" -lt 100 || return 1
    sleep 0.2
  done
  # Only the unique exact dummy_hcd device is eligible; the guest has no
  # attached host disks, host network, or host directory passthrough.
  test "$(probe)" = "$info"
  mount -t exfat -o nosuid,nodev,noexec "/dev/$name" /host
  test "$(cat /host/PROBE.TXT)" = "xiaomiauto disposable host probe"
  ended=$(now)
  elapsed=$(awk -v a="$started" -v b="$ended" 'BEGIN{printf "%.0f", (b-a)*1000}')
  echo "VIRTUAL_USB_ENUM speed_mbps=$speed setup_to_first_read_ms=$elapsed"
}
detach() {
  sync
  umount /host
  sh /usb-down.sh
  test ! -e /sys/kernel/config/usb_gadget/xiaomiauto_bench
  count=0
  while test -n "$(probe)"; do
    count=$((count+1))
    test "$count" -lt 100 || return 1
    sleep 0.2
  done
}
attach_read
dd if=/dev/zero of=/host/TEST.BIN bs=1048576 count=1
sync
test "$(sha256sum /host/TEST.BIN | cut -d ' ' -f 1)" = "$(cat /expected-sha)"
# Keep the exact same USB enumeration bound and host exFAT mounted while
# taking a Btrfs snapshot after an explicit host sync. Inspect only the copy.
dd if=/dev/zero of=/host/COW.BIN bs=1048576 count=1
sync
identity=$(probe)
btrfs subvolume snapshot -r "$source" "$backing/frozen"
test "$(btrfs property get -ts "$backing/frozen" ro)" = ro=true
fsck.exfat -n "$backing/frozen/disposable.img"
mount -t exfat -o loop,ro,nosuid,nodev,noexec "$backing/frozen/disposable.img" /frozen-view
test "$(cat /frozen-view/PROBE.TXT)" = "xiaomiauto disposable host probe"
test "$(sha256sum /frozen-view/COW.BIN | cut -d ' ' -f 1)" = "$(cat /expected-sha)"
# Host writer and independent read-only view coexist with an explicit
# handshake. Change the original file while the frozen view stays mounted.
(
  printf "changed-on-active-host\n" > /host/COW.BIN
  sync
  touch /tmp/writer-mutated
  count=0
  while test ! -f /tmp/reader-checked; do
    count=$((count+1))
    test "$count" -lt 100 || exit 1
    sleep 0.1
  done
  dd if=/dev/zero of=/host/AFTER.BIN bs=1048576 count=1
  sync
) &
writer=$!
count=0
while test ! -f /tmp/writer-mutated; do
  count=$((count+1))
  test "$count" -lt 100
  sleep 0.1
done
test "$(probe)" = "$identity"
test "$(cat /sys/kernel/config/usb_gadget/xiaomiauto_bench/UDC)" = dummy_udc.0
test "$(cat /host/COW.BIN)" = changed-on-active-host
test "$(sha256sum /frozen-view/COW.BIN | cut -d ' ' -f 1)" = "$(cat /expected-sha)"
touch /tmp/reader-checked
wait "$writer"
test "$(sha256sum /host/AFTER.BIN | cut -d ' ' -f 1)" = "$(cat /expected-sha)"
test ! -e /frozen-view/AFTER.BIN
test "$(probe)" = "$identity"
umount /frozen-view
btrfs subvolume delete "$backing/frozen"
test "$(probe)" = "$identity"
echo VIRTUAL_COW_COEXISTENCE_PASS
detach
attach_read
test "$(sha256sum /host/TEST.BIN | cut -d ' ' -f 1)" = "$(cat /expected-sha)"
detach
umount "$backing"
echo VIRTUAL_USB_PASS
trap - EXIT
poweroff -f
