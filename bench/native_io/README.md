# Native file and binary frame component benchmark

This measurement-only experiment compares Python's existing packed encoder with
an equivalent segmented (prefix/header/payload) writer and the same two write
strategies in Rust, Go and C++. It does **not** use SSH, SQLite, a live queue,
receiver fsync, or receipt publication. It must not be interpreted as verified
archive goodput or vehicle qualification. No production invocation changes.

Requirements: Linux, Python 3, Rust compiler, Go compiler, C++17 compiler;
all native implementations use the standard library and OS calls only. From
repository root:

```sh
python3 -m bench.native_io.runner --rustc "$(command -v rustc)" \
  --go "$(command -v go)" --size-mib 128 --repeats 3 --width 4194304
```

Use `--width 1048576` for the 1 MiB control and `--tail-bytes 17` to test a
partial trailing frame. The fixture is temporary and deterministic. All streams
must match the existing Python packed encoder byte-for-byte (length and SHA-256),
including the binary prefix, JSON fields, offsets and short final chunk. CPU and
maximum RSS are from Linux `wait4` for each writer; process setup/inherited
high-water can inflate RSS of small native writers. Wall speed includes the
common pipe reader and SHA sink. Alternating trial order reduces but does not
eliminate cache, CPU scheduling and thermal effects. No performance threshold
is asserted in CI: only exact stream parity.

For a cross-compiled target with no compilers installed, build with an appropriate
Rust target and Go cross architecture, copy the executables to a fresh directory,
and provide `build-info.json` mapping each executable (`rust`, `go`, `cpp`) to
its compiler description and SHA-256. Only run your own verified builds. Example
for ARM64 Linux with a musl Rust target:

```sh
rustup target add aarch64-unknown-linux-musl
mkdir -p out
rustc -O --target aarch64-unknown-linux-musl -C linker=rust-lld \
  -C link-self-contained=yes bench/native_io/rust.rs -o out/rust
CGO_ENABLED=0 GOOS=linux GOARCH=arm64 go build -trimpath \
  -o out/go bench/native_io/go.go
```

After verifying the build checksums in `build-info.json`, invoke the same runner
with `--prebuilt out` on the target; omitted native languages are not measured.
No production package or service requires a native compiler.

## Reference results

128 MiB, 4 MiB frame width, CM4 ARM64, eight trials per variant in two batches;
all 48 outputs had identical 134,227,423 bytes and SHA-256. Python 3.11.2,
Rust 1.101.0 static musl, Go 1.27.5 static ARM64. See issue #73 for individual
ranges and measurement boundary.

| variant | median MB/s | median writer CPU (s) |
|---|---:|---:|
| Python packed | 207.71 | 0.4278 |
| Python segmented | 277.74 | 0.2721 |
| Rust packed | 254.87 | 0.3135 |
| Rust segmented | 356.44 | 0.1900 |
| Go packed | 287.81 | 0.3225 |
| Go segmented | 379.65 | 0.1599 |

Rust and Go rank differently across batches; no universal language ranking.
The x86_64 C++ comparison is not an ARM64 result. Every component exceeded
actual verified idle LAN archive goodput (24.74 MB/s in #47), which indicates
real request latency/durable I/O remain important. Future native end-to-end
comparison must retain exactly the same frame size, receiver, quota, policy,
SSH pinning and verified receipt, not count protocol changes as language gains.
