#!/bin/sh
set -eu
umask 077
# Fail closed if persistent data, identity or authorization is not mounted.
for directory in /data /hostkeys /keys; do
    mountpoint -q "$directory" || { echo "Required volume not mounted: $directory" >&2; exit 1; }
done
test -f /keys/authorized_keys && test -s /keys/authorized_keys
mkdir -p /run/sshd
chmod 0755 /run/sshd
# Public keys are copied to a root-owned runtime file; the supplied mount
# remains read-only and StrictModes does not depend on the host-side UID.
install -m 0644 /keys/authorized_keys /run/sshd/authorized_keys
chown 0:0 /hostkeys
chmod 0700 /hostkeys
private=/hostkeys/ssh_host_ed25519_key
public="$private.pub"
if [ ! -e "$private" ] && [ ! -e "$public" ]; then
    ssh-keygen -q -C "xiaomiauto-usb receiver" -t ed25519 -N '' -f "$private"
fi
# Never regenerate a partially present or different identity.
test -f "$private" && test -f "$public" && test -s "$private" && test -s "$public"
test ! -L "$private" && test ! -L "$public"
chmod 0600 "$private"
test "$(ssh-keygen -y -f "$private" | awk '{print $1, $2}')" = "$(awk '{print $1, $2}' "$public")"
chown 10001:10001 /data
chmod 0700 /data
case "${LARGE_CHUNKS:-0}" in 0|1) ;; *) echo "Invalid LARGE_CHUNKS" >&2; exit 1;; esac
printf '%s\n' "${LARGE_CHUNKS:-0}" > /run/sshd/receiver-mode
chmod 0644 /run/sshd/receiver-mode
/usr/sbin/sshd -t
exec /usr/sbin/sshd -D -e
