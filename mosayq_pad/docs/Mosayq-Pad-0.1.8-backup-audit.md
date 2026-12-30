# Backup regression audit — 0.1.0 through 0.1.7

## Evidence and attribution

The reported error string comes from verify_inside, before JSON/checksum or schema interpretation. Existing malformed points are ordinarily skipped by automatic latest-point selection and retained; a failure during fresh creation or publication verification can surface this exact alert. Profile deletion and destination changes do not change the shared directory enumeration code.

Source comparison:

| Version | Observed backup changes |
|---|---|
| 0.1.0 (pre-password baseline, schema 5) | Two-file point, immutable stage/publish/reopen verification, fd-based enumeration. |
| 0.1.3 (schema 6) | Added signature observations around verification, capacity accounting and durability distinctions; repeated directory listings through the same open handle. |
| 0.1.4 (password removal, schema 5) | Retained repeated directory enumeration/create path, tightened file signatures, separated retired schema-6 conversion, reopened recovered profile and hardened publication sync. |
| 0.1.5–0.1.7 (schema 7–9) | Added folders/planning/My Day to canonical fingerprints, historical verification and protected prior-point retention. The repeated enumeration/create implementation remains unchanged. |

All four representative versions (0.1.0, 0.1.3, 0.1.4, 0.1.7) created and verified a synthetic one-note point on both default and custom directories in the available Linux environment. The password removal did not introduce a third bundle file or change the two-file contract. The error cannot be attributed to the schema transition alone.

## Reproduced weakness

A fault model in which listdir(fd) leaves the open-file-description cursor exhausted reproduces the user's exact error in the unchanged 0.1.7 archive at published verification (point_signature → verify_inside). The same test passes with 0.1.8, across default/custom repositories, automatic/manual publication, catalogue re-verification and separate recovery.

The model deliberately injects cursor exhaustion through a real fd and is **not** evidence that the actual Fedora filesystem or Python runtime has that behavior. The user's exact machine is not available for inspection. The correction is valid regardless: open a fresh description relative to the pinned directory on every POSIX scan, confirm its identity/ownership, close even on failure, and check the pinned path before and after. Windows retains path enumeration with pre/post identity checks. No unanchored POSIX fallback.

## Additional findings

- Apply Policy used to clear failure state and schedule a later check; a recurring error simply returned. Explicit application now makes an immediate worker check and, when retrying a same-destination error/warning, creates a fresh automatic point when there is recoverable data. A healthy due point avoids unnecessary backup creation.
- Verification used a generic missing/unexpected-file message. Diagnostics now list escaped, bounded missing/unexpected names and distinguish staging from published points. Invalid catalogue items retain their status and provide diagnostic detail on the Integrity tooltip.
- A successful content check is not equivalent to confirmed directory sync or completed retention. Structured worker warnings survive unrelated successful checks; manual points do not settle automatic retention. A verified durable automatic retry clears resolved warnings. Actual errors and durability caveats are distinct.
- Genuine missing/extra files, invalid hashes, malformed data, changed directories, unsafe files and failed I/O still fail closed. No restoration or retention from invalid points, no deletion of unknown files. Staging failure leaves unrelated files alone; an already published invalid point is retained for inspection. Prior valid points remain untouched on failure.
- No evidence justifies removing password-free backup compatibility logic, reducing safeguards or resetting the database.

## Remaining acceptance

Native Fedora/Btrfs or the user's actual destination filesystem, KDE/Wayland and Windows are not available here. A real recurrence must be investigated using the new phase plus missing/unexpected filename detail; it must not be dismissed as fixed by the simulated case. No user notes or backup files were accessed during testing.
