#!/usr/bin/env bash
# This script is destructive ONLY to newly created disposable regular-file
# backing images in an ephemeral GitHub hosted runner; no real USB touched.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted && $(id -u) == 0 ]] || {
  echo "Virtual USB test requires a disposable hosted runner" >&2
  exit 2
}
test ! -e /sys/module/dummy_hcd
test ! -e /sys/kernel/config/usb_gadget/xiaomiauto_bench
if ! modinfo dummy_hcd >/dev/null 2>&1; then
  extra="linux-modules-extra-$(uname -r)"
  if apt-cache show "$extra" >/dev/null 2>&1; then
    apt-get -o Acquire::Retries=1 -o Acquire::http::Timeout=30 install -y --no-install-recommends "$extra"
  fi
fi
if ! modinfo dummy_hcd >/dev/null 2>&1; then
  printf '{"status":"blocked","reason":"running hosted kernel lacks dummy_hcd","physical_qualification":false}\n'
  exit 0
fi
work=$(mktemp -d /tmp/xiaomiauto-ci-usb.XXXXXXXX)
image="$work/disposable.img"
host="$work/host"
mkdir "$host"
udc=dummy_udc.0
gadget=/sys/kernel/config/usb_gadget/xiaomiauto_bench
bound=0
loaded=0
configfs_owned=0
cleanup() {
  local original=$?
  set +e
  if mountpoint -q "$host"; then
    umount "$host" || original=1
  fi
  if ! mountpoint -q "$host" && [[ "$bound" == 1 && -d "$gadget" ]]; then
    xiaomiauto-usb usb-plan "$image" "$udc" --teardown-after-host-eject > "$work/down.sh" &&
      sh "$work/down.sh" || original=1
  fi
  if [[ "$loaded" == 1 && ! -e "$gadget" ]]; then
    modprobe -r dummy_hcd || original=1
  fi
  if [[ "$configfs_owned" == 1 && ! -e "$gadget" ]]; then
    umount /sys/kernel/config || original=1
  fi
  if ! mountpoint -q "$host" && [[ ! -e "$gadget" ]]; then
    rm -rf -- "$work"
  else
    echo "Retaining failed disposable state on this runner" >&2
    original=1
  fi
  exit "$original"
}
trap cleanup EXIT
modprobe libcomposite
modprobe usb_storage
if ! mountpoint -q /sys/kernel/config; then
  mount -t configfs none /sys/kernel/config
  configfs_owned=1
fi
modprobe dummy_hcd is_super_speed=1 is_high_speed=1 num=1
loaded=1
test -d "/sys/class/udc/$udc"
test ! -e "$gadget"
# Only this regular file is formatted. No host block device is formatted.
xiaomiauto-usb usb-prepare "$image" --size-mib 256
mount -t exfat -o loop,nosuid,nodev,noexec "$image" "$host"
printf 'xiaomiauto disposable host probe\n' > "$host/PROBE.TXT"
sync -f "$host"
umount "$host"
start_ns() { python3 -c 'import time; print(time.monotonic_ns())'; }
bind_and_read() {
  xiaomiauto-usb usb-plan "$image" "$udc" > "$work/up.sh"
  local started
  started=$(start_ns)
  sh "$work/up.sh"
  bound=1
  local probe block=""
  # Only the exact dummy_hcd device with bench USB identity can be returned.
  for _ in $(seq 1 120); do
    probe=$(xiaomiauto-usb usb-probe)
    block=$(printf '%s' "$probe" | python3 -c 'import json,sys; x=json.load(sys.stdin); print(x["block_name"] if x else "")')
    if [[ -n "$block" && -b "/dev/$block" ]]; then break; fi
    sleep 0.25
  done
  [[ "$block" =~ ^[A-Za-z0-9_-]+$ && -b "/dev/$block" ]]
  # Recheck identity and disposable label before ever mounting.
  test "$(xiaomiauto-usb usb-probe | python3 -c 'import json,sys; print(json.load(sys.stdin)["block_name"])')" = "$block"
  test "$(blkid -s LABEL -o value "/dev/$block")" = XIAOMBENCH
  mount -t exfat -o nosuid,nodev,noexec "/dev/$block" "$host"
  test "$(cat "$host/PROBE.TXT")" = "xiaomiauto disposable host probe"
  python3 - "$started" "$probe" <<'PY'
import json,sys,time
p=json.loads(sys.argv[2])
print(json.dumps({"status":"virtual_enumeration","negotiated_mbps":p["speed_mbps"],
 "setup_to_first_read_ms":(time.monotonic_ns()-int(sys.argv[1]))/1e6,"physical_qualification":False}))
PY
}
detach() {
  sync -f "$host"
  umount "$host"
  xiaomiauto-usb usb-plan "$image" "$udc" --teardown-after-host-eject > "$work/down.sh"
  sh "$work/down.sh"
  bound=0
  test ! -e "$gadget"
  for _ in $(seq 1 40); do
    if [[ "$(xiaomiauto-usb usb-probe)" == null ]]; then return; fi
    sleep 0.25
  done
  echo "virtual USB device did not disappear" >&2
  exit 1
}
bind_and_read
xiaomiauto-usb host-benchmark --mount "$host" --confirm-disposable \
  --size-mib 128 --runtime 20 --flush-count 10 --reserve-mib 64 > "$work/bench.json"
python3 - "$work/bench.json" <<'PY'
import json,sys
from pathlib import Path
s=json.loads(Path(sys.argv[1]).read_text())
assert s["negotiated_mbps"]>0 and not s["physical_qualification"]
assert s["write"]["bytes"]>=s["file_bytes"] and s["read"]["bytes"]>0
assert s["flush"]["samples"]==10
assert s["write"]["minimum_rolling_60s_MB_s"] is None
print(json.dumps(s))
PY
detach
bind_and_read
detach
echo "PASS: virtual USB mass-storage setup, host read/write, flush, teardown and re-enumeration; no physical throughput or cold boot qualification"
