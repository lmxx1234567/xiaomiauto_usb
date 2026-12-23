# An unattended backup drive for Xiaomi EVs

After one-time setup, an owner should be able to leave the device plugged in, use the car normally and recover a complete sentry event from a remote NAS without handling the drive. The device uses the car's own hotspot. A trip home should never be a prerequisite.

## What the owner can count on

1. **Recording comes first.** The car keeps its normal recording and playback behavior. USB startup works offline. Background work yields to recording pressure.
2. **An event is the unit of recovery.** Preserve original bytes, all expected views, segments and associated metadata. A backup is complete only after the NAS verifies the files and returns a matching receipt.
3. **An outage delays delivery.** Queue completed events locally when possible. Resume automatically on the next usable connection and reconcile lost acknowledgments without duplicating archives.
4. **Gaps are visible.** Report the last verified backup, pending count, oldest pending age, low space, conflicts and detected losses. A powered-off device cannot copy an event. Publish the tested offline window and storage limits for each supported configuration.
5. **The owner controls the archive.** Transfer privately to an owner-controlled NAS. Keep browsing, playback and retention there. Never remove vehicle recordings to free backup space.

## When we can claim success

For a documented vehicle, firmware, board and storage combination, demonstrate automatic USB capture, sustained recording during backup and recovery after outages. Complete the [release qualification](docs/acceptance.md) and restore the entire test cohort independently. Publish the measured operating envelope and instructions to return to the original drive.

A manual export path can support assisted backup. It cannot satisfy the unattended goal. A hotspot that shuts off when parked allows delayed delivery only if it comes back automatically and provides enough transfer time.

## Scope

The first release covers sentry events on one verified configuration. It excludes live surveillance, a media player, continuous driving-footage upload, forced wake-up and vehicle control. No proprietary vehicle interface is assumed.

[Requirements](docs/requirements.md) define measurable outcomes. [Design](docs/design.md) explains implementation choices. [Roadmap](docs/roadmap.md) links the work to GitHub stories.
