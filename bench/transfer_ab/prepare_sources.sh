#!/bin/sh
# Public source checkout only. Benchmark network traffic itself is loopback-only.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
test ! -e "$here/src" || { echo "src already exists; use a fresh lab directory" >&2; exit 1; }
work=$(mktemp -d "$here/.ab47-prepare.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT HUP INT TERM
git init -q "$work/repo"
git -C "$work/repo" remote add origin https://github.com/lmxx1234567/xiaomiauto_usb.git
mkdir "$work/src"
while read -r phase commit; do
    GIT_TERMINAL_PROMPT=0 git -C "$work/repo" fetch --no-tags --depth 1 origin "$commit"
    test "$(git -C "$work/repo" rev-parse FETCH_HEAD)" = "$commit"
    mkdir "$work/src/$phase"
    # These exact historical commits predate the stable package name.
    git -C "$work/repo" archive FETCH_HEAD mvp sim contracts > "$work/source.tar"
    tar -xf "$work/source.tar" -C "$work/src/$phase"
done <<'EOF'
baseline db12eea024b25cf8c59501986395f3a75e726015
pr48 30638c0228733df6b8e16542fe9946a239991a35
pr49 c288bee59d14238b7be2d5c80afc566db9d1bec2
pr50 cd89b8d96a981d8373111643272a6ca1db472c52
EOF
mv -- "$work/src" "$here/src"
