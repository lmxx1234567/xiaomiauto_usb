"""Hosted-only composed proof: kernel path isolation + authenticated archive.

Bridge only the test socketpair wire stream over an interface-bound TCP
connection in disposable namespaces. No production TCP adapter or tailnet.
"""
import base64
import contextlib
import os
from pathlib import Path
import secrets
import selectors
import socket
import sys
import subprocess
import tempfile
import threading

# Invocation uses repository root and the pinned hosted workflow.
from scripts.ci_paired_path import (PEERS, PORT, TRUSTED, OVERLAP, bind_device,
                                    connect, exchange, interfaces, ip, require_disposable,
                                    start_peer, stop_peer)
from bench.binary_framing import fixture
from sim.paired_archive import PairedClient, authenticated_receiver, REQUEST_OVERHEAD, RESPONSE_BOUND
from sim.paired_bridge import tunnel
from sim.paired_meter import StreamMeter
from sim.paired_transport import Mode, Path as Route, ReceiverModel
from xiaomiauto_usb.framing import encode_request
from xiaomiauto_usb.manifest import verify
from xiaomiauto_usb.queue import Queue
from xiaomiauto_usb.receiver import Receiver

SCRIPT = str(Path(__file__).resolve())
PAIR = b"synthetic-pair"
FAMILY = {socket.AF_INET:"v4", socket.AF_INET6:"v6"}


def route(family):
    return Route(Mode.SUBNET, FAMILY[family].encode("ascii"), 1)


def approved_peer(root):
    require_disposable()
    # This key is a disposable fixture, generated locally by the parent.
    key = (root/"fixture-key").read_bytes()
    if len(key) != 32:
        raise RuntimeError("invalid fixture key")
    print("READY", flush=True)
    if sys.stdin.readline().strip() != "GO" or interfaces() != {"lo", "peer0"}:
        raise RuntimeError("Unexpected peer link")
    threads, errors, listeners = [], [], []
    def serve(sock, family):
        try:
            with tunnel(sock) as app:
                path = route(family)
                model = ReceiverModel(PAIR,key,path.mode,path.destination)
                receiver = Receiver(root/FAMILY[family]/"nas",large_chunks=True,wide_binary=True)
                authenticated_receiver(app,model,lambda:path,receiver,"demo")
        except (EOFError,OSError):
            # The controller deliberately withdraws an established path.
            pass
        except Exception as exc:
            errors.append(type(exc).__name__)
    with selectors.DefaultSelector() as sel:
        try:
            for family, addr in PEERS:
                listener = socket.socket(family,socket.SOCK_STREAM)
                if family == socket.AF_INET6:
                    listener.setsockopt(socket.IPPROTO_IPV6,socket.IPV6_V6ONLY,1)
                bind_device(listener,"peer0")
                listener.bind((addr,PORT))
                listener.listen(4)
                listeners.append(listener)
                sel.register(listener,selectors.EVENT_READ,family)
            sel.register(sys.stdin,selectors.EVENT_READ,"control")
            print("LISTENING",flush=True)
            stop = False
            while not stop:
                for event,_ in sel.select(timeout=5):
                    if event.data == "control":
                        if sys.stdin.readline().strip()!="STOP":
                            raise RuntimeError("Invalid peer control")
                        stop=True
                    else:
                        conn,_=event.fileobj.accept()
                        print("ACCEPT",flush=True)
                        thread=threading.Thread(target=serve,args=(conn,event.data),daemon=True)
                        threads.append(thread)
                        thread.start()
            for t in threads:
                t.join(timeout=12)
                if t.is_alive():
                    raise RuntimeError("approved fixture did not stop")
            if errors:
                raise RuntimeError("approved fixture failed: "+repr(errors))
        finally:
            for sock in listeners:
                sock.close()


