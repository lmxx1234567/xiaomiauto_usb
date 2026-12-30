# Self-hosted NAS receiver

Run the same durable receiver used by the device using Docker Compose on a
Linux NAS or other Linux server. This is a preview; see the release tag for
maturity. The SSH service accepts only the file-transfer protocol and has no
interactive shell, forwarding, password or public-WAN requirement.

## Installation

Use a dedicated Linux filesystem supporting durable file and directory fsync
and atomic rename. Do not use an SMB share as the receiver's staging volume.
Create three **distinct** existing directories on the server: data, host
identity and public authorization. Do not reuse a directory containing other
data. The container assigns the root of its dedicated data directory to service
UID/GID 10001; it does not recursively change existing archives. Preserve this
ownership when migrating. The host identity directory must support root-only
permissions. No Docker socket or privileged mode is required.

From the repository root:

```sh
mkdir -p "$HOME/xiaomiauto-receiver/data" "$HOME/xiaomiauto-receiver/hostkeys" "$HOME/xiaomiauto-receiver/keys"
# Copy the DEVICE'S public key only. Never copy its private key to the NAS.
cp /path/to/device.pub "$HOME/xiaomiauto-receiver/keys/authorized_keys"
export DATA_DIR="$HOME/xiaomiauto-receiver/data"
export HOST_KEYS_DIR="$HOME/xiaomiauto-receiver/hostkeys"
export AUTHORIZED_KEYS_DIR="$HOME/xiaomiauto-receiver/keys"
# Replace this documentation-only address with the server's intended LAN IP.
export RECEIVER_BIND_IP=192.0.2.10
export RECEIVER_PORT=22457
docker compose -f server/compose.yaml config
docker compose -f server/compose.yaml build
docker compose -f server/compose.yaml up -d --no-build
```

The default image uses the immutable official Debian multiarchitecture base
index. The security package repositories are resolved at build time;
`/opt/xiaomiauto-usb/packages.txt` records exact installed versions for
inspection. If a registry is unavailable, use the offline release image
below or a build-scoped proxy; avoid changing the NAS daemon's global
networking.

### Offline installation (no registry pull)

