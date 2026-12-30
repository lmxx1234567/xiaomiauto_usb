"""Source-read + raw binary frame + pipe sink microbenchmark.

No SSH, SQLite, fsync or queue operations: not an archive-throughput test.
"""
import argparse
import base64
import hashlib
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from xiaomiauto_usb.manifest import hash_file


def trial(command, args, env):
    started = time.monotonic()
    process = subprocess.Popen(command + args, stdout=subprocess.PIPE, env=env)
    digest = hashlib.sha256()
    count = 0
    try:
        with process.stdout as stream:
            for block in iter(lambda: stream.read(1048576), b""):
                digest.update(block)
                count += len(block)
        _, status, usage = os.wait4(process.pid, 0)
        process.returncode = os.waitstatus_to_exitcode(status)
    finally:
        if process.returncode is None:
            process.kill()
            process.wait()
    if process.returncode:
        raise RuntimeError(f"writer failed: {process.returncode}")
    return dict(wall_s=time.monotonic() - started, cpu_s=usage.ru_utime + usage.ru_stime,
                max_rss_kib=usage.ru_maxrss, frame_bytes=count, sha256=digest.hexdigest())


def writers(args, root, target, env):
    commands = {"python": [sys.executable, str(root / "python_writer.py")]}
    versions = {"python": sys.version.split()[0]}
    if args.prebuilt:
        info = json.loads((args.prebuilt / "build-info.json").read_text())
        for name, row in info.items():
            if name not in ("rust", "go", "cpp") or hash_file(args.prebuilt / name) != row["sha256"]:
                raise ValueError("invalid prebuilt identity or digest")
            commands[name] = [str((args.prebuilt / name).resolve())]
            versions[name] = row["compiler"]
        if len(commands) <= 1:
            raise ValueError("prebuilt bundle must contain a native writer")
    else:
        subprocess.run([args.rustc, "-O", str(root / "rust.rs"), "-o", str(target / "rust")], check=True, env=env)
        subprocess.run([args.go, "build", "-o", str(target / "go"), str(root / "go.go")], check=True, env=env)
        subprocess.run([args.cxx, "-O3", "-std=c++17", str(root / "cpp.cpp"), "-o", str(target / "cpp")], check=True, env=env)
        commands.update({name: [str(target / name)] for name in ("rust", "go", "cpp")})
        versions.update(rust=subprocess.check_output([args.rustc, "--version"], text=True, env=env).strip(),
                        go=subprocess.check_output([args.go, "version"], text=True, env=env).strip(),
                        cpp=subprocess.check_output([args.cxx, "--version"], text=True).splitlines()[0])
    return commands, versions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustc")
    parser.add_argument("--go")
    parser.add_argument("--cxx", default="g++")
    parser.add_argument("--prebuilt", type=Path, help="directory with native writers and build-info.json")
    parser.add_argument("--size-mib", type=int, default=128, metavar="8..256")
    parser.add_argument("--repeats", type=int, choices=range(1, 6), default=3)
    parser.add_argument("--tail-bytes", type=int, default=0, metavar="0..4096")
    parser.add_argument("--width", type=int, choices=(1048576, 4194304), default=4194304)
    args = parser.parse_args()
    if not 8 <= args.size_mib <= 256 or not 0 <= args.tail_bytes <= 4096:
        parser.error("fixture size and tail outside bounded ranges")
    if not sys.platform.startswith("linux"):
        parser.error("run the wait4/RSS experiment on Linux")
    if not args.prebuilt and not (args.rustc and args.go):
        parser.error("compiled mode requires --rustc and --go")
    root = Path(__file__).resolve().parent
    env = os.environ.copy()
    repo = root.parents[1]
    if (repo / "xiaomiauto_usb").is_dir():
        env["PYTHONPATH"] = str(repo)
    with tempfile.TemporaryDirectory(prefix="native-frame-") as temp:
        target = Path(temp)
        source = target / "clip.mp4"
        block = hashlib.shake_256(b"isolated native frame fixture").digest(1048576)
        with source.open("wb") as stream:
            for _ in range(args.size_mib):
                stream.write(block)
            stream.write(block[:args.tail_bytes])
        payload = source.stat().st_size
        body = json.dumps(dict(version=1, device="demo", event="native", files=[
            dict(name="clip.mp4", bytes=payload, sha256=hash_file(source))]),
            separators=(",", ":"), sort_keys=True).encode()
        manifest = base64.b64encode(body).decode()
        commands, versions = writers(args, root, target, env)
        variants = [(lang, mode) for lang in commands for mode in ("packed", "segmented")]
        results = {lang + "-" + mode: [] for lang, mode in variants}
        expected = None
        for i in range(args.repeats):
            order = variants[i:] + variants[:i]
            if i % 2:
                order.reverse()
            for lang, mode in order:
                row = trial(commands[lang], [str(source), manifest, str(args.width), mode], env)
                if expected is None:  # first trial is the existing Python encoder
                    expected = row["frame_bytes"], row["sha256"]
                if expected != (row["frame_bytes"], row["sha256"]):
                    raise ValueError(f"binary stream differs from reference: {lang}/{mode}")
                row["payload_MB_s"] = payload / 1e6 / row["wall_s"]
                results[lang + "-" + mode].append(row)
        assert all(len(rows) == args.repeats for rows in results.values())
        median = {name: {metric: statistics.median(row[metric] for row in rows)
                         for metric in ("wall_s", "cpu_s", "max_rss_kib", "payload_MB_s")}
                  for name, rows in results.items()}
        print(json.dumps(dict(scope="isolated file and pipe framing only; no durable archive or SSH",
                             payload_bytes=payload, frame_bytes=expected[0], stream_sha256=expected[1],
                             width=args.width, repeats=args.repeats, versions=versions,
                             median=median, trials=results), indent=2))


if __name__ == "__main__":
    main()
