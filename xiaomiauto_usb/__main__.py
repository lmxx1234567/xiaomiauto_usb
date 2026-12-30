"""M0 bench-only commands. No automatic vehicle or storage device changes."""
import argparse
import json

from .queue import Queue, local_transport, ssh_transport
from .receiver import Receiver, serve

def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command",required=True)
    s = sub.add_parser("serve")
    s.add_argument("archive")
    s.add_argument("--large-chunks",action="store_true",
                   help="bench opt-in: advertise and accept 1 MiB chunks")
    s = sub.add_parser("observe")
    s.add_argument("queue")
    s.add_argument("view")
    s.add_argument("snapshot")
    s.add_argument("--reserve",type=int,default=0)
    s.add_argument("--candidate-profile",help="experimental MiCam JSON profile; immutable snapshot only")
    s = sub.add_parser("status")
    s.add_argument("queue")
    s = sub.add_parser("transfer")
    s.add_argument("queue")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--local")
    g.add_argument("--ssh")
    s.add_argument("--ssh-port",type=int,default=22)
    s.add_argument("--known-hosts")
    s.add_argument("--identity")
    s.add_argument("--user",default="backup")
    s.add_argument("--allow",action="store_true",help="explicit bench-only policy permit")
    s.add_argument("--quota",type=int,required=True)
    s.add_argument("--overhead",type=int,default=4096)
    s.add_argument("--max-chunks",type=int,default=16)
    s.add_argument("--large-chunks",action="store_true",
                   help="bench opt-in: negotiate 1 MiB chunks, same tick byte budget")
    s.add_argument("--period")
    s = sub.add_parser("restore")
    s.add_argument("archive")
    s.add_argument("device")
    s.add_argument("event")
    s.add_argument("target")
    a = p.parse_args()
    if a.command == "serve":
        serve(a.archive, large_chunks=a.large_chunks)
        return
    if a.command == "restore":
        result = Receiver(a.archive).restore(a.device,a.event,a.target)
    else:
        q = Queue(a.queue)
        if a.command == "observe":
            from .micam import Profile
            profile=Profile.load(a.candidate_profile) if a.candidate_profile else None
            result = q.observe(a.view,a.snapshot,reserve=a.reserve,profile=profile)
        elif a.command == "status":
            result = q.status()
        else:
            if a.ssh and not (a.known_hosts and a.identity):
                p.error("--ssh requires --known-hosts and --identity")
            # Do not even start the transport on a policy hold.
            if not a.allow:
                result = q.transfer(None,quota=a.quota,period=a.period)
            else:
                with (local_transport(a.local,large_chunks=a.large_chunks) if a.local else ssh_transport(a.ssh,a.known_hosts,a.identity,a.user,a.ssh_port)) as t:
                    result = q.transfer(t,quota=a.quota,overhead=a.overhead,period=a.period,
                                        max_chunks=a.max_chunks,allow=True,large_chunks=a.large_chunks)
    print(json.dumps(result,indent=2))

if __name__ == "__main__":
    main()
