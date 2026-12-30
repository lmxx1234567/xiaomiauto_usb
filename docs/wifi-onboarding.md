# Local Wi-Fi onboarding design

Status: design for review and offline reference models, not a deployed portal.
[Requirement and acceptance](https://github.com/lmxx1234567/xiaomiauto_usb/issues/46).

## User flow

1. Factory provisioning (once) or an intentional local reconfigure action opens a temporary password-protected setup AP. The packaging or device display presents the unique setup credential and local URL. A failed normal hotspot reconnect must never trigger a setup AP.
2. Connect a phone to the setup AP. Open the local URL even if the phone reports no internet. Select a scanned network (signal, band, security), or enter a hidden SSID manually. Enter a masked password; the UI never displays saved passwords.
3. Submit once. The portal explains that its AP will disappear during station handoff. There is no guarantee the phone can reach the device on the new network. Use a local device status indicator to distinguish candidate testing, success, retry, and offline. On failure, reconnect to the temporary setup AP while its original window remains valid. On success, it closes.
4. Wi-Fi connectivity does not grant archive access. Pair the intended NAS separately through the existing identity, authorization, quota and recording-safety gates.

## Network and privilege boundary

Use the distribution's NetworkManager D-Bus interface rather than constructing shell commands. AP plus station concurrency is optional; the supported baseline is one radio switching sequentially. On the target adapter, enumerate station/AP capability, regulatory channels, bands and security before enabling a proposed profile. Capability bits alone do not establish valid combinations or throughput.

| Component | Responsibility |
|---|---|
| Unprivileged portal | Static local UI, session authorization, scan display, masked input and structured status. No direct network configuration or archive access. |
| Restricted local helper | Only the designated Wi-Fi device, controlled AP profile, scan, temporary station candidate, selected-interface connectivity validation and verified-profile selection. No arbitrary command, file path, D-Bus call or Ethernet configuration from the UI. |
| NetworkManager | Association, DHCP, reconnection and profile storage; per-operation result observed through device and active-connection state. |
| Recorder and uploader | Independent from setup. Recording and durable queue continue; uploads require the normal gates and a verified network, not merely DHCP success. |

AP uses a manually configured private IPv4 subnet chosen to avoid route overlap, with a scoped DHCP service bound to the AP only. No default gateway or external DNS advertisement, no forwarding, no NAT and no access to other device services. Do not use NetworkManager's `ipv4.method=shared` because it enables connection sharing. Do not globally alter forwarding, DNS, firewall or Ethernet. Decide explicit IPv6 disablement on the AP profile or equally strict IPv6 isolation before activation; never silently leave an alternate public listener. Interface-scoped firewall denies non-AP ingress and AP forwarding, including between clients where supported. Bind the portal to the AP address/interface, and enforce both listener binding and ingress rules. Fail closed if isolation, session cleanup or radio capability cannot be established.

Use a unique random per-device setup password, not a product-wide default; explicit local trigger and bounded setup lifetime; one authenticated local session and one active attempt. Prefer an authenticated HTTPS setup path if a usable local trust mechanism exists. The baseline local HTTP option requires the unique private WPA2/WPA3 AP, no open network, local access only, CSRF token, exact Host and Origin checking for writes, non-cacheable credential responses, bounded request size, rate limit and no external assets. It does not provide application-layer TLS; assess that tradeoff before release, particularly for untrusted peers. Reject forwarded or cross-interface traffic and unauthorized requests; no password readback. Use no shell arguments, URLs, access logs, analytics, exported diagnostics or QR uploads for station secrets. Decode a password only locally; keep transient copies short-lived. Persist only a successfully verified network profile with restrictive root-only permissions. The setup credential is independent of the selected Wi-Fi credential.

## Transaction and bounds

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

### Adapter contract

- Create a nonempty checkpoint containing only the designated Wi-Fi device, bounded by a rollback timeout; reject unexpected device/connection effects. Check target NetworkManager version and supported checkpoint flags. In-memory candidate profile, no autoconnect, no Ethernet mutation. Activation method return is only an operation start, not proof of success.
- Validate association and DHCP independently; test address, route and expected local or tunnel path using the selected Wi-Fi interface (e.g. bound sockets/routing checks), not general internet reachability. A reachable NAS is optional at the Wi-Fi stage; pin identity and authorize separately. No cleartext credential in probe or telemetry.
- Every asynchronous operation uses a distinct boot/session-scoped token. Serialize mutation, fence expired/canceled operations, reject stale callbacks, abort pending device changes before rollback. A callback filter alone is insufficient: the helper must ensure an expired operation cannot mutate actual state after recovery starts.
- The previous verified profile remains durable until replacement succeeds. Commit is an atomic logical selection of a validated local profile, with crash-safe reconciliation of NetworkManager and the durable selection record. Model success represents completion of that boundary, not simply a successful D-Bus method call. If acknowledgment is lost or the process restarts across the commit boundary, read the authoritative durable record before restoring; discard uncommitted candidates. Recognize an already committed candidate and do not reopen the AP in that case. Report durable profile existence and current connected/validated state separately, including an unavailable previously verified hotspot. A profile write without the durable selection must never be treated as verified. Production adapter tests must inject crashes on both sides of this boundary and during cleanup; the simulation abstracts profile storage to a boolean and cannot establish crash durability.
- Reboot recovers only the last durable verified profile (or offline), never resumes an interrupted portal or candidate. A factory-first-boot provisioning grant is consumed durably before AP start so repeated recovery cannot recreate it. Ordinary hotspot loss closes the network-ready gate and uses bounded backoff reconnect; no unsolicited AP. Never manipulate USB or staging to configure Wi-Fi.

Relevant NetworkManager interfaces: [settings](https://www.networkmanager.dev/docs/api/latest/nm-settings-dbus.html), [checkpoint methods](https://www.networkmanager.dev/docs/api/latest/gdbus-org.freedesktop.NetworkManager.html), [wireless device properties, 1.42](https://www.networkmanager.dev/docs/api/1.42/gdbus-org.freedesktop.NetworkManager.Device.Wireless.html).

## Verification plan

| Gate | Evidence |
|---|---|
| Offline model | Deterministic success, failure in each phase, previous profile retention, timeout/late callback, duplicate submission, attempt/window bounds, cancellation, reboot and hotspot outage. Run `python3 -m unittest tests.test_wifi_onboarding -v`. |
| Fake adapter | Inject bad passphrase, hidden SSID, absent DHCP, wrong-interface route, commit acknowledgment loss, partial persistence, late side effects and rollback failures; test actual request scope/authorization and session expiry. |
| Isolated hardware | With authorized test AP on 2.4 and 5 GHz, validate AP/STA switching, phone and desktop UI, wrong password, no DHCP, crash/reboot and scoped firewall (IPv4/IPv6, WAN forwarding and Ethernet preservation). Check protected profile permissions and absence of secrets in argv/logs/exports. |
| Recording integration | Perform the same synthetic capture while onboarding, check independent byte-for-byte restores, queue continuity, no USB interruptions, and eligible-interface throughput. Keep all existing recording/transport qualification required. |

### Offline portal request-boundary fixture

`sim/wifi_portal.py` connects a normalized synthetic request to the existing
single-radio state model without starting an HTTP server. Trusted fixture
inputs establish a single AP-local session, fenced to the current model
generation. Writes require the exact configured Host and Origin, session and
CSRF tokens, a supported JSON content type, a bounded body, unique keys and a
strict candidate schema. Unauthorized input does not reach the association
state; eight invalid authenticated writes close the write budget for that
session without consuming an association attempt. Accepted submissions
invalidate the session before handoff. Retrying after a failed candidate
requires a fresh session and remains within the original three-attempt,
600-second window; a state change, expiration or reboot cannot reuse an old
session. An expired request returns the pending cleanup operation to the local
fixture controller even if its authentication is absent.

The decisions expose only fixed JSON status values and non-cacheable headers.
The synthetic candidate is a separate, transient helper input, excluded from
request/decision representations. The UI must serialize only the explicit
response bytes, never the candidate, request or entire decision. This is a reference contract, not secure memory erasure. No
credential readback, saved profile, command-line arguments, access log, scan
network or device configuration is implemented. The candidate parser is
intentionally limited to UTF-8 SSIDs (1–32 bytes), a personal
passphrase fixture and a WPA2 hexadecimal PSK branch. Actual security and
encoding support must be checked with the device adapter.

Run `python3 -m unittest tests.test_wifi_onboarding tests.test_wifi_portal -v`.
The fixture tests strict ingress/host/origin/session/CSRF rejection, duplicate
and oversized input, no secret in status, session fencing, expiry/cleanup,
retry/attempt bounds and reboot. It does not establish the actual AP ingress
proof, HTTP parsing/duplicate-header protections, TLS, login/authentication
rate limits for unauthenticated traffic, physical cleanup, profile persistence
or NetworkManager operation fencing. No web listener, helper service, DHCP or
network changes are delivered or authorized by this simulation.
