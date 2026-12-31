# System design

[Requirements and acceptance](requirements.md) · [Storage lifecycle](storage.md) · [Hardware](hardware.md)

The default prototype implements the USB, isolated snapshot, durable queue and restricted SSH receiver path; actual vehicle behavior and production networking remain unqualified. See the [interface contracts](../contracts/README.md). Protect the vehicle write path even if every network service fails.

## Data source decision

| Observation | Decision |
|---|---|
| Automatically written sentry events can be matched to the vehicle timeline | Prototype a USB mass storage gadget. Compare all segments and camera views. |
| Files appear only after export | Support backup after export and disclose the manual step. |
| Only internal storage or a dedicated card slot is available | Stop the USB deployment and evaluate supported export or download options. |
| Data exists but is not independently playable | Verify original-byte preservation separately from restore and playback through supported software. |
| Power and hotspot availability never overlap | Measure the next wake cycle. If backlog keeps growing, unattended backup is unproven. |

Driving footage alone cannot establish sentry support. Never delete recordings from the active volume or wake a parked vehicle to force a transfer.

## Hardware and USB path

A vehicle manual excerpt recommends a quality USB device of at least 128 GB, stable reads and writes each at or above 150 MB/s, and an operating range of −25 °C to 70 °C for driving recording. Record the model, edition and page before generalizing. The excerpt establishes neither the vehicle's negotiated USB speed nor its recording bitrate.

- Verify SuperSpeed 5 Gbit/s or faster **peripheral** operation in the schematic, device tree, UDC driver and negotiated link. USB 2.0 tops out at 480 Mbit/s before overhead, below the 1.2 Gbit/s payload target. Host-only USB 3 ports cannot qualify a board.
- Prefer separate system media and a high-endurance NVMe SSD with independent PCIe lanes. Budget space for the exposed volume, snapshots and offline events. Check cache exhaustion, write endurance, peak current, inrush, low voltage, cable losses and thermal throttling. Verify component operating ratings and sensor locations.
- Use short data cables, secure mounting, passive cooling and backfeed protection. Do not join independent power supplies directly. Bench supplies and prototypes require separate qualification before vehicle use.
- Boot minimal Linux and configure ConfigFS mass storage before networking. Restrict mount and USB privileges to a dedicated service. Compare host-side reads and writes with a known-good drive. Measure maximum rolling one-second and 60-second aggregate write rates P1 and P60 in decimal MB/s. Include metadata and flushes.
- Bench target for minimum rolling 60-second throughput is read ≥150 and write ≥max(150, 1.5 × P60) MB/s, measured separately. The rolling window and margin are engineering choices. Replay bursts and record P99 and maximum flush latency. A slower vehicle port requires a separate continuity assessment.

## Storage and event boundaries

The vehicle is the sole writer. Never mount the live backing volume on the device. Evaluate a Btrfs snapshot of the backing image mounted through a read-only loop device. A snapshot may contain incomplete writes or stale filesystem metadata. Skip inconsistent views, avoid automated repair and never disconnect a recording host for backup. Fall back to explicit host release if online consistency cannot be proven.

Compare successive views separated by the measured finalization interval. Check completion markers, segment and view membership, content stability and media integrity. Hold unknown layouts for review after firmware updates. Copy confirmed events into independently durable staging before releasing a snapshot. Bound retained blocks because unrelated driving footage also causes churn. Preserve recording space, warn when capture falls behind and report missed events where detectable.

## Connectivity, scheduling and NAS

Use a configured vehicle hotspot as a client. Use the current restricted SSH receiver with a pinned host identity, over a user-approved private tunnel where required. The optional directly paired transport is described below. Do not expose NAS administration, SMB or SSH to the internet. Store secrets outside the repository. Keep the uploader unprivileged and use SQLite for restart reconciliation. Throttle background reads, checksums and uploads on storage latency, thermal pressure or low power. Alert on prolonged backlog without logging filenames or location.

Estimate transferable GB/day as measured end-to-end MB/s × usable connected seconds / 1000. Remove boot and connection time. At 5 MB/s a daily 2 GB requires 400 seconds. Two minutes deliver only 0.6 GB. Measure tunnel overhead, retransmissions and the monthly tethering allowance. Keep a metered budget and queue work across resets. Plan NAS capacity for the retention period plus independent snapshots. Validate restores before declaring a backup usable.