def main():
    require_disposable()
    peers=[]
    with tempfile.TemporaryDirectory(prefix="paired-archive-path-") as directory:
        root=Path(directory)
        key=secrets.token_bytes(32)
        (root/"fixture-key").write_bytes(key)
        (root/"fixture-key").chmod(0o600)
        try:
            ip("link","set","lo","up")
            trusted=start_peer(TRUSTED,"192.0.2.2","2001:db8:1::2",100,peers,
                               script=SCRIPT,arguments=("--approved",str(root)))
            overlap=start_peer(OVERLAP,"192.0.2.3","2001:db8:1::3",10,peers)
            verified=0
            with contextlib.ExitStack() as stack:
                live=[]
                for family,addr in PEERS:
                    label=FAMILY[family]
                    # Negative control establishes the identical alternate
                    # address is reachable before and after path withdrawal.
                    with connect(family,addr) as control:
                        exchange(control,("control-"+label).encode())
                    source=root/label/"source"
                    view,body=fixture(source,4)
                    queue=Queue(root/label/"queue")
                    stack.callback(queue.db.close)
                    queue.observe(view,"one")
                    assert queue.observe(view,"two")["staged"]==1
                    path=route(family)
                    meter=StreamMeter(root/label/"meter","2020-01",50_000_000)
                    stack.callback(meter.close)
                    app=stack.enter_context(tunnel(connect(family,addr,TRUSTED)))
                    client=PairedClient(app,lambda path=path:path,PAIR,key,meter=meter)
                    stack.callback(client.close)
                    assert queue.transfer(client,quota=50_000_000,allow=True,
                           binary_frames=True,large_chunks=True,wide_binary=True)=="verified"
                    restored=root/label/"restored"
                    Receiver(root/label/"nas").restore("demo","transfer",restored)
                    assert verify(restored)==body
                    assert queue.status()["pending"]==0
                    verified+=4*1048576
                    status=encode_request({"op":"status","manifest":base64.b64encode(body).decode()},
                                          wide_binary=True)
                    live.append((client,family,addr,label,status))
                # Verify both authenticated connections are live immediately
                # before withdrawal, then exercise both concurrently.
                for client,_,_,_,status in live:
                    assert client.request(status)["state"]=="receipt"
                before={label:client.meter.usage() for client,_,_,label,_ in live}
                # The synthetic path oracle deliberately remains unchanged:
                # the kernel is responsible for blocking the alternate route.
                ip("link","set",TRUSTED,"down")
                outcomes=[]
                def withdrawn(client,label,status):
                    # SQLite connection belongs to this worker; it reopens the
                    # same already charged fixture ledger, never a new budget.
                    meter=StreamMeter(root/label/"meter","2020-01",50_000_000)
                    client.meter=meter
                    try:
                        try:
                            client.request(status)
                        except (OSError,EOFError,ValueError):
                            expected=(before[label][0]+len(status)+REQUEST_OVERHEAD,
                                      before[label][1]+RESPONSE_BOUND)
                            outcomes.append(meter.usage()==expected)
                        else:
                            outcomes.append(False)
                    finally:
                        meter.close()
                workers=[threading.Thread(target=withdrawn,args=(client,label,status),daemon=True)
                         for client,_,_,label,status in live]
                for worker in workers:
                    worker.start()
                for worker in workers:
                    worker.join(timeout=10)
                    if worker.is_alive():
                        raise RuntimeError("withdrawn path check did not finish")
                if outcomes!=[True,True]:
                    raise RuntimeError("withdrawn path returned a response or failed to charge")
                for _,family,addr,label,_ in live:
                    try:
                        with connect(family,addr,TRUSTED):
                            raise RuntimeError("fresh bound connection reached a withdrawn path")
                    except OSError:
                        pass
                    with connect(family,addr) as control:
                        exchange(control,("control-after-"+label).encode())
            count,seen=stop_peer(trusted,timeout=20)
            other_count,other_seen=stop_peer(overlap)
            if count!=2 or seen:
                raise RuntimeError("unexpected approved connection/marker count")
            if other_count!=4 or other_seen!=["control-after-v4","control-after-v6","control-v4","control-v6"]:
                raise RuntimeError("unexpected overlap connection/marker count")
            assert verified==8*1048576
            print("ISOLATED_PAIRED_ARCHIVE_PASS families=2 restored_bytes=8388608 "
                  "overlap_controls=4 unintended_connections=0",flush=True)
        finally:
            for proc in peers:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.communicate(timeout=3)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.communicate()


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--approved":
        approved_peer(Path(sys.argv[2]))
    elif len(sys.argv)==1:
        main()
    else:
        raise SystemExit("Unexpected argument")
