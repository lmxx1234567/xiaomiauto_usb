"""Single authenticated transport reused only between adjacent transfer ticks."""
import contextlib
import threading
import time


class ReusableSession:
    """An idle timer never interrupts a borrowed transport.

    By default the caller still reconciles STATUS on every tick. An explicit
    experiment may carry one acknowledged checkpoint to the adjacent tick on
    this exact live process. No policy decisions or quota state are cached.
    A request already in progress can finish within its transport timeout.
    """
    def __init__(self, connect, *, max_age=60, max_idle=5, clock=time.monotonic,
                 reuse_status=False):
        if not 0 < max_idle <= max_age:
            raise ValueError("invalid session limits")
        self.connect = connect
        self.max_age, self.max_idle, self.clock = max_age, max_idle, clock
        self._lock = threading.RLock()
        self._context = self._transport = self._timer = None
        self._opened = self._last = 0
        self._borrowed = False
        self.reuse_status = reuse_status is True
        self._checkpoint = None
        self._status_epoch = 0

    def _cancel_timer(self):
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def close(self):
        with self._lock:
            self._cancel_timer()
            context, self._context = self._context, None
            self._transport = None
            self._checkpoint = None
            self._status_epoch += 1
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

    def take_status(self, key):
        """One-use checkpoint, valid only during an adjacent live borrow."""
        with self._lock:
            previous, self._checkpoint = self._checkpoint, None
            if (self.reuse_status and self._borrowed and self._transport is not None
                    and not self._expired() and previous is not None
                    and previous[0] == key):
                return previous[1]
            return None

    def status_epoch(self):
        with self._lock:
            return self._status_epoch

    def invalidate_status(self):
        """Break continuity without interrupting an in-flight request."""
        with self._lock:
            self._checkpoint = None
            self._status_epoch += 1

    def remember_status(self, epoch, key, offsets, chunk_size):
        with self._lock:
            if (self.reuse_status and self._borrowed and self._transport is not None
                    and not self._expired() and epoch == self._status_epoch):
                self._checkpoint = (key, {"state":"pending", "offsets":dict(offsets),
                                          "max_chunk_bytes":chunk_size})

    def request(self, frame):
        with self._lock:
            # Any request after a checkpoint is saved consumes its continuity;
            # only a newly validated partial result can establish another.
            self._checkpoint = None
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
