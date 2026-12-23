# Prior public evidence: Sentry capture and connectivity

2026-12-23. This is research, not T01/T03 qualification. Treat all older SU7 observations as candidate test fixtures rather than a guaranteed YU7 interface.

## USB directory

- A [2024 SU7 owner post](https://www.xchuxing.com/ins/716329) reports recording, sentry and saved footage under `micam`.
- The indexed description of a [2024 SU7 USB inspection video](https://www.douyin.com/video/7357199736677436699) reports `MiCam`, `RecentClips`, `Savedclips`, `SentryClips`, example drive clip `2024-04-11_17-58-16_LeftBack.mp4`, and `loc.json` containing location metadata. The full original video was not available in accessible text. Preserve exact names/case and directory grouping only after inspecting an actual YU7 tree. Do not infer the sentry suffixes, event-completion signal or number of views from this single drive clip.
- Xiaomi's [vehicle privacy policy](https://terms-car-h5.api.xiaomiev.com/systemservice/privacy), sentry section, describes ordinary proximity recordings on USB and high-risk footage on USB or cloud, plus optional recent seven-day high-risk replay. This supports feasibility but does not establish the actual filesystem schema or that every high-risk event is present in the USB.

## Network

The existence of passenger hotspot and background sentry cellular connectivity is not evidence of their simultaneous availability on a sleeping, locked vehicle. A vehicle-specific measurement is still required; compare quiet locked state with next normal unlock/reconnect. Do not force wake. See [owner test card](owner-test-zh.md). For initial parser development one existing unexported event's anonymized directory tree and filenames are enough; final CAP-001 still requires three matched independent sentry events and driving exclusion.

## Related self-hosted alternative

[Xiaomi EV Mate](https://github.com/Ponyix/xiaomiev-mate) is an unofficial Docker-deployable dashboard. Its [v1.2.3 changelog](https://www.xiaomievmate.com/changelog) advertises high-risk cloud event sync, local automatic video archiving and multiview/MP4 export. The repository explicitly does not include the full core source. It is not evidence for a public vendor API, local ordinary sentry completeness, original-file equivalence, or access without account credentials. No installation or vehicle/account access performed. It may be useful as an optional comparison, but does not remove the original USB capture requirement.