## Optional paired transport

Design reference for [#60](https://github.com/lmxx1234567/xiaomiauto_usb/issues/60). The current restricted SSH receiver remains the default. No production listener, Tailscale enrollment, real route or production paired protocol is delivered.

### Connectivity and trust boundary

| Chosen profile | Permitted path | Encryption boundary |
|---|---|---|
| Tailnet node to receiver node | Appliance's configured tailnet transport to the paired receiver node, including authorized relay paths | WireGuard end-to-end, direct or relayed. |
| Tailnet via approved subnet router | Appliance's configured tailnet transport to the explicitly approved receiver-side LAN destination | WireGuard to subnet router; last LAN hop is plaintext and explicitly trusted. |
| Direct LAN | Separately approved trusted LAN profile and paired endpoint | Plaintext inside that intentionally trusted LAN. |
| SSH fallback | Explicit existing SSH profile with pinned host key and restricted receiver | SSH authenticated encryption. |

Never automatically downgrade or fall through from a tailnet profile to the local hotspot's overlapping LAN, a general internet endpoint or an unpaired peer. Source IP alone is not an application identity (subnet router SNAT is default). Source routing, receiving scope and pairing must all pass independently. A user-owned tailnet is optional; no project-hosted control plane/relay, public listener, exit-node advertisement, arbitrary subnet or server administration. Restrict tailnet grants to intended devices and receiver port, not the whole NAS.

Tailscale documentation confirms [direct and relayed connections are WireGuard-encrypted](https://tailscale.com/docs/reference/connection-types) and [subnet routers perform SNAT by default](https://tailscale.com/docs/features/subnet-routers). The trust boundary at the server-side LAN is explicit, not a claim that the final hop is encrypted.

### Local pairing lifecycle

1. Owner configures connectivity using the local setup mechanism. Tailnet enrollment (if chosen) is independent of archive pairing, takes place through the owner's approved account/one-use key, and is never required for direct LAN.
2. Receiver administrator creates one expiring, single-use invitation with a high-entropy random secret and proposed receiver identity, endpoint/profile, authorized device scope and protocol version. Transfer through the owner's local admin interface (e.g. QR or masked input), not a URL query, shell history, logs or a project service. Never send the secret as a bearer on the transport. Use vetted cryptographic primitives and a reviewed transcript/key-derivation design; do not substitute a short PIN for a high-entropy secret.
3. Appliance establishes only the selected path; verify receiver proof first, then prove device possession and receive authenticated authorization before sending any manifest or recording bytes. A pending enrollment cannot access another device's data. On success activate a separate durable per-device pairing generation atomically and retire the invitation. Handle lost activation acknowledgments idempotently, reconcile durable state following a crash; no invitation reuse for a different device. Expiry and revocation invalidate outstanding challenges and sessions. Pair secrets have file permissions restricted to their respective local services, not labels or diagnostic values.
4. Archive role is limited to that device's namespace, operations, offsets, quota and receipts. Authorization is derived from pairing identity, not device identifiers asserted inside a manifest or the source IP. Archive restoration and management have separate authorization. Replacing a receiver/identity or changing profile requires an explicit owner pairing action. Revocation is separate from removing a Tailscale node; both must deny access independently. Keep staged events locally.

For the production protocol choose reviewed HMAC-SHA-256 or an authenticated handshake library, with distinct roles, keys/domain labels, fresh CSPRNG nonces and an unambiguous length-bounded binary transcript. Do not implement a generic new encryption suite. Connection authorization must bind protocol version, device and receiver identity, selected profile/destination and both fresh nonces. Authenticate a server acceptance response before payload. Do not trust a peer's statement that it is on a tailnet.

### Enforcing the selected network

Check both route and actual socket isolation, not just a preflight route lookup. The production Linux adapter must enforce an interface-bound socket or equivalent dedicated namespace/policy with no alternative egress for the approved destination, including IPv4/IPv6 and DNS resolution, and fail if it cannot enforce the path. Restrict the receiver to its tailnet-only listener/namespace or the explicitly approved trusted LAN interface; for subnet routing, configure receiver port access on trusted LAN only. Authenticate pairing on the receiving side as well. No broad listener or device-wide network reconfiguration.

Path withdrawal, identity changes, path-policy generation changes or authentication failures invalidate the connection and any adjacent STATUS cache; retry only with a new verified path/session and complete STATUS reconciliation. An existing socket or an unchanged destination address is not sufficient proof after a route change. Fence actual transport sends using kernel-enforced constraints; a mock path object and a Python check cannot guarantee packets stay off an untrusted route. Verify in isolated network namespaces with conflicting local routes and a fake endpoint, including route changes during connection and write. The owner configures grants and route approvals; the appliance must not modify them automatically.

### Data path

Preserve the currently validated raw binary request framing and durable receiver semantics as the comparison baseline. Prefer versioned authenticated envelopes around exact frames and bound strictly increasing request sequences within the session. Verify each complete frame and the corresponding result including request binding; reject replay, malformed length/version, unknown pair, cross-device access, invalid MAC or stale session before mutating the archive. Compute headers and payload bounds before allocation. Bind the result to exact request bytes and session/sequence; a synthetic authenticated response is NOT a durable receipt. Existing manifest/content SHA, verified receipt, receiver fsync, safe offset reconciliation, conflict detection, staging and queue deletion gates remain mandatory. On lost receipt or connection, reauthenticate/reconcile and verify independently; never infer success from socket ACKs.

Retain durable quota precharge for each actual on-wire operation including frame/envelope overhead. Account for setup and reconnect/control bytes separately from recording payload; retain conservative allowance until measured interface/carrier overhead is known. Compare equivalent wide-frame sizes and tick/scan scheduling with the restricted SSH control, not arbitrary different settings. No performance claim from a mock authentication run; benchmark CPU, RSS, temperature, interface bytes and unique verified receipt throughput under concurrent recording, plus independent restore SHA.

### Verification and remaining work

- The in-memory model (`sim/paired_transport.py`), authenticated socketpair archive bridge (`sim/paired_archive.py`), stream ledger (`sim/paired_meter.py`) and durable enrollment model (`sim/paired_enrollment.py`) exercise authorization, bounded replay, precharge, durable transitions, lost acknowledgments and independently restored archives using synthetic identities only.
- The hosted `scripts/ci_paired_path.py` uses disposable network namespaces with conflicting IPv4/IPv6 routes and interface-bound sockets. It verifies no archive payload reaches the overlapping endpoint after route withdrawal. This is not a real tailnet or cryptographic protocol qualification.
- Actual secret provisioning, expiry/revocation coordinated with in-flight mutations, route monitoring including DNS, unified conservative accounting of control and archive traffic, resource/rate limits and real path isolation remain production integration gates. Compare against the matched SSH baseline using unique verified payload, independent restore, CPU/RSS and interface usage; do not treat authenticated placeholder responses or socket ACKs as receipts.

Run `python3 -m unittest tests.test_paired_transport tests.test_paired_archive tests.test_paired_meter tests.test_paired_enrollment -v`. The former detailed [paired transport reference](https://github.com/lmxx1234567/xiaomiauto_usb/blob/9a769f7ff8243ef28800f593938782b3844e491e/docs/paired-transport.md) documents exact isolated fixture assumptions and limits. Never execute a privileged hosted network fixture on a normal host.

## Local Wi-Fi onboarding

Design and offline fixture for [#46](https://github.com/lmxx1234567/xiaomiauto_usb/issues/46), not an implemented AP or web portal.

### User flow

1. Factory provisioning (once) or an intentional local reconfigure action opens a temporary password-protected setup AP. The packaging or device display presents the unique setup credential and local URL. A failed normal hotspot reconnect must never trigger a setup AP.
2. Connect a phone to the setup AP. Open the local URL even if the phone reports no internet. Select a scanned network (signal, band, security), or enter a hidden SSID manually. Enter a masked password; the UI never displays saved passwords.
3. Submit once. The portal explains that its AP will disappear during station handoff. There is no guarantee the phone can reach the device on the new network. Use a local device status indicator to distinguish candidate testing, success, retry, and offline. On failure, reconnect to the temporary setup AP while its original window remains valid. On success, it closes.
4. Wi-Fi connectivity does not grant archive access. Pair the intended NAS separately through the existing identity, authorization, quota and recording-safety gates.

### Network and privilege boundary

Use the distribution's NetworkManager D-Bus interface rather than constructing shell commands. AP plus station concurrency is optional; the supported baseline is one radio switching sequentially. On the target adapter, enumerate station/AP capability, regulatory channels, bands and security before enabling a proposed profile. Capability bits alone do not establish valid combinations or throughput.

| Component | Responsibility |
|---|---|
| Unprivileged portal | Static local UI, session authorization, scan display, masked input and structured status. No direct network configuration or archive access. |
| Restricted local helper | Only the designated Wi-Fi device, controlled AP profile, scan, temporary station candidate, selected-interface connectivity validation and verified-profile selection. No arbitrary command, file path, D-Bus call or Ethernet configuration from the UI. |
| NetworkManager | Association, DHCP, reconnection and profile storage; per-operation result observed through device and active-connection state. |
| Recorder and uploader | Independent from setup. Recording and durable queue continue; uploads require the normal gates and a verified network, not merely DHCP success. |

AP uses a manually configured private IPv4 subnet chosen to avoid route overlap, with a scoped DHCP service bound to the AP only. No default gateway or external DNS advertisement, no forwarding, no NAT and no access to other device services. Do not use NetworkManager's `ipv4.method=shared` because it enables connection sharing. Do not globally alter forwarding, DNS, firewall or Ethernet. Decide explicit IPv6 disablement on the AP profile or equally strict IPv6 isolation before activation; never silently leave an alternate public listener. Interface-scoped firewall denies non-AP ingress and AP forwarding, including between clients where supported. Bind the portal to the AP address/interface, and enforce both listener binding and ingress rules. Fail closed if isolation, session cleanup or radio capability cannot be established.

Use a unique random per-device setup password, not a product-wide default; explicit local trigger and bounded setup lifetime; one authenticated local session and one active attempt. Prefer an authenticated HTTPS setup path if a usable local trust mechanism exists. The baseline local HTTP option requires the unique private WPA2/WPA3 AP, no open network, local access only, CSRF token, exact Host and Origin checking for writes, non-cacheable credential responses, bounded request size, rate limit and no external assets. It does not provide application-layer TLS; assess that tradeoff before release, particularly for untrusted peers. Reject forwarded or cross-interface traffic and unauthorized requests; no password readback. Use no shell arguments, URLs, access logs, analytics, exported diagnostics or QR uploads for station secrets. Decode a password only locally; keep transient copies short-lived. Persist only a successfully verified network profile with restrictive root-only permissions. The setup credential is independent of the selected Wi-Fi credential.

### Transaction and bounds

The offline model in [sim/wifi_onboarding.py](../sim/wifi_onboarding.py) describes the ordering; it intentionally has no NetworkManager or web code.

| State | Proposed limit | Required result before progressing |
|---|---:|---|
| Prepare AP | 15 s | AP isolation active and device-specific session ready; portal remains closed until verified. |
| Portal | Remaining setup window | Authenticated submission; at most three attempts per window. |
| Close AP | 5 s | Stop serving requests, invalidate session and stop AP before association. |
| Associate | 45 s | Candidate is connected on the selected wireless device. |
| DHCP | 30 s | Valid selected-device address and route. |
| Validate | 10 s | Path test scoped to selected Wi-Fi; no incidental Ethernet success. |
| Commit | 5 s | Verified profile selection durably committed; portal stays closed. |
| Restore | 15 s | Candidate and portal cleaned up, prior durable selection restored/revalidated or known offline. |

The proposed total window is 600 s using a monotonic clock; phase deadlines cannot extend it. The restore phase gets a separate bounded cleanup budget. No automatic AP restart after expiration, cancellation, reboot or exhausted attempt budget. On candidate failure, restore the prior durable profile first and permit another AP session only inside the original authorized window. In single-radio fallback, retain the verified profile persistently even if returning to AP mode temporarily disconnects it. Failed or timed-out restore is an explicit fault, not authorization to upload or reopen the portal. A dedicated service lifecycle/watchdog must independently close the portal, remove the scoped temporary AP configuration and revoke its session on faults or process death; a model fault is not evidence of physical cleanup. Recovery uses an explicit local action, never a permanent open AP.

#### Adapter contract

- Create a nonempty checkpoint containing only the designated Wi-Fi device, bounded by a rollback timeout; reject unexpected device/connection effects. Check target NetworkManager version and supported checkpoint flags. In-memory candidate profile, no autoconnect, no Ethernet mutation. Activation method return is only an operation start, not proof of success.
- Validate association and DHCP independently; test address, route and expected local or tunnel path using the selected Wi-Fi interface (e.g. bound sockets/routing checks), not general internet reachability. A reachable NAS is optional at the Wi-Fi stage; pin identity and authorize separately. No cleartext credential in probe or telemetry.
- Every asynchronous operation uses a distinct boot/session-scoped token. Serialize mutation, fence expired/canceled operations, reject stale callbacks, abort pending device changes before rollback. A callback filter alone is insufficient: the helper must ensure an expired operation cannot mutate actual state after recovery starts.
- The previous verified profile remains durable until replacement succeeds. Commit is an atomic logical selection of a validated local profile, with crash-safe reconciliation of NetworkManager and the durable selection record. Model success represents completion of that boundary, not simply a successful D-Bus method call. If acknowledgment is lost or the process restarts across the commit boundary, read the authoritative durable record before restoring; discard uncommitted candidates. Recognize an already committed candidate and do not reopen the AP in that case. Report durable profile existence and current connected/validated state separately, including an unavailable previously verified hotspot. A profile write without the durable selection must never be treated as verified. Production adapter tests must inject crashes on both sides of this boundary and during cleanup; the simulation abstracts profile storage to a boolean and cannot establish crash durability.
- Reboot recovers only the last durable verified profile (or offline), never resumes an interrupted portal or candidate. A factory-first-boot provisioning grant is consumed durably before AP start so repeated recovery cannot recreate it. Ordinary hotspot loss closes the network-ready gate and uses bounded backoff reconnect; no unsolicited AP. Never manipulate USB or staging to configure Wi-Fi.

Relevant NetworkManager interfaces: [settings](https://www.networkmanager.dev/docs/api/latest/nm-settings-dbus.html), [checkpoint methods](https://www.networkmanager.dev/docs/api/latest/gdbus-org.freedesktop.NetworkManager.html), [wireless device properties, 1.42](https://www.networkmanager.dev/docs/api/1.42/gdbus-org.freedesktop.NetworkManager.Device.Wireless.html).

### Verification and remaining work

The model and normalized request fixture (`sim/wifi_onboarding.py`, `sim/wifi_portal.py`) test phase deadlines, single session and attempt limits, exact Host/Origin/session/CSRF, unique keys, bounded input, stale callbacks, failed association, reboot and no secret in status. Eight invalid authenticated writes close the write budget without consuming an association attempt; a retry must establish a fresh authorized session inside the original window. These are synthetic request boundaries, not HTTP/TLS, actual DHCP/firewall, authentication rate-limit, NetworkManager mutation, profile persistence or physical cleanup tests.

Run `python3 -m unittest tests.test_wifi_onboarding tests.test_wifi_portal -v`. Before enabling a real portal, validate the fake adapter under per-phase failures, real isolated AP/STA and IPv4/IPv6 restrictions, crash-safe candidate commit/rollback, credential protection and recording/restore integrity. See the former detailed [onboarding reference](https://github.com/lmxx1234567/xiaomiauto_usb/blob/9a769f7ff8243ef28800f593938782b3844e491e/docs/wifi-onboarding.md) for fixture specifics.

## References

[TeslaUSB](https://github.com/marcone/teslausb), its [snapshot logic](https://github.com/marcone/teslausb/blob/HEAD/run/make_snapshot.sh) and [archive loop](https://github.com/marcone/teslausb/blob/HEAD/run/archiveloop) inform the design. Recheck licensing before adopting external code. Review the Linux [mass storage gadget](https://docs.kernel.org/usb/mass-storage.html) and [ConfigFS](https://docs.kernel.org/usb/gadget_configfs.html) documentation.
