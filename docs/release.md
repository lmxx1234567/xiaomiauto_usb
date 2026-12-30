# Bench releases

Download published artifacts from [GitHub Releases](https://github.com/lmxx1234567/xiaomiauto_usb/releases). Releases are **bench previews**, not firmware or qualified vehicle products. At present each includes:

- `xiaomiauto-usb_<tag without v>_all.deb`: the architecture-independent Pi OS / Debian 12+ package; no automatic service startup. The public filename uses the tag spelling; the package's internal Debian prerelease version still uses `~`. See [installation and tests](package.md).
- `xiaomiauto-usb-cm4-io-v23-<tag>.zip`: five V2.3 enclosure models in STL, STEP and geometry-only 3MF, CAD sources, [BOM](../hardware/enclosure/v23/BOM_CN.md), build logs and MIT license. Existing V2.3 bottom tray requires four 0.6 mm lower shims. No vendor CAD file, G-code, vehicle footage or credentials.
- For releases containing the portable NAS receiver: `xiaomiauto-usb-receiver_<version>_amd64.tar.gz` and `..._arm64.tar.gz` offline Docker images, plus `xiaomiauto-usb-receiver-source-<tag>.zip` containing source, Dockerfile and Compose. See [server setup](../server/README.md).
- `LICENSE` and `SHA256SUMS`: verify the downloaded assets before use.

```sh
sha256sum -c SHA256SUMS
```

## Bench13

Version `v0.1.0-bench13` introduces the stable `xiaomiauto_usb` package and product naming, portable NAS receiver images and an opt-in parallel scanner/uploader. The physical short test restored all four eligible synthetic events (6 GB), but sustained receipt goodput and closure-to-queue latency remain below the acceptance thresholds. The default remains serial; this tag is an engineering preview, not vehicle-qualified firmware. Refer to [server setup](../server/README.md) and [software guide](software.md).

## Bench12

The [Bench12 test instructions](bench12.md) describe its conservative transfer
changes and explicit 1 MiB opt-in. The release workflow maps
`v0.1.0-bench12` to Debian version `0.1.0~bench12`; on successful publication
the Debian asset is `xiaomiauto-usb_0.1.0-bench12_all.deb`, and CAD remains
V2.3. Check the actual published `SHA256SUMS`, not a local development build's
digest.

## Package naming

The product package is `xiaomiauto_usb` and the installed command remains `xiaomiauto-usb`. Use a version tag and release description for maturity; source paths remain stable across versions. Existing custom direct Python module invocations using the former package name should be updated to `python3 -m xiaomiauto_usb` or the installed command. Existing queue databases, manifests and SSH protocol are unchanged. Historical benchmark scripts explicitly target the original package paths at their pinned revisions.

## Maintainer publishing

The [release workflow](../.github/workflows/release.yml) builds from the tagged commit. A version tag, for example `v0.1.0-bench11.2`, maps to Debian version `0.1.0~bench11.2`.

1. Merge changes after review and successful CI.
2. Create and push a new version tag on the reviewed commit:

   ```sh
   git tag v0.1.0-bench11.2
   git push origin v0.1.0-bench11.2
   ```

   Alternatively, change the repository's `release-version.txt` to a new version tag in a reviewed pull request. Merging that file to `main` runs the same release workflow; ordinary pushes do not publish. The workflow creates the corresponding tag at the exact built commit.

   Or use Actions → **Build and publish bench release** → Run workflow on `main`, enter the tag and enable `publish`. Without that checkbox, the workflow only produces test artifacts. Pull requests affecting the release or CAD build also produce test artifacts without publishing.
3. All build jobs (Debian, CAD and NAS receiver on both architectures) must pass; publishing verifies the expected files, generates SHA-256 checksums, creates a prerelease, and checks the published asset names and digests against the local files. A tag already pointing at a different commit or an existing release is rejected; assets are not overwritten. Build-only jobs have read-only permissions.

The CAD workflow uses the versioned V2.3 sources, validates STL manifold topology and dimensions, 3MF units/topology/CRC, and reopens the STEP models. It does not rerun proprietary vendor clearance checks or physical qualification. New generated files have their own hashes and a build environment record; historical reference evidence is marked separately. No bit-identical CAD ZIP reproducibility across toolchain versions is assumed.

Historical preview `v0.1.0-bench11.1`: GitHub renamed `~` to `.` in the public Debian filename after the checksum file was generated. The package content is unchanged, but use `v0.1.0-bench11.2` or later for filenames that match the checksum manifest directly.
