# Repository contributor instructions

## Engineering
- Use stable product/function names for source packages, directories, tests and documentation. Indicate maturity (MVP, preview, bench or qualified release) in version tags and release metadata, not implementation paths or product-facing device/service identities. Keep explicit disposable test markers independent of the product name.
- Recording reliability comes first. Preserve source recordings, durable queue and verified receipt semantics. Never weaken integrity or safety checks to improve a benchmark.
- Use scoped disposable fixtures, reproducible tests and minimal changes. Distinguish simulation, physical bench and vehicle-qualified results. Keep the relevant issue and Project status accurate; do not close a qualification issue before its acceptance criteria pass.
- Review the full PR diff and relevant automated checks before merging. Include limitations and rollback instructions when relevant.

## Public information minimization
- Treat the repository, issues, PRs, comments, Project board, releases, CI logs and artifacts as public. Publish the smallest amount of information needed to reproduce a result, explain a decision, or use the product. Write for contributors and users, not as a personal activity or conversation log.
- Include relevant hardware/software versions, test configuration, synthetic inputs, measurements, uncertainty and acceptance criteria. Use relative durations, neutral test IDs, generic roles and example network addresses/paths. Do not include unnecessary dates, times, time zones, locations, account or household details, hostnames, private IPs, user paths, SSIDs/BSSIDs, MAC/VIN/serial identifiers, private URLs, actual footage or credentials. Preserve required attribution and third-party license notices.
- Do not publish raw screenshots/photos/logs or full diagnostic dumps by default. Sanitize identifiers, backgrounds and file metadata before adding an illustration; use a neutral filename and concise caption. Keep original or sensitive evidence outside the public repository. Use synthetic fixtures wherever possible.
- Apply the same standards to commit messages, branch names, review comments, issue templates, generated models, build logs and release assets. Redact before writing to Git, not in a later commit. Do not include sensitive values when reporting a privacy finding.
- If private data was committed, stop distributing affected artifacts and identify the minimal affected refs/objects. Coordinate any history rewrite and cleanup of tags, PR refs, releases and caches with the maintainer; do not promise that third-party clones can be erased.

## Mandatory PR review
- [ ] Scope and implementation match the requirement; relevant tests and CI passed.
- [ ] Public-information review: the full diff, messages, screenshots, filenames, metadata, logs and generated artifacts contain only necessary technical information and no personal or secret data.
- [ ] Evidence and claims match the tested environment; unresolved gates and limitations remain explicit.
