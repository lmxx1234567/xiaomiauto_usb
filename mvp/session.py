"""Single authenticated transport reused only between adjacent transfer ticks."""
import contextlib
import threading
import time


class ReusableSession:
    """An idle timer never interrupts a borrowed transport.

    The caller still checks policy before every request and reconciles STATUS
    on every tick. No offsets, policy decisions or quota state are cached here.
    A request already in progress can finish within its transport timeout.
    """
    def __init__(self, connect, *, max_age=60, max_idle=5, clock=time.monotonic):
        if not 0 < max_idle <= max_age:
            raise ValueError("invalid session limits")
        self.connect = connect
        self.max_age, self.max_idle, self.clock = max_age, max_idle, clock
        self._lock = threading.RLock()
        self._context = self._transport = self._timer = None
        self._opened = self._last = 0
        self._borrowed = False

    def _cancel_timer(self):
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def close(self):
        with self._lock:
            self._cancel_timer()
            context, self._context = self._context, None
            self._transport = None
            if context is not None:
                context.__exit__(None, None, None)

    def _expire(self, timer):
        with self._lock:
            if self._timer is timer and not self._borrowed:
                self.close()

    def _expired(self):
        now = self.clock()
        return now-self._opened >= self.max_age or now-self._last >= self.max_idle

    @contextlib.contextmanager
    def __call__(self):
        with self._lock:
            if self._borrowed:
                raise RuntimeError("concurrent transport borrow")
            self._cancel_timer()
            if self._context is not None and self._expired():
                self.close()
            if self._context is None:
                context = self.connect()
                transport = context.__enter__()
                self._context, self._transport = context, transport
                self._opened = self._last = self.clock()
            self._borrowed = True
        try:
            yield self
        except BaseException:
            self.close()
            raise
        finally:
            with self._lock:
                self._borrowed = False
                if self._context is not None:
                    self._last = self.clock()
                    remaining = self.max_age-(self._last-self._opened)
                    if remaining <= 0:
                        self.close()
                    else:
                        # Covers blocking work before the next borrow as well
                        # as normal idle gaps. Stale timer callbacks are inert.
                        timer = threading.Timer(min(self.max_idle, remaining),
                                                lambda: self._expire(timer))
                        timer.daemon = True
                        self._timer = timer
                        timer.start()

    def request(self, frame):
        with self._lock:
            if not self._borrowed or self._transport is None:
                raise EOFError("no borrowed transport")
            if self._expired():
                self.close()
                raise EOFError("session reuse limit")
            transport = self._transport
        try:
            return transport.request(frame)
        except BaseException:
            self.close()
            raise
        finally:
            self._last = self.clock()
