"""Offline Wi-Fi portal request-boundary fixture. No HTTP server or D-Bus.

Ingress/session establishment and the normalized request are trusted fixture
inputs, not actual network authorization. No real password is needed.
"""
from dataclasses import dataclass, field
import hmac
import json
import re
import secrets

from sim.wifi_onboarding import Onboarding, Operation, State
from xiaomiauto_usb.manifest import unique_object

MAX_BODY = 1024
BAD_WRITES_PER_SESSION = 8
SECURITY = {"wpa2-personal", "wpa3-personal"}


@dataclass(frozen=True, repr=False)
class Candidate:
    ssid: str
    security: str
    password: str
    hidden: bool


@dataclass(frozen=True, repr=False)
class Request:
    method: str
    path: str
    host: str
    origin: str | None = None
    session: str | None = None
    csrf: str | None = None
    content_type: str | None = None
    body: bytes = b""


@dataclass(frozen=True)
class Decision:
    status: int
    response: bytes
    operation: Operation | None = None
    candidate: Candidate | None = field(default=None, repr=False)

    # Only this sanitized payload is serialized as the portal response.
    # The candidate and operation would be delivered to a restricted helper.
    headers = (("Content-Type", "application/json"), ("Cache-Control", "no-store"),
               ("X-Content-Type-Options", "nosniff"))


def _same(value, expected):
    return (isinstance(value, str) and value.isascii() and len(value) == len(expected)
            and hmac.compare_digest(value, expected))


def _candidate(body):
    if type(body) is not bytes or len(body) > MAX_BODY:
        raise ValueError("invalid candidate length")
    value = json.loads(body.decode("utf-8"), object_pairs_hook=unique_object)
    if not isinstance(value, dict) or set(value) != {"ssid","security","password","hidden"}:
        raise ValueError("invalid candidate schema")
    ssid, security, password, hidden = (value[k] for k in ("ssid","security","password","hidden"))
    if (type(ssid) is not str or not 1 <= len(ssid.encode("utf-8")) <= 32
            or any(ord(c)<32 or ord(c)==127 for c in ssid)
            or type(security) is not str or security not in SECURITY
            or type(password) is not str or type(hidden) is not bool):
        raise ValueError("invalid synthetic network")
    # Deliberately limited fixture policy: UTF-8 printable passphrases with
    # explicit WPA2 raw-PSK branch; actual adapter decides supported security.
    size=len(password.encode("utf-8"))
    if any(ord(c)<32 or ord(c)==127 for c in password):
        raise ValueError("invalid synthetic passphrase")
    if not (8 <= size <= 63 or
            (security=="wpa2-personal" and re.fullmatch(r"[0-9a-fA-F]{64}",password))):
        raise ValueError("unsupported synthetic passphrase")
    return Candidate(ssid,security,password,hidden)


def _reply(status, state, *, operation=None, candidate=None):
    return Decision(status,json.dumps({"state":state},separators=(",",":")).encode(),
                    operation,candidate)


class Portal:
    """One synthetic AP-local session, fenced to a specific model generation."""
    def __init__(self, model: Onboarding, host):
        if type(host) is not str or not re.fullmatch(r"[a-zA-Z0-9.-]+(?::[0-9]{1,5})?",host):
            raise ValueError("invalid synthetic portal host")
        self.model, self.host, self.origin = model, host, "http://"+host
        self._session = self._csrf = None
        self._generation = None
        self._bad_writes = 0

    def _invalidate(self):
        self._session = self._csrf = self._generation = None

    def _current(self):
        if not self.model.portal_open or self._generation != self.model.sequence:
            self._invalidate()
            return False
        return self._session is not None

    def open_verified_session(self):
        """Fixture-only trusted AP-local authentication; no public login API."""
        if not self.model.portal_open or self._current():
            return None
        self._session, self._csrf = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
        self._generation = self.model.sequence
        self._bad_writes = 0
        return self._session,self._csrf

    def handle(self, request: Request, now, *, ingress_proven):
        # Advance expiry independent of incoming authentication. If cleanup
        # is due, return its operation to the local fixture controller.
        operation=self.model.tick(now)
        if not self._current():
            return _reply(410,"closed",operation=operation)
        if (ingress_proven is not True or request.host != self.host
                or not _same(request.session,self._session)):
            return _reply(403,"denied")
        if request.method == "GET" and request.path == "/status":
            if request.body or request.origin not in (None,self.origin):
                return _reply(403,"denied")
            return _reply(200,"ready")
        if request.method != "POST" or request.path != "/candidate":
            return _reply(404,"not-found")
        if self._bad_writes >= BAD_WRITES_PER_SESSION:
            return _reply(429,"rate-limited")
        if request.origin != self.origin or not _same(request.csrf,self._csrf):
            self._bad_writes+=1
            return _reply(403,"denied")
        if request.content_type != "application/json":
            self._bad_writes+=1
            return _reply(415,"invalid")
        try:
            candidate=_candidate(request.body)
        except (ValueError,TypeError,UnicodeError,RecursionError):
            self._bad_writes+=1
            return _reply(400,"invalid")
        operation=self.model.submit(now)
        self._invalidate()
        if not operation or operation.state is not State.CLOSE_AP:
            return _reply(410,"closed",operation=operation)
        return _reply(202,"handoff",operation=operation,candidate=candidate)
