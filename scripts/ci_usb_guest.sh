#!/usr/bin/env bash
# Download/extract signed distro kernel packages; boot only a disposable guest.
# This does NOT install a kernel on the runner, attach a disk, or use host USB.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted && $(id -u) == 0 ]] || {
  echo "Guest USB test requires a disposable hosted runner" >&2
  exit 2
}
repo=$(pwd)
work=$(mktemp -d /tmp/xiaomiauto-guest.XXXXXXXX)
root="$work/root"
unpack="$work/kernel"
mkdir "$root" "$unpack" "$work/downloads" "$work/mount"
cleanup() {
  local rc=$?
  set +e
  if mountpoint -q "$work/mount"; then umount "$work/mount" || rc=1; fi
  if ! mountpoint -q "$work/mount"; then rm -rf -- "$work"; fi
  exit "$rc"
}
trap cleanup EXIT
# Pick the current Ubuntu generic kernel from the signed apt repository.
# Extract packages, never install/reboot the hosted VM kernel.
package=$(apt-cache depends --important linux-image-generic |
    awk '/Depends: linux-image-[0-9].*-generic$/ && !seen {print $2; seen=1}')
[[ "$package" =~ ^linux-image-[0-9][0-9A-Za-z.+-]*-generic$ ]]
version="${package#linux-image-}"
(
  cd "$work/downloads"
  apt-get -o Acquire::Retries=1 -o Acquire::http::Timeout=30 download \
    "$package" "linux-modules-$version" "linux-modules-extra-$version"
  for deb in *.deb; do dpkg-deb -x "$deb" "$unpack"; done
)
kernel="$unpack/boot/vmlinuz-$version"
test -f "$kernel"
if [[ ! -d "$unpack/lib/modules/$version" && -d "$unpack/usr/lib/modules/$version" ]]; then
  mkdir -p "$unpack/lib"
  ln -s ../usr/lib/modules "$unpack/lib/modules"
fi
test -d "$unpack/lib/modules/$version"
depmod -b "$unpack" "$version"
if ! modprobe -C /dev/null -d "$unpack" -S "$version" --show-depends dummy_hcd >/dev/null 2>&1; then
  # Generic distro kernels may omit this optional debugging driver as well.
  # Build the exact same Ubuntu source revision against its matching headers;
  # never insert the resulting module into the running host kernel.
  pkg_version=$(dpkg-deb -f "$work/downloads"/"${package}"_*.deb Version)
  linux_base="${version%%-*}"
  apt-get -o Acquire::Retries=1 -o Acquire::http::Timeout=30 install -y --no-install-recommends \
    "linux-headers-$version=$pkg_version" build-essential gcc-13
  (
    cd "$work/downloads"
    apt-get -o Acquire::Retries=1 -o Acquire::http::Timeout=30 download "linux-source-$linux_base=$pkg_version"
  )
  mkdir "$work/source" "$work/external-module"
  dpkg-deb -x "$work/downloads"/linux-source-*.deb "$work/source"
  source_tar=$(find "$work/source/usr/src" -type f -name 'linux-source-*.tar.*' -print -quit)
  test -f "$source_tar"
  member=$(tar -tf "$source_tar" | awk '/\/drivers\/usb\/gadget\/udc\/dummy_hcd.c$/ {print; n++} END {if(n!=1)exit 1}')
  tar -xOf "$source_tar" "$member" > "$work/external-module/dummy_hcd.c"
  printf 'obj-m += dummy_hcd.o\n' > "$work/external-module/Makefile"
  make -C "/usr/src/linux-headers-$version" M="$work/external-module" CC=gcc-13 -j2 modules
  mkdir -p "$unpack/lib/modules/$version/extra"
  cp "$work/external-module/dummy_hcd.ko" "$unpack/lib/modules/$version/extra/"
  depmod -b "$unpack" "$version"
  echo "Built optional guest-only dummy_hcd from matching Ubuntu source and headers: $pkg_version"
fi
mkdir -p "$root/bin" "$root/proc" "$root/sys" "$root/dev" "$root/host" "$root/modules" "$root/tmp"
# Console nodes exist only inside the new disposable initramfs tree.
mknod "$root/dev/console" c 5 1
mknod "$root/dev/null" c 1 3
install -m 0755 "$(command -v busybox)" "$root/bin/busybox"
for applet in sh mount umount mkdir cat cut readlink dirname basename test sleep awk dd sync sha256sum insmod poweroff rmdir rm ls ln tr mv touch cp; do
  ln -s busybox "$root/bin/$applet"
