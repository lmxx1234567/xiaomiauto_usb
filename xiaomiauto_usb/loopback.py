"""Isolated TCP fault harness, never a LAN/production server."""
import socket
import socketserver
from .receiver import serve, MAX_FRAME

class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        serve(self.server.archive, self.rfile, self.wfile)

class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True
    def __init__(self, archive):
        self.archive = archive
        super().__init__(("127.0.0.1",0),_Handler)

class Transport:
    def __init__(self, port, timeout=10):
        self.sock = socket.create_connection(("127.0.0.1",port),timeout=timeout)
        self.file = self.sock.makefile("rb")
    def request(self, frame):
        import json
        self.sock.sendall(frame)
        response=self.file.readline(MAX_FRAME+1)
        if not response or len(response)>MAX_FRAME or not response.endswith(b"\n"):
            raise EOFError("incomplete TCP response")
        return json.loads(response)
    def close(self):
        self.file.close()
        self.sock.close()
    def __enter__(self):
        return self
    def __exit__(self,*args):
        self.close()
