# Debian package (bench preview)

The package includes the project's [MIT License](../LICENSE) as `/usr/share/doc/xiaomiauto-usb/copyright`. Keep this notice in redistributed packages and substantial portions of the project. Its dependencies retain their own licenses.

The same architecture-independent Python package targets Pi OS 64-bit and
Debian 12+ Radxa CM4 Linux images with Python 3.11+ and FFmpeg. There are no
bundled binary executables. A board-specific bootable image is deliberately
separate: Pi 5 and CM4 have different bootloader, device tree, kernel and USB
controller configuration. The package does not modify those components.
**No board performance or real vehicle compatibility is asserted.**

## Download a published package

Download the `.deb` and `SHA256SUMS` from [GitHub Releases](https://github.com/lmxx1234567/xiaomiauto_usb/releases).
For example, release [v0.1.0-bench11.2](https://github.com/lmxx1234567/xiaomiauto_usb/releases/tag/v0.1.0-bench11.2)
uses the filename `xiaomiauto-usb_0.1.0-bench11.2_all.deb`.
Place both downloads in the same directory and verify the package:

```sh
DEB=xiaomiauto-usb_0.1.0-bench11.2_all.deb
awk -v file="$DEB" '$2 == file' SHA256SUMS | sha256sum -c -
```

For the Bench12 prerelease, after it has been published, set
`DEB=xiaomiauto-usb_0.1.0-bench12_all.deb` and verify its downloaded checksum
in the same way; `dpkg-deb -f "$DEB" Version` should report
`0.1.0~bench12`. See [Bench12 test instructions](bench12.md) for unchanged
defaults, opt-in negotiation and bench boundaries. Do not use an unpublished
candidate filename or upgrade a running baseline. The published filename
differs from the local development build convention below.

### Try the software without installing it

On a Linux host with `dpkg-deb`, Python 3.11+ and FFmpeg already available,
extract the verified download into a fresh directory and run the synthetic demo:

```sh
WORK=$(mktemp -d)
dpkg-deb -x "./$DEB" "$WORK/fs"
(
  cd "$WORK"
  XIAOMIAUTO_LIB_DIR="$WORK/fs/usr/lib/xiaomiauto-usb" \
    "$WORK/fs/usr/bin/xiaomiauto-usb" demo --out "$WORK/demo"
)
```

The package CI exercises this extracted CLI path and checks nine restored
files, one verified event and zero pending events. It needs no root, USB,
vehicle, NAS or system-wide installation. This is a synthetic software test,
not a physical recording qualification.

## Build and verify on a Linux development host

```sh
python3 scripts/build_deb.py --out dist
python3 scripts/test_deb.py 'dist/xiaomiauto-usb_0.1.0~bench11_all.deb'
sha256sum dist/*.deb
```

The extracted test runs outside the source checkout, checks that the package
has no maintainer activation scripts, runs the entire unit suite, and runs
the multi-view real synthetic MP4 demo through the packaged CLI. It does not
install system-wide packages or use root, USB, a NAS account or a vehicle.

## Install on a dedicated board test OS (future operator step)

Use a spare boot SD/eMMC setup, retain the original boot image and recording
drive. Do not repurpose production systems. Run the download and verification
step above first, with `DEB` set in the current shell to the downloaded
filename. For a verified local build, set
`DEB=dist/xiaomiauto-usb_0.1.0~bench11_all.deb` instead.

```sh
sudo apt install "./$DEB"
xiaomiauto-usb selftest -v
xiaomiauto-usb demo --out "$HOME/xiaomiauto-bench-demo"
xiaomiauto-usb scale-test
xiaomiauto-usb scenario-parity
xiaomiauto-usb signal-replay
```

The install contains source, examples, tests, the candidate profile, documents
and two opt-in systemd unit templates. No post-install scripts, no autostart,
and no modifications of USB settings. `apt` resolves standard Python, FFmpeg
and OpenSSH dependencies. Real USB tests additionally require
`exfatprogs`, `usbutils`, `fio` and potentially `btrfs-progs`; those are
optional because the unprivileged software bench does not require them.

For a continuous software-only worker, select a dedicated **existing
unprivileged** local account, create its private queue/inbox/receiver
directories, and use the corresponding example in
`/usr/share/doc/xiaomiauto-usb/`. Copy the edited bench template to
`/etc/xiaomiauto-usb/ACCOUNT-bench.env` and configure trusted providers first.
The service runs as ACCOUNT; the service files do not create accounts or
start themselves. Only on a disposable bench may the operator start:

```sh
sudo systemctl start xiaomiauto-usb-bench@ACCOUNT.service
systemctl status xiaomiauto-usb-bench@ACCOUNT.service
sudo systemctl stop xiaomiauto-usb-bench@ACCOUNT.service
```

Do not enable startup until the snapshot and signal providers are available.
Unknown or stale signals fail closed. The parallel SSH service template is
for an isolated private receiver test only, after restricted account, pinned
server and dedicated key setup are verified, never a public-facing service.

Remove the software itself using `sudo apt remove xiaomiauto-usb`. Queue,
receiver, operator configuration and credentials are intentionally not
deleted by the package. Retain or separately remove only verified disposable
test data. Physical USB/boot changes, if made later, have separate rollback.

## Disposable USB and snapshot preparation

These commands are for a later **isolated bench test only**, not an installed
car. They do not run on the vehicle or target a real recording volume.

- Legacy Pi 5 peripheral experiment (not the new host bench): on a separate test OS, use the manufacturer's DWC2 peripheral overlay
  `dtoverlay=dwc2,dr_mode=peripheral` in the appropriate boot config. Transfer
  power safely using a verified bench arrangement; do not assume power from
  the host. USB2 functionality only, not USB-001/002/003 qualification.
- CM4: select the carrier's verified Type-C device role/UDC. Do not blindly use
  Pi's device tree on Radxa. Actual SuperSpeed, role and power remain measured.
- Install the optional utilities if doing the physical tests:
  `sudo apt install exfatprogs usbutils fio btrfs-progs`. Do not format any
  physical disk or existing image. The image creation command refuses an
  existing file, symlink, or raw device.

```sh
mkdir -p "$HOME/xiaomiauto-disposable"
xiaomiauto-usb usb-prepare "$HOME/xiaomiauto-disposable/disposable.img" --size-mib 2048
ls /sys/class/udc
# Replace UDC with the one verified free on this specific board.
xiaomiauto-usb usb-plan "$HOME/xiaomiauto-disposable/disposable.img" UDC > setup.sh
sh -n setup.sh
# Inspect setup.sh and execute it manually on the designated disposable bench.
# After host safely ejects and recording is stopped:
xiaomiauto-usb usb-plan "$HOME/xiaomiauto-disposable/disposable.img" UDC --teardown-after-host-eject > teardown.sh
sh -n teardown.sh
```

Both setup and teardown plans require operator review. Do not mount the active
exported backing image on the device. The setup keeps host FUA requests
enabled and refuses to intentionally displace an occupied UDC.

The existing bench default presents a removable logical medium. For an
explicit **disposable** internal-SSD compatibility experiment, add
`--fixed-media` to both setup and teardown plan generation. This sets
`removable=0` but leaves FUA enabled and all bench identity guards intact.
A fixed logical medium is still physically unplug-able; host flush,
unmount/release and independent offline image verification are required
before teardown. Do not assume it prevents host OS device removal or
changes authorization, and do not change the descriptor on a live gadget.
See [Linux mass-storage gadget documentation](https://docs.kernel.org/usb/mass-storage.html).
The virtual guest compares both modes; real host/vehicle compatibility is
a separate acceptance gate, not a fix for an OS-level mount refusal.

The unprivileged fixture provider publishes an already closed synthetic
directory into an atomic READY snapshot inbox:

```sh
mkdir -p INBOX
xiaomiauto-usb fixture-snapshot CLOSED_TEST_FIXTURE INBOX 00000000000000000001
```

For a separate **disposable Btrfs subvolume** containing a newly prepared
`disposable.img`, the storage-plan generator creates a read-only COW
snapshot, checks the isolated exFAT image without repair, mounts only the
copy read-only, and publishes a sequence with READY after the checks. It
does not execute privileged commands:

```sh
xiaomiauto-usb storage-plan snapshot DISPOSABLE_SUBVOLUME/disposable.img INBOX 00000000000000000001 > snapshot.sh
sh -n snapshot.sh
xiaomiauto-usb storage-plan release INBOX 00000000000000000001 --consumed-sequence 00000000000000000001 --confirm-disposable > release.sh
sh -n release.sh
```

A consumed sequence is not proof of archival. Release only a disposable or
verified no-longer-needed isolated view. If the COW store is exhausted or
the isolated image is inconsistent, do not expose READY. The privileged CI storage job exercises Btrfs/loop read-only publication and
release using a new disposable regular-file filesystem on an ephemeral
runner, including subsequent source overwrite and rejection of an invalid
isolated image. Inspect the job result; the presence of the job is not itself
a pass. Concurrent host writes, actual board power/USB and full COW reserve
qualification still require physical testing. No physical T02/T04/T06 pass
is asserted.

### Recover a detached isolated view

A persisted READY directory is not evidence that its exFAT loop mount survived
a reboot. The daemon defaults to `--snapshot-kind loop`; it verifies the exact
live read-only mount and its snapshot backing file, holds an open directory
descriptor during processing, and does not acknowledge an unverified sequence.
If `snapshot_mount_unavailable` is reported, stop the worker if needed and review
this plan on the disposable bench:

```sh
xiaomiauto-usb storage-plan remount INBOX 00000000000000000001 > remount.sh
sh -n remount.sh
# Review, then run on the dedicated disposable bench.
```

Remount verifies the read-only Btrfs snapshot, runs exFAT check without repair,
and mounts only the isolated image. An already mounted wrong view fails without
unmounting it. Directory-only synthetic fixtures require
`--snapshot-kind fixture` and the FIXTURE marker written by the fixture provider.
Do not switch a physical snapshot to fixture mode to bypass a hold. A restored
mount is not evidence of live USB capture or power-off durability.

## Pi 5 vehicle-side synthetic host

A Pi 5 or another calibrated USB3 host can run the vehicle writer; CM4 + IO Board is the device under test. Its earlier USB-C DWC2 device experiment does not qualify or replace this host path, and does not require reconfiguring the boot to use the separate RP1 host ports. Start with [Synthetic USB host bench](pi5-host-bench-zh.md).

`xiaomiauto-usb vehicle-host --source-probe` measures RAM corpus + SHA256 only.
`xiaomiauto-usb vehicle-host-replay --out NEW_DIR` checks synthetic writes, closed and partial multi-camera clips, fixture snapshot/queue, outage and restore; no network changes or physical storage are used. The physical writer requires an empty, verified XIAOMBENCH exFAT gadget and explicit disposable confirmation. Its buffered write submission rates do not replace the direct-I/O benchmark below.

## Host-side file benchmark (T02 tool, not a qualification)

On a Linux reference host, install `fio`, mount only the designated disposable
XIAOMBENCH exFAT gadget, and explicitly consent to a file-only benchmark:

```sh
sudo xiaomiauto-usb host-benchmark --mount /path/to/bench-mount --confirm-disposable \
  --size-mib 32768 --runtime 300 --flush-count 100 --reserve-mib 1024 > host-bench.json
```

The tool checks the exact mount and dedicated USB lab identity/label and reads
negotiated Mbit/s from the USB host sysfs node. It creates one unique regular
test file, never formats or writes raw disks, runs separate direct fio write
and read workloads and 1 MiB buffered write + fsync measurements, then removes
only its own test file. It checks that the write covers the selected working
set before reading; choose a working set beyond relevant RAM/SSD cache while
allowing enough runtime to write it. One-second completion-byte bins are
reconciled with fio's total bytes; the minimum 60-second rolling MB/s uses only
complete windows with one-second steps, and is null if no full window exists.
Flush latency is time spent in fsync after each write, not total write latency.
The test does not qualify recording concurrence, temperature, physical power,
or a cold boot. Avoid testing on the active recorder.

The dedicated hosted runner virtual test uses Linux dummy_hcd, fresh exFAT
regular-file backing storage, actual gadget setup, verified host enumeration
and read/write, safe teardown, and repeat enumeration (setup-to-first-read
timing, not power-on latency). A missing kernel module is explicitly BLOCKED,
never a virtual test pass. Even a simulated 5000 Mbit/s is not physical
SuperSpeed or a performance gate. The shorter file-only CI path exercises
logging/cleanup even when dummy_hcd is unavailable.

References: [Linux gadget configfs](https://docs.kernel.org/usb/gadget_configfs.html),
[Linux dummy_hcd source](https://github.com/torvalds/linux/blob/master/drivers/usb/gadget/udc/dummy_hcd.c),
[fio completion logs](https://fio.readthedocs.io/en/latest/fio_doc.html#log-file-formats).

When the hosted Azure kernel lacks dummy_hcd, the independent QEMU CI job
extracts the Ubuntu generic kernel and required modules from signed distro
packages. If the generic distro kernel also omits dummy_hcd, CI builds only
that driver from the exact matching Ubuntu source and headers for the guest
(not loaded into the runner). It builds a minimal disposable initramfs and boots it with no attached
host disk, host directory or network. It runs the same generated ConfigFS
setup and teardown plans inside the guest. A unique dummy_hcd host disk must
enumerate with the lab USB identity, return a seed probe, accept an independent
write and flush, disappear on teardown, and return the expected SHA-256 on
re-enumeration. Two virtual setup-to-first-read timings are recorded. This
qualifies the software path only if the job actually succeeds; it cannot
establish physical data rates, power-on timing, or vehicle compatibility.

See [storage lifecycle and recovery](storage-recovery.md) for headroom and restart handling.

## Replay exact reference recovery and integrity scenarios

Run `xiaomiauto-usb scenario-parity` on a disposable development host. Each
original JSON step is compared against the reference model and two adapters:
the real SQLite queue with a receiver subprocess, and the same queue with an
ephemeral loopback TCP receiver. Synthetic MP4 only; no vehicle, external
network or production NAS. Every step compares result, cumulative acknowledged
payload bytes, queued and verified events. The report separately records
actual receiver resume offsets and conservative application-level accounting.
The full response in the original recovery sequence is explicitly injected;
the separate small-filesystem test exercises real ENOSPC. A deliberately lost
commit receipt closes the local connection or kills only its isolated child,
then the persisted archive is reconciled on retry. All verified events are
restored into fresh directories and checked against the independent source
hashes. These are software-path results, not hardware power cuts or carrier
traffic measurements.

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

The QEMU guest additionally creates a bounded disposable Btrfs filesystem on
an in-guest RAM-backed regular file, places only the exFAT source image in
a dedicated subvolume and leaves the virtual USB gadget and host filesystem
mounted. It checks a read-only snapshot with `fsck.exfat -n`, mounts only that
copy read-only, and verifies the copied SHA-256 after the host writer modifies
the active original and writes another file. Explicit process handshakes and
unchanged USB identity/UDC checks establish coexistence through snapshot read
and release; they are not throughput, latency, physical USB or 2-hour stress
qualification. A failed consistency check cannot produce a passing result.

### Stable USB identity

The USB product string is `XiaomiAuto USB`; the appliance hostname convention is `xiaomiauto-usb` and the ConfigFS gadget instance is `xiaomiauto_usb`. The disposable lab volume label `XIAOMBENCH`, lab-only VID/PID and `bench-only` serial are separate safeguards, not production identity. Production devices need their own valid authorized identifiers and unique provisioned serials. Upgrade from older bench gadget names only after a verified safe host eject and stopped recording/backup process; use the old version's teardown plan followed by the new plan against the same verified disposable backing image. Never change descriptors while a recording host is active.
