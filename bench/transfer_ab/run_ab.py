"""Local-only reproducible restricted SSH benchmark; never target a network/NAS."""
import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import random
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parent
PHASES=["baseline","pr48","pr49","pr50"]
COMMITS={"baseline":"db12eea024b25cf8c59501986395f3a75e726015",
         "pr48":"30638c0228733df6b8e16542fe9946a239991a35",
         "pr49":"c288bee59d14238b7be2d5c80afc566db9d1bec2",
         "pr50":"cd89b8d96a981d8373111643272a6ca1db472c52"}
def key(path):
    subprocess.run(["ssh-keygen","-q","-t","ed25519","-N","","-f",str(path)],check=True)
def ssh_cmd(port,known,identity):
    return ["ssh","-F","/dev/null","-T","-p",str(port),"-o","BatchMode=yes",
            "-o","StrictHostKeyChecking=yes","-o","UserKnownHostsFile="+str(known),
            "-o","GlobalKnownHostsFile=/dev/null","-o","IdentitiesOnly=yes",
            "-o","IdentityAgent=none","-o","ClearAllForwardings=yes",
            "-o","ControlMaster=no","-o","ControlPath=none",
            "-i",str(identity),getpass.getuser()+"@127.0.0.1"]
def prepare_view(root,mib):
    view=root/"view"; event=view/"sample"; event.mkdir(parents=True)
    rng=random.Random(4712); files=[]
    for i in range(4):
        name=f"view{i}.mp4"; h=hashlib.sha256()
        with (event/name).open("wb") as out:
            for _ in range(mib//4):
                data=rng.randbytes(1024*1024)
                out.write(data);h.update(data)
            out.flush();os.fsync(out.fileno())
        files.append({"name":name,"bytes":(mib//4)*1024*1024,"sha256":h.hexdigest()})
    body=json.dumps({"version":1,"device":"demo","event":"sample","files":files},
                    sort_keys=True,separators=(",",":")).encode()
    (event/"manifest.json").write_bytes(body)
    return view,hashlib.sha256(body).hexdigest()
def trial(root,keys,view,phase,bg,negative):
    source=ROOT/"src"/phase
    with tempfile.TemporaryDirectory(dir=root,prefix="trial-") as d:
        t=Path(d); metrics=t/"metrics.jsonl";wrapper=t/"forced.sh"
        cmd=[sys.executable,"-P",str(ROOT/"receiver_driver.py"),str(source),str(t/"nas"),
             str(metrics),"1" if phase=="pr50" else "0"]
        wrapper.write_text("#!/bin/sh\nexec "+shlex.join(cmd)+"\n");wrapper.chmod(0o700)
        with socket.socket() as s:
            s.bind(("127.0.0.1",0));port=s.getsockname()[1]
        known=t/"known";wrong_known=t/"wrong_known"
        known.write_text(f"[127.0.0.1]:{port} "+(keys/"host.pub").read_text())
        wrong_known.write_text(f"[127.0.0.1]:{port} "+(keys/"wrong.pub").read_text())
        config=t/"sshd_config"
        config.write_text(f"""Port {port}
ListenAddress 127.0.0.1
HostKey {keys/"host"}
AuthorizedKeysFile {keys/"authorized_keys"}
PidFile {t/"pid"}
PubkeyAuthentication yes
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitTTY no
DisableForwarding yes
PermitUserEnvironment no
UsePAM no
StrictModes yes
AllowUsers {getpass.getuser()}
ForceCommand {wrapper}
LogLevel ERROR
""")
        subprocess.run(["/usr/sbin/sshd","-t","-f",str(config)],check=True)
        with (t/"sshd.log").open("wb") as log:
            server=subprocess.Popen(["/usr/sbin/sshd","-D","-e","-f",str(config)],stdout=log,stderr=log)
            try:
                for _ in range(60):
                    if server.poll() is not None: raise RuntimeError("isolated sshd failed")
                    try:
                        with socket.create_connection(("127.0.0.1",port),.1): pass
                        break
                    except OSError: time.sleep(.05)
                else: raise RuntimeError("server not listening")
                if negative:
                    for kh,identity in ((wrong_known,keys/"client"),(known,keys/"wrong")):
                        p=subprocess.run(ssh_cmd(port,kh,identity)+["ignored"],input=b"",
                                         capture_output=True,timeout=10)
                        assert p.returncode!=0
                    p=subprocess.run(ssh_cmd(port,known,keys/"client")+["printf UNAUTHORIZED"],
                                     input=b"",capture_output=True,timeout=10)
                    assert p.returncode==0 and b"UNAUTHORIZED" not in p.stdout
                    # Exclude deliberate shell/EOF probe from performance counters.
                    metrics.unlink(missing_ok=True)
                p=subprocess.run([sys.executable,"-P",str(ROOT/"client_driver.py"),str(source),
                                  str(t),str(view),str(known),str(keys/"client"),str(port),
                                  getpass.getuser(),phase,str(bg)],capture_output=True,text=True,
                                 timeout=120)
                if p.returncode:
                    raise RuntimeError(p.stderr[-3000:])
                row=json.loads(p.stdout)
                rows=[json.loads(line) for line in metrics.read_text().splitlines()]
                assert len(rows)==row["ssh_sessions"],(len(rows),row["ssh_sessions"])
                row["receiver"]={key:sum(r[key] for r in rows) for key in rows[0]}
                row["revision"]=COMMITS[phase]
                return row
            finally:
                server.terminate()
                try: server.wait(timeout=5)
                except subprocess.TimeoutExpired: server.kill();server.wait()
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--mib",type=int,default=64)
    p.add_argument("--rounds",type=int,default=3)
    p.add_argument("--background",type=float,default=0)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    assert 8<=a.mib<=256 and a.mib%4==0 and 1<=a.rounds<=5 and 0<=a.background<=50
    assert not a.out.exists(), "output must be new"
    if os.getuid()==0:
        raise RuntimeError("run as unprivileged operator, not root")
    if not all((ROOT/"src"/phase/"mvp").is_dir() for phase in PHASES):
        raise RuntimeError("prepare the four pinned source trees first")
    if shutil.disk_usage(ROOT).free < (4*a.mib+256)*1024*1024:
        raise RuntimeError("insufficient disposable filesystem headroom")
    with tempfile.TemporaryDirectory(dir=ROOT,prefix="ab47-") as d:
        root=Path(d);view,receipt=prepare_view(root,a.mib)
        keys=root/"keys";keys.mkdir(mode=0o700)
        for name in ("host","client","wrong"):key(keys/name)
        auth=keys/"authorized_keys"
        auth.write_text("restrict "+(keys/"client.pub").read_text());auth.chmod(0o600)
        negative=True
        with a.out.open("x") as out:
            for i in range(a.rounds):
                order=[PHASES,PHASES[::-1],PHASES[1:]+PHASES[:1],
                       PHASES[2:]+PHASES[:2],PHASES[3:]+PHASES[:3]][i]
                for phase in order:
                    result=trial(root,keys,view,phase,a.background,negative)
                    assert result["receipt"]==receipt
                    result["round"]=i+1
                    out.write(json.dumps(result,separators=(",",":"))+"\n");out.flush()
                    negative=False
                    print(json.dumps({"round":i+1,"phase":phase,"MB_s":result["unique_MB_s"],
                                      "sessions":result["ssh_sessions"],"puts":result["put_count"],
                                      "receiver_fsync_s":result["receiver"]["file_sync_s"]+result["receiver"]["dir_sync_s"],
                                      "verified":True}),flush=True)
if __name__=="__main__":main()
