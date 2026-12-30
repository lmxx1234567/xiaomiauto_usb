"""Hosted Linux-only path isolation experiment; entirely synthetic TCP markers.

Run in a new network namespace with only lo. Each peer is placed in another
new namespace. No production listener, real tailnet, credentials or archive.
"""
import json
import os
import selectors
import socket
import subprocess
import sys
from pathlib import Path

SCRIPT = str(Path(__file__).resolve())
PORT = 27640
PEERS = ((socket.AF_INET, "192.0.2.1"), (socket.AF_INET6, "2001:db8:1::1"))
TRUSTED = "approved0"
OVERLAP = "overlap0"


def ip(*args, pid=None):
    prefix = ["nsenter", f"--net=/proc/{pid}/ns/net", "--"] if pid else []
    return subprocess.check_output([*prefix, "ip", *args], text=True, timeout=5)


def interfaces():
    return {row["ifname"] for row in json.loads(ip("-j", "link", "show"))}


def require_disposable():
    if (os.geteuid() != 0 or os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"
            or interfaces() != {"lo"}):
        raise RuntimeError("Require a fresh hosted-CI network namespace containing only lo")


def bind_device(sock, device):
    encoded = device.encode("ascii")
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, encoded + b"\0")
    if sock.getsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, 16).rstrip(b"\0") != encoded:
        raise RuntimeError("Socket interface binding unavailable")


def peer():
    require_disposable()
    print("READY", flush=True)
    if sys.stdin.readline().strip() != "GO" or interfaces() != {"lo", "peer0"}:
        raise RuntimeError("Unexpected peer link")
    with selectors.DefaultSelector() as sel:
        listeners = []
        connections = {}
        try:
            for family, addr in PEERS:
                sock = socket.socket(family, socket.SOCK_STREAM)
                if family == socket.AF_INET6:
                    sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                bind_device(sock, "peer0")
                sock.bind((addr, PORT))
                sock.listen(8)
                listeners.append(sock)
                sel.register(sock, selectors.EVENT_READ, "listener")
            sel.register(sys.stdin, selectors.EVENT_READ, "control")
            print("LISTENING", flush=True)
            while True:
                for key, _ in sel.select(timeout=5):
                    if key.data == "control":
                        if sys.stdin.readline().strip() != "STOP":
                            raise RuntimeError("Invalid peer control")
                        return
                    if key.data == "listener":
                        conn, _ = key.fileobj.accept()
                        conn.settimeout(1)
                        connections[conn] = b""
                        print("ACCEPT", flush=True)
                        sel.register(conn, selectors.EVENT_READ, "client")
                        continue
                    conn = key.fileobj
                    try:
                        chunk = conn.recv(256)
                    except ConnectionResetError:
                        chunk = b""
                    if not chunk:
                        sel.unregister(conn)
                        conn.close()
                        del connections[conn]
                        continue
                    data = connections[conn] + chunk
                    if len(data) > 256:
                        raise RuntimeError("Oversized synthetic marker")
                    while b"\n" in data:
                        marker, data = data.split(b"\n", 1)
                        print("MARKER " + marker.decode("ascii"), flush=True)
                        conn.sendall(b"ACK " + marker + b"\n")
                    connections[conn] = data
        finally:
            for conn in connections:
                conn.close()
            for sock in listeners:
                sock.close()


def expect_line(proc, expected):
    with selectors.DefaultSelector() as sel:
        sel.register(proc.stdout, selectors.EVENT_READ)
        if not sel.select(timeout=5) or proc.stdout.readline().strip() != expected:
            raise RuntimeError("Peer did not reach " + expected)


def start_peer(device, local4, local6, metric, peers, *, script=SCRIPT, arguments=("--peer",)):
    proc = subprocess.Popen(["unshare", "--net", "--", sys.executable, script, *arguments],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)
    peers.append(proc)
    expect_line(proc, "READY")
    if os.readlink(f"/proc/{proc.pid}/ns/net") == os.readlink("/proc/self/ns/net"):
        raise RuntimeError("Peer namespace is not isolated")
    ip("link", "add", device, "type", "veth", "peer", "name", "peer0")
    ip("link", "set", "peer0", "netns", str(proc.pid))
    ip("link", "set", device, "up")
    ip("addr", "add", local4 + "/32", "dev", device)
    ip("-6", "addr", "add", local6 + "/128", "dev", device, "nodad")
    ip("route", "add", PEERS[0][1] + "/32", "dev", device, "src", local4, "metric", str(metric))
    ip("-6", "route", "add", PEERS[1][1] + "/128", "dev", device, "src", local6, "metric", str(metric))
    ip("link", "set", "lo", "up", pid=proc.pid)
    ip("link", "set", "peer0", "up", pid=proc.pid)
    ip("addr", "add", PEERS[0][1] + "/24", "dev", "peer0", pid=proc.pid)
    ip("-6", "addr", "add", PEERS[1][1] + "/64", "dev", "peer0", "nodad", pid=proc.pid)
    proc.stdin.write("GO\n")
    proc.stdin.flush()
    expect_line(proc, "LISTENING")
    return proc