On the [Releases page](https://github.com/lmxx1234567/xiaomiauto_usb/releases),
choose one tag and download the receiver source ZIP, the image archive for
the NAS CPU architecture, and `SHA256SUMS` from that same release. Transfer
these three files to a new directory on the NAS. The image is a saved Docker
image, not a container export: use `docker load`, not `docker import`.
The following example uses Bench14; substitute the chosen tag consistently.

```sh
set -eu
TAG=v0.1.0-bench14
case "$(uname -m)" in
  x86_64) ARCH=amd64 ;;
  aarch64|arm64) ARCH=arm64 ;;
  *) echo "Unsupported CPU architecture" >&2; exit 1 ;;
esac
IMAGE_ARCHIVE="xiaomiauto-usb-receiver_${TAG#v}_${ARCH}.tar.gz"
SOURCE_ZIP="xiaomiauto-usb-receiver-source-${TAG}.zip"
test -f "$IMAGE_ARCHIVE"
test -f "$SOURCE_ZIP"
# Check exactly the two selected payloads before loading/extracting.
awk -v a="$IMAGE_ARCHIVE" -v b="$SOURCE_ZIP" '
  $2==a { print; na++ }
  $2==b { print; nb++ }
  END { if (na!=1 || nb!=1) exit 1 }
' SHA256SUMS > selected.sha256
sha256sum -c selected.sha256
export RECEIVER_IMAGE="xiaomiauto-usb-receiver:$TAG"
if docker image inspect "$RECEIVER_IMAGE" >/dev/null 2>&1; then
  echo "Tag already present; verify the existing image before reusing it" >&2
  exit 1
fi
docker load -i "$IMAGE_ARCHIVE"
test "$(docker image inspect -f '{{.Architecture}}' "$RECEIVER_IMAGE")" = "$ARCH"
mkdir "receiver-$TAG"
unzip -q "$SOURCE_ZIP" -d "receiver-$TAG"
cd "receiver-$TAG"
```

Both architecture archives restore the same version tag; do not append an
architecture suffix to `RECEIVER_IMAGE` or overwrite that tag with a different
build. Use the Compose file in the extracted release source, not an unrelated
checkout. Skip the build command. For a separate preview, choose a unique
project name and unused port. The example creates a new storage root rather
than reusing an existing receiver's identity or data:

```sh
PREVIEW_ROOT="$HOME/xiaomiauto-receiver-preview"
mkdir "$PREVIEW_ROOT"
mkdir "$PREVIEW_ROOT/data" "$PREVIEW_ROOT/hostkeys" "$PREVIEW_ROOT/keys"
# Copy the device's public key only.
cp /path/to/device.pub "$PREVIEW_ROOT/keys/authorized_keys"
export DATA_DIR="$PREVIEW_ROOT/data"
export HOST_KEYS_DIR="$PREVIEW_ROOT/hostkeys"
export AUTHORIZED_KEYS_DIR="$PREVIEW_ROOT/keys"
# Replace this example IP with the intended server LAN IP; choose a free port.
export RECEIVER_BIND_IP=192.0.2.10
export RECEIVER_PORT=22458
docker compose -p xiaomiauto-preview -f server/compose.yaml config
docker compose -p xiaomiauto-preview -f server/compose.yaml up -d --no-build --pull never
docker compose -p xiaomiauto-preview -f server/compose.yaml ps
```

Keep the same `-p` argument for all subsequent Compose operations, including
the pairing and restore commands below. A missing local tag fails instead of
contacting a registry. If an older Compose does not support `--pull never`,
update Compose before using this offline procedure. Do not substitute a
pull or a build on a disconnected NAS.

The listener binds only the explicitly selected interface. Do not bind
all interfaces or expose this receiver publicly; for remote access use the
owner's trusted private network. Port forwarding and general NAS SSH access
are not required. The SSH daemon starts with limited container permissions;
the receiver command executes as UID/GID 10001. Root is used only for
startup, host key setup and SSH authentication/privilege separation.

## Pair the sender

Obtain the receiver public key directly through an authenticated server admin
session; verify it independently before configuring the sender's
`known_hosts`. The key is persisted in the host identity volume.

```sh
docker compose -f server/compose.yaml exec -T receiver cat /hostkeys/ssh_host_ed25519_key.pub
```

Use the dedicated SSH account `xiaomiarchive`, the chosen port and a
known-hosts entry of the form `[SERVER_IP]:PORT ssh-ed25519 PUBLIC_KEY`.
Follow the [software guide](../docs/software.md) for sender configuration.
The receiver defaults to the compatible 256 KiB frame; set `LARGE_CHUNKS=1`
on the receiver and enable the sender option explicitly for negotiated 1 MiB
frames. Mixed versions use the legacy capability fallback.

## Restore, restart and upgrade

The data mount contains `staging/` and `archive/` on one filesystem. A
complete archive is published only after manifest/content SHA verification
and the durable receiver acknowledgement. Back up data and host identity
separately; keep the authorized public-key list under server control. Avoid
copying or deleting live staging files. For a consistent backup or migration
stop the service, snapshot/copy the dedicated data and identity directories,
then restart and verify a restored event. Never regenerate identity to fix
a connection failure.

A local admin can restore a complete event to a **new** destination in the
dedicated data volume using the receiver's CLI:

```sh
docker compose -f server/compose.yaml exec -T --user 10001:10001 receiver \
  env PYTHONPATH=/opt/xiaomiauto-usb python3 -P -m xiaomiauto_usb \
  restore /data DEVICE_ID EVENT_ID /data/restore-example
```

The returned manifest digest is not a substitute for comparing restored
files against an independent source inventory. To upgrade, stop the
service, preserve a backup and host keys, select the new reviewed image tag
and run `up -d --no-build`; the same mounts preserve durable offsets and
identity. For rollback select the prior compatible image. Do not run two
receiver containers against the same data directory.

Revocation: remove a public key from the authorized list and recreate the
receiver with the same volumes; the startup process copies the updated
authorized keys. Existing authenticated sessions terminate on stop.
