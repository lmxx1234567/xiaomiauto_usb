"""Disposable Compose integration: authentication, restart, resume and restore."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time

from sim.model import encode, manifest
from xiaomiauto_usb.manifest import MAX_CHUNK, verify
from xiaomiauto_usb.queue import Queue, ssh_transport

ROOT=Path(__file__).resolve().parents[1]


def call(args, *, env=None, check=True, input=None):
    return subprocess.run(args,cwd=ROOT,env=env,check=check,input=input,
                          capture_output=True,timeout=90)


def exercise(image, work):
    for name in ("data","hostkeys","keys"):
        (work/name).mkdir()
    for name in ("client","wrong","wrong-host"):
        call(["ssh-keygen","-q","-t","ed25519","-N","","-C","synthetic test","-f",str(work/name)])
    auth=work/"keys/authorized_keys"
    auth.write_text("restrict "+(work/"client.pub").read_text())
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    env=os.environ|{"RECEIVER_IMAGE":image,"RECEIVER_BIND_IP":"127.0.0.1",
                    "RECEIVER_PORT":str(port),"DATA_DIR":str(work/"data"),
                    "HOST_KEYS_DIR":str(work/"hostkeys"),
                    "AUTHORIZED_KEYS_DIR":str(work/"keys"),"LARGE_CHUNKS":"1"}
    compose_args=["docker","compose","-p","xiaomi-ci-"+str(os.getpid()),
                  "-f",str(ROOT/"server/compose.yaml")]
    def compose(*args,check=True):
        return call(compose_args+list(args),env=env,check=check)
    def wait_ready():
        for _ in range(60):
            p=compose("exec","-T","receiver","cat","/hostkeys/ssh_host_ed25519_key.pub",check=False)
            if p.returncode==0:
                try:
                    with socket.create_connection(("127.0.0.1",port),.5):
                        return p.stdout.decode().strip()
                except OSError:
                    pass
            time.sleep(.5)
        raise RuntimeError("receiver did not become ready")
    def ssh(identity,known,*remote):
        return call(["ssh","-F","/dev/null","-T","-p",str(port),"-o","BatchMode=yes",
                     "-o","IdentitiesOnly=yes","-o","IdentityAgent=none",
                     "-o","StrictHostKeyChecking=yes","-o","UserKnownHostsFile="+str(known),
                     "-o","GlobalKnownHostsFile=/dev/null","-o","ConnectTimeout=5",
                     "-i",str(identity),"xiaomiarchive@127.0.0.1",*remote],check=False,input=b"")
    known=work/"known_hosts"
    wrong_known=work/"wrong_known_hosts"
    def transfer(queue,**opts):
        with ssh_transport("127.0.0.1",known,work/"client","xiaomiarchive",port) as transport:
            return queue.transfer(transport,quota=100_000_000,allow=True,large_chunks=True,**opts)

    # No implicit persistent storage or public exposure.
    assert call(["docker","run","--rm","--network","none",image],check=False).returncode!=0
    unset=env.copy()
    unset.pop("RECEIVER_BIND_IP")
    assert call(compose_args+["config"],env=unset,check=False).returncode!=0
    # A missing version must fail locally, not fall back to a registry/build.
    missing_image = "xiaomiauto-usb-receiver:absent-ci-" + str(os.getpid())
    assert call(["docker","image","inspect",missing_image],check=False).returncode!=0
    missing_image_env=env|{"RECEIVER_IMAGE":missing_image}
    try:
        assert call(compose_args+["up","-d","--no-build","--pull","never"],
                    env=missing_image_env,check=False).returncode!=0
        assert call(["docker","image","inspect",missing_image],check=False).returncode!=0
        assert not any((work/"data").iterdir())
        assert not any((work/"hostkeys").iterdir())
    finally:
        call(compose_args+["down"],env=missing_image_env,check=False)
    missing=work/"does-not-exist"
    missing_env=env|{"DATA_DIR":str(missing)}
    try:
        assert call(compose_args+["up","-d","--no-build","--pull","never"],env=missing_env,check=False).returncode!=0
        assert not missing.exists()
    finally:
        call(compose_args+["down"],env=missing_env,check=False)

    try:
        compose("up","-d","--no-build","--pull","never")
        public=wait_ready()
        known.write_text(f"[127.0.0.1]:{port} "+public+"\n")
        wrong_known.write_text(f"[127.0.0.1]:{port} "+(work/"wrong-host.pub").read_text())
        assert ssh(work/"wrong",known).returncode!=0
        assert ssh(work/"client",wrong_known).returncode!=0
        forced=ssh(work/"client",known,"printf UNAUTHORIZED")
        assert forced.returncode==0 and b"UNAUTHORIZED" not in forced.stdout
        view=work/"view"
        event=view/"sample"
        event.mkdir(parents=True)
        data={"front.mp4":b"a"*1_100_000,"rear.mp4":b"b"*900_000}
        body=encode(manifest("sample",data))
        for name,blob in data.items():
            (event/name).write_bytes(blob)
        (event/"manifest.json").write_bytes(body)
        q=Queue(work/"queue")
        try:
            q.observe(view,"first")
            assert q.observe(view,"second")["staged"]==1
            assert transfer(q,max_chunks=1)=="partial"
            assert q.status()["usage"][0]["payload_attempted"]==MAX_CHUNK
            # Recreate the container with the exact same persisted mounts.
            compose("down")
            compose("up","-d","--no-build","--pull","never")
            assert wait_ready()==public
            assert transfer(q)=="verified"
            assert q.status()["pending"]==0 and q.status()["verified"]==1
            assert q.status()["usage"][0]["payload_attempted"]==sum(map(len,data.values()))
            assert transfer(q)=="idle"
        finally:
            q.db.close()
        restored=compose("exec","-T","--user","10001:10001","receiver",
                         "env","PYTHONPATH=/opt/xiaomiauto-usb","python3","-P","-m",
                         "xiaomiauto_usb","restore","/data","demo","sample","/data/restore-ci")
        assert json.loads(restored.stdout)==hashlib.sha256(body).hexdigest()
        container=compose("ps","-q","receiver").stdout.decode().strip()
        call(["docker","cp",container+":/data/restore-ci",str(work/"restore")])
        assert verify(work/"restore")==body
        for name,blob in data.items():
            assert hashlib.sha256((work/"restore"/name).read_bytes()).digest()==hashlib.sha256(blob).digest()
        # Revocation requires a container restart, not a new receiver identity.
        auth.write_text("restrict "+(work/"wrong.pub").read_text())
        compose("down")
        compose("up","-d","--no-build","--pull","never")
        assert wait_ready()==public
        assert ssh(work/"client",known).returncode!=0
        assert ssh(work/"wrong",known).returncode==0
        print(json.dumps({"restored_files":len(data),"verified_bytes":sum(map(len,data.values())),
                          "resumed":True,"key_pin_rejected":True,"revocation":True,
                          "missing_volume_rejected":True,"missing_image_rejected":True,
                          "host_identity_preserved":True}))
    finally:
        compose("down",check=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image",required=True)
    args=parser.parse_args()
    work=Path(tempfile.mkdtemp(prefix="xiaomi-container-ci-")).resolve()
    try:
        exercise(args.image,work)
    finally:
        # Only this freshly created synthetic test directory can have been
        # assigned to the service UID by the container.
        call(["docker","run","--rm","--network","none",
              "--mount",f"type=bind,source={work},target=/cleanup",
              "--entrypoint","chown",args.image,"-R",
              f"{os.getuid()}:{os.getgid()}","/cleanup"],check=False)
        shutil.rmtree(work)


if __name__=="__main__":
    main()