done
# Copy only required distro user-space tools and their dynamic dependencies
# into the isolated guest. No host disk or host directories are attached.
copy_guest_binary() {
  local executable lib
  executable=$(command -v "$1")
  install -Dm755 "$executable" "$root/bin/$1"
  if ldd "$executable" | grep -q 'not found'; then return 1; fi
  while read -r lib; do
    [[ "$lib" == /* && -f "$lib" ]]
    install -Dm755 "$lib" "$root$lib"
  done < <(ldd "$executable" | awk '/=> \/[^ ]+/ {print $3} /^[[:space:]]*\/[^ ]+/ {print $1}')
}
for tool in btrfs mkfs.btrfs fsck.exfat sg_start; do copy_guest_binary "$tool"; done
printf '#!/bin/sh\nset -eu\n' > "$root/load-modules.sh"
declare -A seen
for module in libcomposite usb_f_mass_storage usb_storage sd_mod sg exfat loop btrfs dummy_hcd; do
  # Missing modules are a genuine failure for this configured guest kernel.
  dependencies=$(modprobe -C /dev/null -d "$unpack" -S "$version" --show-depends "$module")
  while read -r action path _; do
    [[ "$action" == insmod ]] || continue
    [[ "$path" == "$unpack/"* && -f "$path" ]]
    [[ -n "${seen[$path]:-}" ]] && continue
    seen["$path"]=1
    name=$(basename "$path")
    case "$name" in
      *.ko.zst) name="${name%.zst}"; zstd -q -d -c "$path" > "$root/modules/$name" ;;
      *.ko.xz) name="${name%.xz}"; xz -d -c "$path" > "$root/modules/$name" ;;
      *.ko.gz) name="${name%.gz}"; gzip -d -c "$path" > "$root/modules/$name" ;;
      *.ko) cp "$path" "$root/modules/$name" ;;
      *) exit 1 ;;
    esac
    [[ "$name" =~ ^[A-Za-z0-9_.+-]+$ ]]
    if [[ "$name" == dummy_hcd.ko ]]; then
      printf 'insmod /modules/%s is_super_speed=1 is_high_speed=1 num=1\n' "$name" >> "$root/load-modules.sh"
    else
      printf 'insmod /modules/%s\n' "$name" >> "$root/load-modules.sh"
    fi
  done <<< "$dependencies"
done
test -f "$root/modules/dummy_hcd.ko"
# Fresh regular-file image; seed a read probe on the host before packing.
mkdir -p "$work/cow-volume/source"
image="$work/cow-volume/source/disposable.img"
python3 -m bench.prepare_image "$image" --size-mib 128
mount -t exfat -o loop,nosuid,nodev,noexec "$image" "$work/mount"
printf 'xiaomiauto disposable host probe\n' > "$work/mount/PROBE.TXT"
sync -f "$work/mount"
umount "$work/mount"
# Generate the exact same scripts used by the real test package, with an image
# path that exists only inside the guest's initramfs when it runs.
python3 -m bench.usb_plan "$image" dummy_udc.0 > "$root/usb-up.sh"
python3 -m bench.usb_plan "$image" dummy_udc.0 --teardown-after-host-eject > "$root/usb-down.sh"
python3 -m bench.usb_plan "$image" dummy_udc.0 --fixed-media > "$root/usb-fixed-up.sh"
python3 -m bench.usb_plan "$image" dummy_udc.0 --fixed-media --teardown-after-host-eject > "$root/usb-fixed-down.sh"
mkdir -p "$root$(dirname "$image")"
cp "$image" "$root$image"
printf "%s\n" "$image" > "$root/image-path"
head -c 1048576 /dev/zero | sha256sum | cut -d ' ' -f 1 > "$root/expected-sha"
install -m 0755 "$repo/scripts/guest_usb_init.sh" "$root/init"
# BusyBox is static; guest sees only virtual RAM and the synthetic backing image.
(cd "$root" && find . -print0 | cpio --null -o --format=newc 2>/dev/null | gzip -1 > "$work/initramfs.gz")
timeout 240s qemu-system-x86_64 -accel tcg,thread=multi -m 1024 -smp 2 \
  -kernel "$kernel" -initrd "$work/initramfs.gz" \
  -append 'console=ttyS0 rdinit=/init panic=-1 quiet' \
  -display none -serial stdio -monitor none -nodefaults -nic none -no-reboot \
  2>&1 | tr -d '\r' | tee "$work/guest.log"
grep -Fx VIRTUAL_USB_PASS "$work/guest.log"
test "$(grep -c '^VIRTUAL_USB_ENUM speed_mbps=' "$work/guest.log")" = 4
grep -Fx VIRTUAL_FIXED_MEDIA_PASS "$work/guest.log"
grep -Fx VIRTUAL_COW_COEXISTENCE_PASS "$work/guest.log"
echo "Qualified isolated guest virtual gadget setup/read/write/flush/re-enumeration, fixed/removable logical eject, and read-only COW coexistence; physical qualification false"
