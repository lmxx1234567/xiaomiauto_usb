"""Test an extracted package with no root, no install and no board changes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


def test(artifact):
    artifact=Path(artifact).resolve(strict=True)
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder)
        subprocess.run(["dpkg-deb","-x",str(artifact),str(root/"fs")],check=True)
        subprocess.run(["dpkg-deb","-e",str(artifact),str(root/"control")],check=True)
        assert set(p.name for p in (root/"control").iterdir())=={"control"}
        control=(root/"control/control").read_text()
        assert "Architecture: all" in control and "Depends: python3" in control
        copyright_file=root/"fs/usr/share/doc/xiaomiauto-usb/copyright"
        assert copyright_file.read_bytes()==(Path(__file__).resolve().parents[1]/"LICENSE").read_bytes()
        installed=root/"fs/usr/lib/xiaomiauto-usb"
        assert (installed/"LICENSE").read_bytes()==copyright_file.read_bytes()
        assert (installed/"xiaomiauto_usb/__main__.py").is_file()
        assert not (installed/"mvp").exists()
        executable=root/"fs/usr/bin/xiaomiauto-usb"
        assert executable.stat().st_mode & 0o111
        env=os.environ|{"XIAOMIAUTO_LIB_DIR":str(installed)}
        def command(*args):
            return subprocess.run([str(executable),*args],cwd=root,env=env,check=True,
                                  capture_output=True,text=True)
        command("--help")
        command("daemon","--help")
        command("vehicle-host","--help")
        source=json.loads(command("vehicle-host","--source-probe").stdout)
        assert source["bytes"]==256*1024*1024 and source["MB_s"]>0
        host=json.loads(command("vehicle-host-replay","--out",str(root/"host-replay")).stdout)
        assert host["restored_files"]==15 and host["partial_sentry_events_held"]==1
        assert host["complete_sentry_events"]==3 and host["queue"]["pending"]==0
        tests=command("selftest","-v")
        print(tests.stderr)
        signal_report=json.loads(command("signal-replay").stdout)
        assert signal_report["restored_bytes"]==786432
        assert any(r["mode"]=="throttle" for r in signal_report["rows"])
        reports=[json.loads(line) for line in command("scenario-parity").stdout.splitlines()]
        assert {r["scenario"] for r in reports}=={"recovery.json","integrity.json"}
        assert all(r["reference"]==a["trace"] and len(a["restored"])==1
                   for r in reports for a in r["adapters"].values())
        demo=json.loads(command("demo","--out",str(root/"demo")).stdout)
        assert demo["restored_files"]==9 and demo["queue"]["verified"]==1
        assert demo["queue"]["pending"]==0
        return {"sha256":hashlib.sha256(artifact.read_bytes()).hexdigest(),
                "bytes":artifact.stat().st_size,"restored_files":demo["restored_files"],
                "host_replay_restored_files":host["restored_files"],
                "status":"extracted unprivileged test passed; no ARM board execution"}


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("artifact")
    print(json.dumps(test(p.parse_args().artifact),indent=2))