def connect(family, addr, device=None):
    sock = socket.socket(family, socket.SOCK_STREAM)
    sock.settimeout(2)
    try:
        if device is not None:
            bind_device(sock, device)
        sock.connect((addr, PORT))
        return sock
    except BaseException:
        sock.close()
        raise


def exchange(sock, marker):
    sock.sendall(marker + b"\n")
    expected = b"ACK " + marker + b"\n"
    data = b""
    while len(data) < len(expected):
        chunk = sock.recv(len(expected) - len(data))
        if not chunk:
            raise EOFError("Peer closed before marker acknowledgment")
        data += chunk
    if data != expected:
        raise RuntimeError("Wrong synthetic acknowledgment")


def stop_peer(proc, *, timeout=5):
    proc.stdin.write("STOP\n")
    proc.stdin.flush()
    stdout, stderr = proc.communicate(timeout=timeout)
    if proc.returncode:
        raise RuntimeError("Synthetic peer failed: " + stderr)
    lines = stdout.splitlines()
    return lines.count("ACCEPT"), sorted(line.removeprefix("MARKER ") for line in lines if line.startswith("MARKER "))


def main():
    require_disposable()
    peers = []
    try:
        ip("link", "set", "lo", "up")
        trusted = start_peer(TRUSTED, "192.0.2.2", "2001:db8:1::2", 100, peers)
        overlap = start_peer(OVERLAP, "192.0.2.3", "2001:db8:1::3", 10, peers)
        live = []
        try:
            for family, addr in PEERS:
                version = b"v4" if family == socket.AF_INET else b"v6"
                route = json.loads(ip("-j", "-4" if family == socket.AF_INET else "-6", "route", "get", addr))
                if route[0]["dev"] != OVERLAP:
                    raise RuntimeError("Negative control does not prefer overlapping route")
                with connect(family, addr) as sock:
                    exchange(sock, b"control-" + version)
                sock = connect(family, addr, TRUSTED)
                live.append((sock, family, addr, version))
                exchange(sock, b"approved-" + version)
            # Keep the alternate path alive with the exact same destination;
            # remove the selected interface while established sockets exist.
            ip("link", "set", TRUSTED, "down")
            for sock, family, addr, version in live:
                try:
                    exchange(sock, b"withdrawn-existing-" + version)
                except (OSError, EOFError):
                    pass
                else:
                    raise RuntimeError("Withdrawn-path connection acknowledged marker")
                try:
                    with connect(family, addr, TRUSTED) as new:
                        exchange(new, b"withdrawn-new-" + version)
                except (OSError, EOFError):
                    pass
                else:
                    raise RuntimeError("Withdrawn-path new connection acknowledged marker")
                # Verify overlap still has a reachable endpoint; these are
                # intentional negative controls, not authenticated data.
                with connect(family, addr) as control:
                    exchange(control, b"control-after-" + version)
        finally:
            for sock, *_ in live:
                sock.close()
        trusted_count, trusted_seen = stop_peer(trusted)
        overlap_count, overlap_seen = stop_peer(overlap)
        if trusted_count != 2 or trusted_seen != ["approved-v4", "approved-v6"]:
            raise RuntimeError("Unexpected approved-path markers: " + repr(trusted_seen))
        if overlap_count != 4 or overlap_seen != ["control-after-v4", "control-after-v6", "control-v4", "control-v6"]:
            raise RuntimeError("Overlapping receiver observed unintended marker: " + repr(overlap_seen))
        print("ISOLATED_PAIRED_PATH_PASS families=2 approved=2 overlap_controls=4 unintended_connections=0 unintended_markers=0")
    finally:
        for proc in peers:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.communicate(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.communicate()
        # All links disappear automatically with the disposable namespace.


if __name__ == "__main__":
    if sys.argv[1:] == ["--peer"]:
        peer()
    elif not sys.argv[1:]:
        main()
    else:
        raise SystemExit("Unexpected argument")
