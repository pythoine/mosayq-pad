# Mosayq Pad 0.1.2 — Corrective release validation

2026-12-28

## Scope and diagnosis

Parent: exact issued 0.1.1 source, SHA-256
`205df78d64301dfa7f6e8d8b7ffaa0e8b6d4f304e9c689eef52c42ce102019df`.
All 55 parent manifest entries verified before editing.

The user reported that 0.1.0 started, but 0.1.1 failed with
`[Errno 9] Bad file descriptor` on Windows. During the schema-5 to
schema-6 upgrade, a verified SQLite snapshot was reopened read-only
before os.fsync. Windows file flushing requires write access
(Python os.fsync maps to _commit on Windows). The same issue was found
in the recovery staging database. Both paths now use non-truncating
read/write mode, retain mandatory fsync, and still fail closed on a
genuine I/O error. No change to data format or encryption.
The full audit is included under the app's docs folder.

## Verification

- Exact old source: reproduced EBADF in migration and fresh-profile
  recovery using an injected Windows-style descriptor rule on Linux.
  All 293 original records, palette, schema 5 and original raw rows
  survived; failed snapshot and recovery stage cleaned up.
- Corrected source: the same fixture migrated with all fields
  and palette equivalent, exact original schema-5 rows and palette
  preserved in a verified migration snapshot, and recovered to a
  separate profile under the same descriptor rule.
- Four new cross-platform regression tests: writable descriptor
  required for each path; actual flush failure aborts migration and
  retains the original database, and never publishes a failed
  recovery; both operations retry successfully afterward.
- **246/246 tests passed in 34.847 seconds**, including 242
  existing tests without modification and 4 new tests, from the
  separately extracted final ZIP. No failures or skips.
  IPv4 and IPv6 socket creation denied by inherited seccomp policy.
- Actual Qt5 event-loop smoke from final extraction, with
  write-capable descriptor requirement active: clean new profile and
  293-note schema-5 profile, native KDF worker, body focus, 18
  geometry/theme/layout combinations per profile, protection,
  reveal/edit, ciphertext backup, close, reopen authentication,
  lock removal and no residual draft.
- Actual recovery CLI under descriptor rule and socket denial:
  standalone v5 JSON and v6 notes.json from verified managed backup
  recovered to independent unused directories, each 293 records.
  Full record/palette equivalence; six sealed records in v6 preserved
  byte-equivalently at the field level.
- All historical assets, docs, prior tests, dependencies, UI and
  main.py unchanged. Application/component/README version advanced
  to 0.1.2. Root README only changes version. Two runtime file modes
  corrected, with explanatory comments. Separate audit, regression
  file, manifest and version metadata are the only other changes.

## Artifact

- Source ZIP SHA-256:
  `daf4e6beaeccf1ae5a3f07fe319d8e52416c5c8b13445cd2b400314d34633872`.
- 1,596,286 bytes; 58 files and 57 manifest entries.
- ZIP CRC, extracted manifest, version output, versioned root
  and byte-for-byte preservation of out-of-scope files verified.
  No __pycache__, .pyc or .pyo files.
- Corrective source release only; no GitHub publication or compiled
  binary was performed.

## Qualification limits and user action

The matching Windows error was reproduced via a descriptor rule on Linux,
not on native Windows. Native Windows startup, Qt6 and a compiled
portable executable still require user/platform qualification. The
technical cause is strongly supported but not verified on the
user's actual machine. No production profile data was accessed.
Existing 0.1.1 protection and historical plaintext caveats still apply.

Close 0.1.0/0.1.1 before starting 0.1.2 with the same location.
No manual recovery or database deletion is indicated solely by this
error. Keep the existing database and backups. If the error persists,
retain the profile and report the new error. A successful schema-6
upgrade remains intentionally incompatible with the older 0.1.0 reader.
