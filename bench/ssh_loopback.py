"""Disposable GitHub-hosted CI OpenSSH integration check (loopback only).

Never run on the owner's NAS or board. The runner job installs openssh-server
and creates /run/sshd. All key material is freshly generated in a private
temporary directory and the test server binds only 127.0.0.1.
"""
import base64
import getpass
import json
import os
from pathlib import Path
import shlex
import socket
import subprocess
import sys
import tempfile
import time

from xiaomiauto_usb.queue import Queue, ssh_transport
from bench.binary_framing import compare as compare_framing
from xiaomiauto_usb.manifest import MAX_CHUNK, LARGE_CHUNK, verify
from xiaomiauto_usb.daemon import Inbox, SIGNALS, run as daemon_run
from xiaomiauto_usb.timing import TimingLog
from sim.model import encode, manifest


def key(path):
    subprocess.run(["ssh-keygen","-q","-t","ed25519","-N","","-f",str(path)],check=True)


def run():
    if os.environ.get("GITHUB_ACTIONS")!="true" or not os.environ.get("RUNNER_TEMP") or os.getuid()==0:
        raise RuntimeError("this integration test is restricted to disposable GitHub-hosted CI")
    runner=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    user=getpass.getuser()
    with tempfile.TemporaryDirectory(dir=runner,prefix="usb-ssh-test-") as d:
        root=Path(d)
        host,client,wrong=root/"host",root/"client",root/"wrong"
        for keypath in (host,client,wrong):
            key(keypath)
        auth=root/"authorized_keys"
        auth.write_text("restrict "+(root/"client.pub").read_text())
        auth.chmod(0o600)
        nas=root/"nas"
        wrapper=root/"forced-receiver"
        repo=Path(__file__).resolve().parents[1]
        wrapper.write_text("#!/bin/sh\nset -eu\nexport PYTHONPATH="+shlex.quote(str(repo))+
                           "\nexec "+shlex.quote(sys.executable)+" -P -m xiaomiauto_usb serve "+shlex.quote(str(nas))+"\n")
        wrapper.chmod(0o700)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
        config=root/"sshd_config"
        config.write_text(f"""Port {port}
ListenAddress 127.0.0.1
HostKey {host}
PidFile {root/"sshd.pid"}
AuthorizedKeysFile {auth}
PubkeyAuthentication yes
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
AllowUsers {user}
StrictModes yes
UsePAM yes
PermitTTY no
DisableForwarding yes
PermitUserEnvironment no
ForceCommand {wrapper}
LogLevel ERROR
""")
        known=root/"known_hosts"
        wrong_known=root/"wrong_hosts"
        known.write_text(f"[127.0.0.1]:{port} "+(root/"host.pub").read_text())
        wrong_known.write_text(f"[127.0.0.1]:{port} "+(root/"wrong.pub").read_text())
        subprocess.run(["sudo","-n","/usr/sbin/sshd","-t","-f",str(config)],check=True)
        log=root/"sshd.log"
        with log.open("wb") as err:
            server=subprocess.Popen(["sudo","-n","/usr/sbin/sshd","-D","-e","-f",str(config)],
                                    stdin=subprocess.DEVNULL,stdout=err,stderr=err)
            try:
                for _ in range(50):
                    if server.poll() is not None: raise RuntimeError("isolated sshd failed to start")
                    try:
                        with socket.create_connection(("127.0.0.1",port),0.1): pass
                        break
                    except OSError:
                        time.sleep(0.1)
                else: raise RuntimeError("loopback sshd never listened")
                view=root/"view"
                event=view/"ssh-event";event.mkdir(parents=True)
                clips={"front.mp4":b"x"*400000,"rear.mp4":b"y"*300000}
                for name,data in clips.items(): (event/name).write_bytes(data)
                body=encode(manifest("ssh-event",clips))
                (event/"manifest.json").write_bytes(body)
                queue=Queue(root/"queue")
                queue.observe(view,"one")
                assert queue.observe(view,"two")["staged"]==1
                for kh,identity in ((wrong_known,client),(known,wrong)):
                    with ssh_transport("127.0.0.1",kh,identity,user,port) as t:
                        assert queue.transfer(t,quota=10000000,allow=True)=="transport_error"
                    assert queue.status()["pending"]==1
                # Try a remote shell command with the authorized key: the
                # fixed forced receiver sees EOF and produces no shell output.
                cmd=["ssh","-F","/dev/null","-T","-p",str(port),"-o","BatchMode=yes",
                     "-o","StrictHostKeyChecking=yes","-o","UserKnownHostsFile="+str(known),
                     "-o","GlobalKnownHostsFile=/dev/null","-o","IdentitiesOnly=yes",
                     "-i",str(client),"-l",user,"127.0.0.1","printf UNAUTHORIZED_SHELL"]
                result=subprocess.run(cmd,input=b"",capture_output=True,timeout=10)
                assert result.returncode==0 and b"UNAUTHORIZED_SHELL" not in result.stdout
                with ssh_transport("127.0.0.1",known,client,user,port) as t:
                    assert queue.transfer(t,quota=10000000,allow=True,max_chunks=1)=="partial"
                queue.db.close()
                queue=Queue(root/"queue")
                with ssh_transport("127.0.0.1",known,client,user,port) as t:
                    assert queue.transfer(t,quota=10000000,allow=True)=="verified"
                assert verify(nas/"archive"/"demo"/"ssh-event")==body
                queue.db.close()

                # Real pinned SSH, >2 bounded daemon ticks, one receiver process.
                event=root/"persistent-view"/"persistent-event"
                event.mkdir(parents=True)
                payload=b"z"*(33*MAX_CHUNK)
                (event/"clip.mp4").write_bytes(payload)
                body2=encode(manifest("persistent-event",{"clip.mp4":payload}))
                (event/"manifest.json").write_bytes(body2)
                q=Queue(root/"persistent-queue")
                q.observe(event.parent,"one")
                assert q.observe(event.parent,"two")["staged"]==1
                inbox=root/"empty-inbox"
                inbox.mkdir()
                starts=[]
                legacy_sizes=[]
                def counted_connect(processes,sizes):
                    t=ssh_transport("127.0.0.1",known,client,user,port)
                    processes.append(t.process)
                    request=t.request
                    def record(frame):
                        req=json.loads(frame)
                        if req["op"]=="put":
                            sizes.append(len(base64.b64decode(req["data"])))
                        return request(frame)
                    t.request=record
                    return t
                def connect():
                    return counted_connect(starts,legacy_sizes)
                try:
                    daemon_run(q,Inbox(q,inbox,kind="fixture"),
                               lambda:dict.fromkeys(SIGNALS,True),connect,
                               profile=None,quota=30000000,reserve=0,poll=.01,
                               iterations=4,reuse_ssh=True,large_chunks=True)
                    assert legacy_sizes==[MAX_CHUNK]*33
                    assert len(starts)==1 and starts[0].poll() is not None
                    assert q.status()["pending"]==0 and q.status()["verified"]==1
                    assert verify(nas/"archive"/"demo"/"persistent-event")==body2
                finally:
                    q.db.close()
                # Change only the disposable forced wrapper after the previous
                # SSH process is reaped; next authenticated status advertises
                # the opt-in capability. No production account or configuration.
                wrapper.write_text(wrapper.read_text().rstrip("\n")+" --large-chunks\n")
                event=root/"large-view"/"large-event"
                event.mkdir(parents=True)
                large_payload=b"w"*(5*LARGE_CHUNK+3)
                (event/"clip.mp4").write_bytes(large_payload)
                body3=encode(manifest("large-event",{"clip.mp4":large_payload}))
                (event/"manifest.json").write_bytes(body3)
                q=Queue(root/"large-queue")
                q.observe(event.parent,"one")
                assert q.observe(event.parent,"two")["staged"]==1
                large_starts,large_sizes=[],[]
                timing_path=root/"large-timing.jsonl"
                timing=TimingLog(timing_path)
                try:
                    daemon_run(q,Inbox(q,inbox,kind="fixture"),
                               lambda:dict.fromkeys(SIGNALS,True),
                               lambda:counted_connect(large_starts,large_sizes),
                               profile=None,quota=30000000,reserve=0,poll=.01,
                               iterations=3,reuse_ssh=True,large_chunks=True,timing_log=timing)
                    rows=[json.loads(line) for line in timing_path.read_text().splitlines()]
                    assert len(rows)==3
                    assert sum(r["counters"].get("charged_payload_bytes",0) for r in rows)==len(large_payload)
                    assert sum(r["counters"].get("verified_receipt_payload_bytes",0) for r in rows)==len(large_payload)
                    assert sum(r["phases"].get("request_put",{}).get("count",0) for r in rows)==len(large_sizes)
                    assert "request" not in rows[-1]["phases"]  # idle
                    assert large_sizes==[LARGE_CHUNK]*5+[3]
                    assert len(large_starts)==1 and large_starts[0].poll() is not None
                    assert q.status()["pending"]==0 and q.status()["verified"]==1
                    assert verify(nas/"archive"/"demo"/"large-event")==body3
                finally:
                    timing.close()
                    q.db.close()
                # A/B only the request encoding. ForceCommand, pinned
                # identity, server account, chunk/tick size and durable
                # receiver semantics are identical in both trial arms.
                binary_lab=root/"binary-control"
                binary_lab.mkdir()
                def framing_connect(mode,target):
                    command=("xiaomiauto_usb" if mode=="base64" else "bench.binary_framing")
                    wrapper.write_text("#!/bin/sh\nset -eu\nexport PYTHONPATH="+shlex.quote(str(repo))+
                        "\nexec "+shlex.quote(sys.executable)+" -P -m "+command+" serve "+
                        shlex.quote(str(target))+" --large-chunks"+(" --wide-binary" if mode=="wide" else "")+"\n")
                    return lambda:ssh_transport("127.0.0.1",known,client,user,port,wide_binary=mode=="wide")
                framing=compare_framing(binary_lab,framing_connect,size_mib=32,repeats=3,
                                        transport="pinned OpenSSH loopback")
                wide_lab=root/"wide-control"
                wide_lab.mkdir()
                wide=compare_framing(wide_lab,framing_connect,size_mib=32,repeats=3,
                                     transport="pinned OpenSSH loopback",wide=True)
                assert wide["median"]["wide"]["request_count"]<wide["median"]["binary"]["request_count"]
                wide_auth=root/"wide-auth-nas"
                framing_connect("wide",wide_auth)
                q=Queue(root/"wide-auth-queue")
                q.observe(view,"one")
                assert q.observe(view,"two")["staged"]==1
                try:
                    for kh,identity in ((wrong_known,client),(known,wrong)):
                        with ssh_transport("127.0.0.1",kh,identity,user,port,wide_binary=True) as t:
                            assert q.transfer(t,quota=10000000,allow=True,binary_frames=True,large_chunks=True,wide_binary=True)=="transport_error"
                    assert q.status()["pending"]==1 and not wide_auth.exists()
                    result=subprocess.run(cmd,input=b"",capture_output=True,timeout=10)
                    assert result.returncode==0 and b"UNAUTHORIZED_SHELL" not in result.stdout
                finally:
                    q.db.close()
                # Recheck authentication and forced command on the actual
                # binary receiver entry, not just on its legacy counterpart.
                binary_nas=root/"binary-auth-nas"
                framing_connect("binary",binary_nas)
                q=Queue(root/"binary-auth-queue")
                q.observe(view,"one")
                assert q.observe(view,"two")["staged"]==1
                try:
                    for kh,identity in ((wrong_known,client),(known,wrong)):
                        with ssh_transport("127.0.0.1",kh,identity,user,port) as t:
                            assert q.transfer(t,quota=10000000,allow=True,binary_frames=True)=="transport_error"
                        assert q.status()["pending"]==1
                    assert not binary_nas.exists()
                    result=subprocess.run(cmd,input=b"",capture_output=True,timeout=10)
                    assert result.returncode==0 and b"UNAUTHORIZED_SHELL" not in result.stdout
                finally:
                    q.db.close()
                # Exercise the real explicit daemon CLI against the binary
                # forced receiver with the same pinned identity. No public port.
                signals_path=root/"binary-signals.json"
                signals_path.write_text(json.dumps(dict.fromkeys(SIGNALS,True)|{"observed_at_unix":time.time()}))
                result=subprocess.run([sys.executable,"-P","-m","xiaomiauto_usb.daemon",
                    "--queue",str(root/"binary-auth-queue"),"--inbox",str(inbox),
                    "--snapshot-kind","fixture","--signals",str(signals_path),
                    "--candidate-profile",str(repo/"contracts/examples/micam-candidate-profile.json"),
                    "--quota","10000000","--reserve","0","--poll",".02","--iterations","12",
                    "--ssh","127.0.0.1","--ssh-port",str(port),"--known-hosts",str(known),
                    "--identity",str(client),"--user",user,"--parallel","--large-chunks","--binary-frames"],
                    capture_output=True,text=True,check=True,timeout=30,
                    env=os.environ|{"PYTHONPATH":str(repo)})
                rows=[json.loads(line) for line in result.stdout.splitlines()]
                assert any(row.get("role")=="uploader" and row["transfer"]=="verified" for row in rows)
                q=Queue(root/"binary-auth-queue")
                try:
                    assert q.status()["verified"]==1 and q.status()["pending"]==0
                    assert verify(binary_nas/"archive"/"demo"/"ssh-event")==body
                finally:
                    q.db.close()
                # Actual wide binary daemon CLI and bounded per-tick payload.
                wide_event=root/"wide-daemon-view"/"wide-daemon-event"
                wide_event.mkdir(parents=True)
                wide_payload=b"w"*(8*1024*1024+7)
                (wide_event/"clip.mp4").write_bytes(wide_payload)
                wide_body=encode(manifest("wide-daemon-event",{"clip.mp4":wide_payload}))
                (wide_event/"manifest.json").write_bytes(wide_body)
                wide_queue=root/"wide-daemon-queue"
                q=Queue(wide_queue)
                q.observe(wide_event.parent,"one")
                assert q.observe(wide_event.parent,"two")["staged"]==1
                q.db.close()
                wide_nas=root/"wide-daemon-nas"
                framing_connect("wide",wide_nas)
                signals_path.write_text(json.dumps(dict.fromkeys(SIGNALS,True)|{"observed_at_unix":time.time()}))
                wide_timing=root/"wide-daemon-timing.jsonl"
                result=subprocess.run([sys.executable,"-P","-m","xiaomiauto_usb.daemon",
                    "--queue",str(wide_queue),"--inbox",str(inbox),"--snapshot-kind","fixture",
                    "--signals",str(signals_path),"--candidate-profile",str(repo/"contracts/examples/micam-candidate-profile.json"),
                    "--quota","40000000","--reserve","0","--poll",".02","--iterations","24",
                    "--ssh","127.0.0.1","--ssh-port",str(port),"--known-hosts",str(known),
                    "--identity",str(client),"--user",user,"--parallel","--large-chunks","--binary-frames","--wide-binary",
                    "--timing-log",str(wide_timing)],capture_output=True,text=True,check=True,timeout=30,
                    env=os.environ|{"PYTHONPATH":str(repo)})
                rows=[json.loads(line) for line in result.stdout.splitlines()]
                assert any(row.get("role")=="uploader" and row["transfer"]=="verified" for row in rows)
                ticks=[json.loads(line) for line in wide_timing.read_text().splitlines()]
                ack=[row["counters"]["put_ack_payload_bytes"] for row in ticks if row["counters"].get("put_ack_payload_bytes")]
                assert ack==[4*1024*1024,4*1024*1024,7],ack
                assert sum(row["phases"].get("request_put",{}).get("count",0) for row in ticks)==3
                q=Queue(wide_queue)
                try:
                    assert q.status()["verified"]==1 and q.status()["pending"]==0
                    assert verify(wide_nas/"archive"/"demo"/"wide-daemon-event")==wide_body
                finally:
                    q.db.close()
                # Adjacent-tick STATUS experiment on the same pinned wide
                # receiver. Serial scheduling isolates only the request count.
                status_counts={}
                for mode in ("control","reuse"):
                    qdir=root/("status-"+mode+"-queue")
                    target=root/("status-"+mode+"-nas")
                    q=Queue(qdir)
                    q.observe(wide_event.parent,"one")
                    assert q.observe(wide_event.parent,"two")["staged"]==1
                    q.db.close()
                    framing_connect("wide",target)
                    timing_path=root/("status-"+mode+"-timing.jsonl")
                    signals_path.write_text(json.dumps(dict.fromkeys(SIGNALS,True)|{"observed_at_unix":time.time()}))
                    extra=["--reuse-status"] if mode=="reuse" else []
                    subprocess.run([sys.executable,"-P","-m","xiaomiauto_usb.daemon",
                        "--queue",str(qdir),"--inbox",str(inbox),"--snapshot-kind","fixture",
                        "--signals",str(signals_path),"--candidate-profile",
                        str(repo/"contracts/examples/micam-candidate-profile.json"),
                        "--quota","40000000","--reserve","0","--poll",".02","--iterations","4",
                        "--ssh","127.0.0.1","--ssh-port",str(port),"--known-hosts",str(known),
                        "--identity",str(client),"--user",user,"--large-chunks","--binary-frames",
                        "--wide-binary","--timing-log",str(timing_path),*extra],
                        capture_output=True,text=True,check=True,timeout=30,
                        env=os.environ|{"PYTHONPATH":str(repo)})
                    ticks=[json.loads(line) for line in timing_path.read_text().splitlines()]
                    assert [r["transfer"] for r in ticks]==["partial","partial","verified","idle"]
                    assert [r["counters"].get("put_ack_payload_bytes",0) for r in ticks]==[4*1024*1024,4*1024*1024,7,0]
                    statuses=sum(r["phases"].get("request_status",{}).get("count",0) for r in ticks)
                    reused=sum(r["counters"].get("status_reused",0) for r in ticks)
                    assert (statuses,reused)==((1,2) if mode=="reuse" else (3,0))
                    q=Queue(qdir)
                    try:
                        usage=q.status()["usage"][0]
                        assert q.status()["verified"]==1 and q.status()["pending"]==0
                        assert verify(target/"archive"/"demo"/"wide-daemon-event")==wide_body
                        assert usage["payload_attempted"]==len(wide_payload)
                        assert sum(r["counters"].get("charged_reserved_bytes",0) for r in ticks)==usage["reserved_bytes"]
                        status_counts[mode]={"status_requests":statuses,"reused":reused,
                                             "reserved_bytes":usage["reserved_bytes"]}
                    finally:
                        q.db.close()
                assert status_counts["reuse"]["reserved_bytes"]<status_counts["control"]["reserved_bytes"]
                return {"binary_framing_control":framing,"wide_binary_control":wide,
                        "status_reuse_control":status_counts,
                        "binary_authentication":"wrong pin/key rejected; forced command only",
                        "wide_daemon_acked_tick_bytes":ack,
                        "wrong_host_pin":"rejected","wrong_client_key":"rejected",
                        "arbitrary_shell":"forced receiver only","restored_bytes":700000,
                        "persistent_ssh_sessions":len(starts),"persistent_bytes":len(payload),
                        "legacy_fallback_chunks":len(legacy_sizes),
                        "large_ssh_sessions":len(large_starts),"large_bytes":len(large_payload),
                        "large_chunk_sizes":large_sizes,
                        "scope":"isolated OpenSSH on GitHub-hosted loopback, not production NAS"}
            finally:
                if server.poll() is None:
                    server.terminate()
                    try: server.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        subprocess.run(["sudo","-n","kill","-TERM",str(server.pid)],check=False)
                        server.wait(timeout=10)


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
