# Mosayq Pad 0.1.2 — Windows startup durability correction

Date: 2026-12-28. Parent: exact issued 0.1.1 source, SHA-256
`205df78d64301dfa7f6e8d8b7ffaa0e8b6d4f304e9c689eef52c42ce102019df`.

## Finding and evidence

The user reported an immediate Windows startup error, `[Errno 9] Bad file
descriptor`, with a generic recovery suggestion. The same profile opened
in 0.1.0. Version 0.1.0 used schema 5; version 0.1.1 introduced schema 6
for protected notes. The migration code creates and verifies a SQLite
snapshot before changing the live database, then calls `os.fsync` on a
file opened in read-only binary mode. Windows Python maps fsync to
the CRT _commit; the Windows file-flush operation requires a handle
with write access. The corresponding staged recovery database uses the
same incorrect read-only descriptor. The defect was latent in earlier
migration code and becomes visible when an existing schema-5 store is
opened by 0.1.1.

References:
- Python os.fsync: https://docs.python.org/3/library/os.html#os.fsync
- Microsoft FlushFileBuffers: https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-flushfilebuffers

Both failures were reproduced on exact 0.1.1 against a closed 293-note
database made by 0.1.0, using a Linux fault-injection shim that rejects
fsync on read-only regular-file descriptors with EBADF. The original
schema-5 records and palette remain intact, and no partial destination
was published. After the two-mode correction, the identical fixture
migrates to schema 6, all 293 records and palette match, the verified
snapshot contains the exact original raw rows and palette, and recovery
to a new unused directory also succeeds under that same descriptor rule.

## Scope

- Open the verified migration snapshot and the staged recovery database
  in non-truncating read/write binary mode (r+b) for mandatory flushing.
  No write operation is added; no flush or verification is removed.
- Preserve migration rollback and staged recovery cleanup on genuine
  storage failure. Other fsync calls use writable file handles or
  POSIX-only directory handling and are unchanged.
- Four new regression tests cover writable descriptor semantics in both
  paths, real error propagation, migration rollback/retry and unpublished
  failed recovery/retry.
- No schema change beyond the existing 0.1.1 schema 6. No changes to
  encryption, database format, settings, UI, backup format, dependencies,
  online behaviour, or preceding audit documents. Root README only
  advances the version; manifest regenerated.

## Upgrade advice and qualification boundary

Close the older application before running 0.1.2 with the same data
directory. Do not delete the profile or run recovery simply because
this dialog appeared. Preserve existing backed-up data. The migration
still creates and verifies a recovery snapshot. An actually migrated
schema-6 profile cannot be opened by 0.1.0.

All tests use isolated fixtures, never real user notes. The descriptor
rule was reproduced and the correction verified on Linux; there was
no native Windows executor or compiled Windows build available. This is
a strong matching diagnosis, not confirmation from the user's machine.
The external validation report records final archive qualification.
