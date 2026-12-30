# Paired binary transport design

Status: design, offline authentication/path-invariant model, isolated socketpair archive integration, and separate kernel path experiment for [#60](https://github.com/lmxx1234567/xiaomiauto_usb/issues/60). The current pinned restricted SSH receiver remains the default. No production listener, Tailscale account, node enrollment, real route or production protocol is implemented by this design.

## Connectivity and trust boundary

| Chosen profile | Permitted path | Encryption boundary |
|---|---|---|
| Tailnet node to receiver node | Appliance's configured tailnet transport to the paired receiver node, including authorized relay paths | WireGuard end-to-end, direct or relayed. |
| Tailnet via approved subnet router | Appliance's configured tailnet transport to the explicitly approved receiver-side LAN destination | WireGuard to subnet router; last LAN hop is plaintext and explicitly trusted. |
| Direct LAN | Separately approved trusted LAN profile and paired endpoint | Plaintext inside that intentionally trusted LAN. |
| SSH fallback | Explicit existing SSH profile with pinned host key and restricted receiver | SSH authenticated encryption. |

Never automatically downgrade or fall through from a tailnet profile to the local hotspot's overlapping LAN, a general internet endpoint or an unpaired peer. Source IP alone is not an application identity (subnet router SNAT is default). Source routing, receiving scope and pairing must all pass independently. A user-owned tailnet is optional; no project-hosted control plane/relay, public listener, exit-node advertisement, arbitrary subnet or server administration. Restrict tailnet grants to intended devices and receiver port, not the whole NAS.

Tailscale documentation confirms [direct and relayed connections are WireGuard-encrypted](https://tailscale.com/docs/reference/connection-types) and [subnet routers perform SNAT by default](https://tailscale.com/docs/features/subnet-routers). The trust boundary at the server-side LAN is explicit, not a claim that the final hop is encrypted.

## Local pairing lifecycle

1. Owner configures connectivity using the local setup mechanism. Tailnet enrollment (if chosen) is independent of archive pairing, takes place through the owner's approved account/one-use key, and is never required for direct LAN.
2. Receiver administrator creates one expiring, single-use invitation with a high-entropy random secret and proposed receiver identity, endpoint/profile, authorized device scope and protocol version. Transfer through the owner's local admin interface (e.g. QR or masked input), not a URL query, shell history, logs or a project service. Never send the secret as a bearer on the transport. Use vetted cryptographic primitives and a reviewed transcript/key-derivation design; do not substitute a short PIN for a high-entropy secret.
3. Appliance establishes only the selected path; verify receiver proof first, then prove device possession and receive authenticated authorization before sending any manifest or recording bytes. A pending enrollment cannot access another device's data. On success activate a separate durable per-device pairing generation atomically and retire the invitation. Handle lost activation acknowledgments idempotently, reconcile durable state following a crash; no invitation reuse for a different device. Expiry and revocation invalidate outstanding challenges and sessions. Pair secrets have file permissions restricted to their respective local services, not labels or diagnostic values.
4. Archive role is limited to that device's namespace, operations, offsets, quota and receipts. Authorization is derived from pairing identity, not device identifiers asserted inside a manifest or the source IP. Archive restoration and management have separate authorization. Replacing a receiver/identity or changing profile requires an explicit owner pairing action. Revocation is separate from removing a Tailscale node; both must deny access independently. Keep staged events locally.

For the production protocol choose reviewed HMAC-SHA-256 or an authenticated handshake library, with distinct roles, keys/domain labels, fresh CSPRNG nonces and an unambiguous length-bounded binary transcript. Do not implement a generic new encryption suite. Connection authorization must bind protocol version, device and receiver identity, selected profile/destination and both fresh nonces. Authenticate a server acceptance response before payload. Do not trust a peer's statement that it is on a tailnet.

## Enforcing the selected network

Check both route and actual socket isolation, not just a preflight route lookup. The production Linux adapter must enforce an interface-bound socket or equivalent dedicated namespace/policy with no alternative egress for the approved destination, including IPv4/IPv6 and DNS resolution, and fail if it cannot enforce the path. Restrict the receiver to its tailnet-only listener/namespace or the explicitly approved trusted LAN interface; for subnet routing, configure receiver port access on trusted LAN only. Authenticate pairing on the receiving side as well. No broad listener or device-wide network reconfiguration.

Path withdrawal, identity changes, path-policy generation changes or authentication failures invalidate the connection and any adjacent STATUS cache; retry only with a new verified path/session and complete STATUS reconciliation. An existing socket or an unchanged destination address is not sufficient proof after a route change. Fence actual transport sends using kernel-enforced constraints; a mock path object and a Python check cannot guarantee packets stay off an untrusted route. Verify in isolated network namespaces with conflicting local routes and a fake endpoint, including route changes during connection and write. The owner configures grants and route approvals; the appliance must not modify them automatically.

## Data path

Preserve the currently validated raw binary request framing and durable receiver semantics as the comparison baseline. Prefer versioned authenticated envelopes around exact frames and bound strictly increasing request sequences within the session. Verify each complete frame and the corresponding result including request binding; reject replay, malformed length/version, unknown pair, cross-device access, invalid MAC or stale session before mutating the archive. Compute headers and payload bounds before allocation. Bind the result to exact request bytes and session/sequence; a synthetic authenticated response is NOT a durable receipt. Existing manifest/content SHA, verified receipt, receiver fsync, safe offset reconciliation, conflict detection, staging and queue deletion gates remain mandatory. On lost receipt or connection, reauthenticate/reconcile and verify independently; never infer success from socket ACKs.

Retain durable quota precharge for each actual on-wire operation including frame/envelope overhead. Account for setup and reconnect/control bytes separately from recording payload; retain conservative allowance until measured interface/carrier overhead is known. Compare equivalent wide-frame sizes and tick/scan scheduling with the restricted SSH control, not arbitrary different settings. No performance claim from a mock authentication run; benchmark CPU, RSS, temperature, interface bytes and unique verified receipt throughput under concurrent recording, plus independent restore SHA.

## Offline invariants and integration gates

[sim/paired_transport.py](../sim/paired_transport.py) is a finite, in-memory model with only synthetic keys/nonces and no socket. It uses standard-library HMAC to check a length-delimited, role-separated transcript and simulates successful authorization, sequence and response binding, tamper, revocation and path-generation invalidation. The injected path is an oracle for an independently trusted route-enforcement adapter. It is not a route detector, enrollment implementation, cryptographic specification, storage adapter, or production protocol. Its default placeholder acceptance is never used as an archive receipt; a separate socketpair integration proof uses an authenticated-frame callback to the actual durable receiver. Run `python3 -m unittest tests.test_paired_transport -v`.

Before a real implementation, review enrollment persistence/expiration and lost acknowledgments, independent fresh nonces and key separation, replay handling after restart, challenge/session lifetime and resource caps, authenticated per-device namespace and revocation, parser limits, response correctness and metered control accounting. Test two clients behind one subnet router, pair mismatch, revoked client behind a still-authorized tailnet node, wrong receiver, lost connection/receipt, malformed frame and independent full restore. Verify actual kernel-bound route/listener isolation in disposable networks; include the negative route-overlap test and no payload observed at the fake endpoint. Only compare actual authorized direct/relay paths after isolated gates pass. No real tailnet join or public plaintext listener during planning.

### Kernel path-isolation experiment

The hosted Linux-only `scripts/ci_paired_path.py` fixture uses an entirely new client network namespace containing only loopback and two veth links to separate fresh peer namespaces. Both peers advertise the same documentation-range IPv4 and IPv6 destinations. Metrics deliberately prefer the overlapping route. The control sends a synthetic marker unbound; the comparison explicitly sets and reads back [SO_BINDTODEVICE](https://man7.org/linux/man-pages/man7/socket.7.html), with narrowly interface-bound listeners. It tests an already-established connection and fresh connect after the approved link is disabled, while the overlapping endpoint remains reachable. Acceptance requires both expected approved markers, both pre/post-failure controls per family, no extra accepted connections or markers at the overlapping peer, and no acknowledged marker after path withdrawal. The logged result is intentionally limited to counts, not any network identifiers.

This verifies the kernel mechanism in a disposable topology, not a production Tailscale adapter, real subnet-routing behavior, DNS/IPv6 policy, encrypted transport or archive protocol. It does not implement route discovery, path-generation monitoring, credential provisioning or durable pairing; those remain separate gates. Run only on the dedicated hosted-CI workflow; do not execute on a vehicle or user network.

### Isolated authenticated-stream archive integration

`sim/paired_archive.py` wraps exact existing binary frames in the in-memory pairing model over an unnamed local socketpair. It exposes no TCP listener or CLI, accepts no externally configured endpoint or credential, and uses ephemeral synthetic keys and nonces. The receiver authenticates the complete bounded frame and sequence before parsing and checking its manifest device against the preassigned pairing scope, then calls the existing durable archive receiver. The client verifies the exact response and request binding before passing a result to the unchanged queue. Session state is discarded on disconnect; each test reconnect uses a fresh nonce. No synthetic placeholder can substitute for a verified durable receipt.

The source/packaged test suite exercises an actual synthetic 4 MiB archive and independent restore, foreign manifest, replayed PUT, tampered/trailing/truncated/oversized frame, wrong key, revocation, path-generation change, lost PUT acknowledgment, forged/lost commit receipt and fresh status reconciliation. With a zero queue application quota, no archive request reaches the receiver, although an unmetered synthetic handshake may already have occurred. The opt-in isolated stream meter below additionally charges setup and bounded response traffic before sending. Current queue accounting and default SSH paths are unchanged.

This is not a cryptographic protocol specification or product enrollment implementation. The pair, device and path are preassigned test fixtures; the injected path is not a kernel adapter, and no real wire encryption, effective receiver routing, persistent invitation/revocation, concurrent authorization, denial-of-service resistance or production quota enforcement is established. Keep the kernel route-overlap fixture separate. Review an actual durable pairing store and bounded metered transport before exposing a production listener.

### Durable synthetic stream ceiling

The optional `sim/paired_meter.py` ledger reserves both directions of the complete synthetic protocol before the first handshake message (64 outbound and 96 inbound bytes) and before each request (exact frame plus 44 outbound bytes; bounded response plus 36 inbound bytes). It reserves the whole existing `MAX_FRAME` response limit, not an estimate of a small successful receipt. A FULL-synchronous SQLite immediate transaction serializes all sessions sharing the ledger; denied or failed reservations send nothing, and lost replies, reconnects and process exit do not refund bytes. A lower cap or rollback of the supplied accounting period cannot erase charges. The tests check exact budget boundaries, two concurrent reservations, abrupt process exit, read-only failure, handshake refusal, request refusal, lost-receipt recovery and independent archive restore.

This opt-in fixture enforces a separate conservative synthetic stream ceiling; it is not a replacement for the existing queue budget and their counters must not be added as measured usage. The full response reservation is deliberately pessimistic (no refund, including interrupted sends); optimizing a production bound requires a separately reviewed, enforced response budget. It does not meter TCP/WireGuard/IP headers, unsolicited bytes from a hostile peer, DNS, keepalives or carrier accounting, and does not change the existing default transfer policy. The fixture remains local-only; it is not a production transport or quota design. Production integration must establish one consistent durable budget across actual authorized paths, setup and archive traffic, including policy/period transitions. Run `python3 -m unittest tests.test_paired_meter tests.test_paired_archive -v`.

### Durable synthetic enrollment transitions

`sim/paired_enrollment.py` exercises the durable lifecycle of pre-verified
synthetic identities. An explicit owner-side issuance binds a short-lived
invitation to one device, receiver, approved profile/destination and protocol
version. One SQLite FULL-synchronous immediate transaction retires the
invitation and activates a unique per-device generation; a second connection
cannot activate a competing generation. An exact, freshly verified activation
retry during the validity window returns the same active pair. After expiry
only a freshly verified pair proof can reconcile a lost activation response;
the invitation itself is unusable. Cancellation, expiry, clock rollback or
revocation cannot re-enable a prior generation. An explicit new invitation
after revocation produces a new generation; another device on the same path
receives no access to the original pair.

Tests exercise competing activations, simulated transaction failure between
the insert and retirement, process exit after commit, lost acknowledgment,
expiry/clock rollback, wrong bound identity/profile, independent device scopes,
cancellation, revocation after reopening and stale generation rejection. Run
`python3 -m unittest tests.test_paired_enrollment -v`.

This is a state-transition fixture, not authentic enrollment. Its opaque
identifiers are synthetic public labels, not secrets or bearer credentials;
the caller supplies a verified-proof oracle and trusted time. It does not
implement invitation-secret exchange/storage, cryptographic authentication,
secure key provisioning, trusted-time persistence across real power loss,
rate/resource limits or an atomic fence around actual archive mutations.
Production integration must verify a fresh proof before every modeled
transition, bind receipt and session scopes to the durable generation, and
coordinate revocation with in-flight archive operations. Do not connect this
fixture to a network listener, actual device or tailnet.

### Composed isolated archive/path experiment

The hosted Linux path workflow additionally connects the unchanged synthetic
socketpair archive model through a bounded byte bridge to interface-bound
TCP sockets, solely inside fresh disposable namespaces. The approved and
overlapping peers advertise identical documentation-range destinations. Both
IPv4 and IPv6 transfer a 4 MiB synthetic event with the existing durable
receiver, stream reservation and independently restored manifest/content SHA.
An authenticated receipt request confirms each connection is live before the
selected interface is withdrawn. Concurrent subsequent requests must charge
their bounded stream reservations but receive no response; fresh bound
connections must fail even while the overlapping endpoint remains reachable.
Only the four intentional control connections/markers may reach the overlap.

The bridge is a test harness, not a product transport: it does not perform
actual enrollment, integrate the durable pairing store, infer a trusted path,
or deploy Tailscale. Its app-side endpoints remain unnamed local socketpairs;
the only TCP listeners are in the isolated hosted fixture. The workflow
checks its namespace prerequisites before creating links or listeners. No
real network, vehicle, keys or captures are involved. The packaged bridge
test uses only local socketpairs; it is not a substitute for hosted kernel
qualification.
