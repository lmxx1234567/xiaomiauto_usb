import socket
import tempfile
import threading
import unittest
from pathlib import Path

from bench.binary_framing import fixture
from sim.paired_bridge import tunnel
from sim.paired_archive import PairedClient, authenticated_receiver
from sim.paired_transport import Mode, Path as Route, ReceiverModel
from xiaomiauto_usb.manifest import verify
from xiaomiauto_usb.queue import Queue
from xiaomiauto_usb.receiver import Receiver


class TestPairedBridge(unittest.TestCase):
    def test_two_bridges_preserve_archive_and_shutdown(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root)
            view,body=fixture(root,4)
            queue=Queue(root/"queue")
            self.addCleanup(queue.db.close)
            queue.observe(view,"one")
            self.assertEqual(queue.observe(view,"two")["staged"],1)
            path=Route(Mode.SUBNET,b'synthetic-v4',1)
            pair=b'synthetic-pair'
            key=b"fixture".ljust(32,b"0")
            left,right=socket.socketpair()
            errors=[]
            def serve():
                try:
                    with tunnel(right) as app:
                        model=ReceiverModel(pair,key,path.mode,path.destination)
                        authenticated_receiver(app,model,lambda:path,
                            Receiver(root/"nas",large_chunks=True,wide_binary=True),"demo")
                except Exception as exc:
                    errors.append(exc)
            thread=threading.Thread(target=serve,daemon=True)
            thread.start()
            try:
                with tunnel(left) as app:
                    client=PairedClient(app,lambda:path,pair,key)
                    try:
                        self.assertEqual(queue.transfer(client,quota=50_000_000,allow=True,
                            binary_frames=True,large_chunks=True,wide_binary=True),"verified")
                    finally:
                        client.close()
            finally:
                left.close()
                thread.join(timeout=12)
            self.assertFalse(thread.is_alive())
            self.assertFalse(errors)
            Receiver(root/"nas").restore("demo","transfer",root/"restored")
            self.assertEqual(verify(root/"restored"),body)


if __name__=="__main__":
    unittest.main()
