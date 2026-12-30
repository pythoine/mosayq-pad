# Mosayq Pad 0.1.8 — Backup Reliability and Correctness

## Approved corrective scope

Baseline: exact Mosayq Pad 0.1.7 source archive, SHA-256
`acd85e24c20afbc758d47d36f27086f58c0420ab69cdc74950816169dee356d1`.
Issue reported after password removal: “Recovery point has missing or unexpected files” on both default and custom destinations, persists after Apply Policy and a fresh profile.

- Inspect the pre-password 0.1.0 and subsequent backup implementation through 0.1.7. Preserve the current backup and database formats.
- Independently enumerate the pinned recovery directory on POSIX, without relying on a shared open-file-description cursor. Preserve path/identity/ownership and no-follow safeguards.
- Refuse incomplete or altered bundles; report missing and unexpected names and verification phase. Do not ignore unrelated files, bypass integrity validation, or remove previous recovery points to mask errors.
- Apply Policy starts a real background recheck. A failing same-destination policy retries the creation path even if an older point is not due. Healthy policy checks retain normal due/unchanged semantics. Off checks directory read access only, makes no recovery point, and does not prune.
- Keep unresolved warnings visible while retrying. Distinguish a hard failure from a verified point with durability/retention warnings. A checksum recheck does not certify prior directory durability or complete retention; a manual backup does not run automatic retention. Clear resolved warnings upon the relevant successful operation.
- Verify default/custom, automatic/manual, repeated enumeration, missing/extra files, failure paths, prior point retention, historical schemas, recovery to a separate profile, and native Qt compatibility.

## Frozen

AppMenu and all non-backup UI; theming and note colours; schema 9 and existing schema-6 conversion rules; note editing, planning, calendar, reminder, folders and My Day behavior; package requirements; launcher, logo, licence; root README except version; historical audits. No password protection, network features, new dependencies, migration or publication to GitHub. Source ZIP and SHA-256, package-local audit/guide and validation report only.
