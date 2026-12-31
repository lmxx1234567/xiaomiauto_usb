# Deployment and releases

The package includes the project's [MIT License](../LICENSE) as `/usr/share/doc/xiaomiauto-usb/copyright`. Keep this notice in redistributed packages and substantial portions of the project. Its dependencies retain their own licenses.

The same architecture-independent Python package targets Pi OS 64-bit and
Debian 12+ Radxa CM4 Linux images with Python 3.11+ and FFmpeg. There are no
bundled binary executables. A board-specific bootable image is deliberately
separate: Pi 5 and CM4 have different bootloader, device tree, kernel and USB
controller configuration. The package does not modify those components.
**Engineering packages. No vehicle-qualified installation or automatic USB deployment is supplied.**

## Download a published package

Download the `.deb` and `SHA256SUMS` from [GitHub Releases](https://github.com/lmxx1234567/xiaomiauto_usb/releases).
For example, release [v0.1.0-bench15](https://github.com/lmxx1234567/xiaomiauto_usb/releases/tag/v0.1.0-bench15) uses the filename `xiaomiauto-usb_0.1.0-bench15_all.deb`.
Place both downloads in the same directory and verify the package:

```sh
DEB=xiaomiauto-usb_0.1.0-bench15_all.deb
awk -v file="$DEB" '$2 == file {print; n++} END {if (n!=1) exit 1}' SHA256SUMS > package.sha256
sha256sum -c package.sha256
```

Use the exact filename and checksum from one published tag. `dpkg-deb -f "$DEB" Version` reports the internal Debian version with `~` separating a prerelease; the downloaded public filename uses a hyphen. Never upgrade a running baseline during a measurement.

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
python3 scripts/build_deb.py --out dist --version '0.1.0~local1'
python3 scripts/test_deb.py 'dist/xiaomiauto-usb_0.1.0~local1_all.deb'
sha256sum 'dist/xiaomiauto-usb_0.1.0~local1_all.deb'
```

The extracted test runs outside the source checkout, checks that the package
has no maintainer activation scripts, runs the entire unit suite, and runs
the multi-view real synthetic MP4 demo through the packaged CLI. It does not
install system-wide packages or use root, USB, a NAS account or a vehicle.

## Install on a dedicated test OS

Use a spare boot SD/eMMC setup, retain the original boot image and recording
drive. Do not repurpose production systems. Run the download and verification
step above first, with `DEB` set in the current shell to the downloaded
filename. For a verified local build, set
`DEB=dist/xiaomiauto-usb_0.1.0~local1_all.deb` instead.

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
qualification still require physical testing. No complete physical T02/T04/T06 pass is asserted. See [storage lifecycle](storage.md) for reserve and interrupted-view recovery.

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



### Stable USB identity

The USB product string is `XiaomiAuto USB`; the appliance hostname convention is `xiaomiauto-usb` and the ConfigFS gadget instance is `xiaomiauto_usb`. The disposable lab volume label `XIAOMBENCH`, lab-only VID/PID and `bench-only` serial are separate safeguards, not production identity. Production devices need their own valid authorized identifiers and unique provisioned serials. Upgrade from older bench gadget names only after a verified safe host eject and stopped recording/backup process; use the old version's teardown plan followed by the new plan against the same verified disposable backing image. Never change descriptors while a recording host is active.

## Published artifacts

Download published artifacts from [GitHub Releases](https://github.com/lmxx1234567/xiaomiauto_usb/releases). Releases are **bench previews**, not firmware or qualified vehicle products. At present each includes:

- `xiaomiauto-usb_<tag without v>_all.deb`: the architecture-independent Pi OS / Debian 12+ package; no automatic service startup. The public filename uses the tag spelling; the package's internal Debian prerelease version still uses `~`. See [installation instructions](#install-on-a-dedicated-test-os).
- `xiaomiauto-usb-cm4-io-v23-<tag>.zip`: five V2.3 enclosure models in STL, STEP and geometry-only 3MF, CAD sources, [BOM](../hardware/enclosure/v23/BOM_CN.md), build logs and MIT license. Existing V2.3 bottom tray requires four 0.6 mm lower shims. No vendor CAD file, G-code, vehicle footage or credentials.
- For releases containing the portable NAS receiver: `xiaomiauto-usb-receiver_<version>_amd64.tar.gz` and `..._arm64.tar.gz` offline Docker images, plus `xiaomiauto-usb-receiver-source-<tag>.zip` containing source, Dockerfile and Compose. See [server setup](../server/README.md).
- `LICENSE` and `SHA256SUMS`: verify the downloaded assets before use.

```sh
sha256sum -c SHA256SUMS
```

## NAS receiver

Use the [receiver deployment guide](../server/README.md) for Docker Compose, offline images, upgrades, pairing and restore on a dedicated data root and private network. The receiver is not a public service.

## Package naming

The product package is `xiaomiauto_usb` and the installed command remains `xiaomiauto-usb`. Use a version tag and release description for maturity; source paths remain stable across versions. Existing custom direct Python module invocations using the former package name should be updated to `python3 -m xiaomiauto_usb` or the installed command. Existing queue databases, manifests and SSH protocol are unchanged. Historical benchmark scripts explicitly target the original package paths at their pinned revisions.

## Maintainer publishing

The [release workflow](../.github/workflows/release.yml) builds from the tagged commit. A version tag, for example `v0.1.0-bench11.2`, maps to Debian version `0.1.0~bench11.2`.

1. Merge changes after review and successful CI.
2. Create and push a new version tag on the reviewed commit:

   ```sh
   git tag v0.1.0-bench11.2
   git push origin v0.1.0-bench11.2
   ```

   Alternatively, change the repository's `release-version.txt` to a new version tag in a reviewed pull request. Merging that file to `main` runs the same release workflow; ordinary pushes do not publish. The workflow creates the corresponding tag at the exact built commit.

   Or use Actions → **Build and publish bench release** → Run workflow on `main`, enter the tag and enable `publish`. Without that checkbox, the workflow only produces test artifacts. Pull requests affecting the release or CAD build also produce test artifacts without publishing.
3. All build jobs (Debian, CAD and NAS receiver on both architectures) must pass; publishing verifies the expected files, generates SHA-256 checksums, creates a prerelease, and checks the published asset names and digests against the local files. A tag already pointing at a different commit or an existing release is rejected; assets are not overwritten. Build-only jobs have read-only permissions.

The CAD workflow uses the versioned V2.3 sources, validates STL manifold topology and dimensions, 3MF units/topology/CRC, and reopens the STEP models. It does not rerun proprietary vendor clearance checks or physical qualification. New generated files have their own hashes and a build environment record; historical reference evidence is marked separately. No bit-identical CAD ZIP reproducibility across toolchain versions is assumed.

Historical preview `v0.1.0-bench11.1`: GitHub renamed `~` to `.` in the public Debian filename after the checksum file was generated. The package content is unchanged, but use `v0.1.0-bench11.2` or later for filenames that match the checksum manifest directly.

Historical release-specific notes: [Bench12 instructions](https://github.com/lmxx1234567/xiaomiauto_usb/blob/9a769f7ff8243ef28800f593938782b3844e491e/docs/bench12.md), and [GitHub Releases](https://github.com/lmxx1234567/xiaomiauto_usb/releases).
