# Debian package (bench preview)

The same architecture-independent Python package targets Pi OS 64-bit and
Debian 12+ Radxa CM4 Linux images with Python 3.11+ and FFmpeg. There are no
bundled binary executables. A board-specific bootable image is deliberately
separate: Pi 5 and CM4 have different bootloader, device tree, kernel and USB
controller configuration. The package does not modify those components.
**No board performance or real vehicle compatibility is asserted.**

## Build and verify on a Linux development host

```sh
python3 scripts/build_deb.py --out dist
python3 scripts/test_deb.py 'dist/xiaomiauto-usb_0.1.0~bench4_all.deb'
sha256sum dist/*.deb
```

The extracted test runs outside the source checkout, checks that the package
has no maintainer activation scripts, runs the entire unit suite, and runs
the multi-view real synthetic MP4 demo through the packaged CLI. It does not
install system-wide packages or use root, USB, a NAS account or a vehicle.

## Install on a dedicated board test OS (future operator step)

Use a spare boot SD/eMMC setup, retain the original boot image and recording
drive. Do not repurpose production systems.

```sh
sudo apt install ./xiaomiauto-usb_0.1.0~bench4_all.deb
xiaomiauto-usb selftest -v
xiaomiauto-usb demo --out "$HOME/xiaomiauto-bench-demo"
xiaomiauto-usb scale-test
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

- Pi 5: on a separate test OS, use the manufacturer's DWC2 peripheral overlay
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
