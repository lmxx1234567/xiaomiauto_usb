"""Synthetic connected-stream bridge for disposable archive tests."""
import contextlib
import socket
import threading


def stop_socket(sock):
    with contextlib.suppress(OSError):
        sock.shutdown(socket.SHUT_RDWR)
    sock.close()


@contextlib.contextmanager
def tunnel(wire):
    """Only synthetic connected socket bytes; bounded failure and shutdown.

    Both application endpoints still use an unnamed AF_UNIX socketpair,
    preserving the existing model's prohibition on direct TCP clients.
    """
    app, proxy = socket.socketpair()
    def pump(src, dst):
        try:
            while block := src.recv(128 * 1024):
                dst.sendall(block)
        except OSError:
            pass
        finally:
            with contextlib.suppress(OSError):
                dst.shutdown(socket.SHUT_WR)
    wire.settimeout(8)
    proxy.settimeout(8)
    threads = [threading.Thread(target=pump, args=(a,b), daemon=True)
               for a,b in ((wire,proxy),(proxy,wire))]
    for t in threads:
        t.start()
    try:
        yield app
    finally:
        for sock in (app,proxy,wire):
            stop_socket(sock)
        for t in threads:
            t.join(timeout=10)
            if t.is_alive():
                raise RuntimeError("synthetic bridge did not stop")
