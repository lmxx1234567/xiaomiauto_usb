"""Offline reference model for a single-radio setup transaction.

Operations are synthetic intentions, not NetworkManager calls. No network names,
passwords, interfaces, database, or recording controls enter this model.
"""
from dataclasses import dataclass
from enum import Enum, auto


class State(Enum):
    OFFLINE = auto()
    ONLINE = auto()
    PREPARE_AP = auto()
    PORTAL = auto()
    CLOSE_AP = auto()
    ASSOCIATE = auto()
    DHCP = auto()
    VALIDATE = auto()
    COMMIT = auto()
    RESTORE = auto()
    FAULT = auto()


# Proposed policy, in monotonic seconds. Not measured hardware timings.
WINDOW = 600
MAX_ATTEMPTS = 3
LIMIT = {
    State.PREPARE_AP: 15,
    State.CLOSE_AP: 5,
    State.ASSOCIATE: 45,
    State.DHCP: 30,
    State.VALIDATE: 10,
    State.COMMIT: 5,
    State.RESTORE: 15,
}
NEXT = {
    State.PREPARE_AP: State.PORTAL,
    State.CLOSE_AP: State.ASSOCIATE,
    State.ASSOCIATE: State.DHCP,
    State.DHCP: State.VALIDATE,
    State.VALIDATE: State.COMMIT,
}


@dataclass(frozen=True)
class Operation:
    token: int
    state: State
    deadline: int


@dataclass(frozen=True)
class Restored:
    verified: bool
    online: bool
    candidate_committed: bool = False

    def __post_init__(self):
        if (self.online or self.candidate_committed) and not self.verified:
            raise ValueError("Restore requires a durable verified profile")


class Onboarding:
    """Deterministic, single-flight protocol; time advances only by input."""

    def __init__(self):
        self.state = State.OFFLINE
        self.verified = False
        self.operation = None
        self.window_end = 0
        self.attempts = 0
        self.now = 0
        self.sequence = 0
        self.retry = False

    @property
    def portal_open(self):
        return self.state is State.PORTAL

    @property
    def network_validated(self):
        """Necessary, not sufficient, for upload authorization."""
        return self.state is State.ONLINE

    def _start(self, state):
        self.state = state
        self.sequence += 1
        deadline = self.now + LIMIT[state]
        if state is not State.RESTORE:
            deadline = min(deadline, self.window_end)
        self.operation = Operation(self.sequence, state, deadline)
        return self.operation

    def _idle(self, state):
        self.state = state
        self.operation = None

    def _restore(self, retry=False):
        self.retry = retry
        return self._start(State.RESTORE)

    def tick(self, now):
        if type(now) is not int or now < self.now:
            raise ValueError("Expected nondecreasing monotonic seconds")
        self.now = now
        if self.operation and now >= self.operation.deadline:
            if self.state is State.RESTORE:
                self._idle(State.FAULT)
                return None
            return self._restore(retry=self.state is not State.PREPARE_AP)
        if self.portal_open and now >= self.window_end:
            return self._restore()
        return None

    def begin(self, now):
        """Explicit owner setup request, or one-time factory provisioning."""
        if operation := self.tick(now):
            return operation
        if self.state not in (State.OFFLINE, State.ONLINE):
            return None
        self.window_end = now + WINDOW
        self.attempts = 0
        return self._start(State.PREPARE_AP)

    def submit(self, now):
        """Only an already authenticated, valid portal submission reaches here."""
        if operation := self.tick(now):
            return operation
        if not self.portal_open:
            return None
        self.attempts += 1
        return self._start(State.CLOSE_AP)

    def complete(self, token, success, now, *, restored=None):
        """Accept only the current operation's result; expiry wins races."""
        if operation := self.tick(now):
            return operation
        if not self.operation or token != self.operation.token:
            return None
        state = self.state
        if state is State.RESTORE:
            if not success:
                self._idle(State.FAULT)
            else:
                if not isinstance(restored, Restored):
                    raise ValueError("Successful cleanup needs a reconciled restore result")
                self.verified = restored.verified
                if (self.retry and not restored.candidate_committed
                        and self.attempts < MAX_ATTEMPTS and now < self.window_end):
                    return self._start(State.PREPARE_AP)
                self._idle(State.ONLINE if restored.online else State.OFFLINE)
        elif not success:
            return self._restore(retry=state is not State.PREPARE_AP)
        elif state is State.COMMIT:
            self.verified = True
            self._idle(State.ONLINE)
        elif NEXT[state] is State.PORTAL:
            self._idle(State.PORTAL)
        else:
            return self._start(NEXT[state])
        return None

    def cancel(self, now):
        if operation := self.tick(now):
            self.retry = False
            return operation
        if self.state is State.RESTORE:
            self.retry = False
        elif self.portal_open or self.operation:
            return self._restore()
        return None

    def link_lost(self, now):
        """A hotspot outage is not permission to expose a setup AP."""
        operation = self.tick(now)
        if self.state is State.ONLINE:
            self._idle(State.OFFLINE)
        return operation

    def reconnect(self, now):
        """Attempt a known profile, never reopen the portal."""
        if operation := self.tick(now):
            return operation
        if self.state is State.OFFLINE and self.verified:
            return self._restore()
        return None

    def reboot(self, now, durable_verified):
        """Discard every uncommitted candidate; durable selection is authoritative.

        The adapter must reconcile its atomic profile record before replying.
        Existing tokens remain invalid even if a late result is delivered.
        """
        if type(now) is not int or now < self.now:
            raise ValueError("Expected nondecreasing monotonic seconds")
        self.now = now
        self.verified = durable_verified
        self.window_end = 0
        return self._restore()
