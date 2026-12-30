# Mosayq Pad 0.1.4 — Simplified Consolidation validation summary

Qualified source candidate; native acceptance is outstanding. Implementation parent is exact 0.1.0 (SHA-256 e718d03f6cb5be5df7614cb72075c9534917f885555425c16ed7f6a719229410). All 50 parent manifest entries matched; the 220-test unchanged parent suite passed. The public README differs only by the version number. Existing assets, historical documents, licence and original tests are unchanged; later documents are historical rather than current feature contracts.

## Functional evidence

- Live schema 5 and managed backup envelope 1 retained; no encryption modules, mandatory cryptography package, password prompts or protected-editor code. Only mandatory declared runtime package: PyQt6. Existing Qt5 fallback retained.
- Forward-ported non-protection corrections: write-capable non-truncating fsync, durability-aware retention and safety checks, accurate observed backup verification, capacity feedback, cooperative worker waits, unchanged reminder confirmation and structurally valid but unresolved time-zone rules, safe diagnostic categories.
- Real 293-record synthetic fixtures generated using each of 0.1.1, 0.1.2 and 0.1.3: standalone JSON, managed point and closed SQLite conversion exact against every canonical common record field and palette; original source hashes unchanged. Mixed protected export and managed point refused; legacy 0.1.3 permanent removal on a disposable copy then converted successfully. Exact 0.1.0 opened the ten resulting schema-5 databases and JSON exports.
- Direct schema 1–5 qualification: 293 records per historical fixture, verified prior-schema snapshots for upgrades, decoded/palette parity, portable JSON recovery, idempotent reopen. Linux write-descriptor shim confirmed 14 write-capable file flushes. Real file-flush and publication failure regression tests exercised.
- Actual abrupt process termination after checkpoint and before note commit, restart, recovery, final saved content and released locks passed.
- Both 293- and 3,000-record actual GUI browsing/calendar and backup serialization checks preserved stored data. 3,000-note snapshot measured 1,648,301 bytes. Actual exact 104,857,600-byte snapshot accepted; one byte over refused.
- Crypto import-blocked and IPv4/IPv6 socket-denied Linux/Qt5 qualification. Offline zoneinfo with system data, optional installed tzdata fallback with system TZPATH disabled, and unavailable-data review state separately exercised.
- Converted input is never mutated. A copied committed WAL is validated and applied in private staging, with malformed/incomplete or ambiguous tails explicitly refused. Normal startup rejects schema 6 even when committed page 1 exists only in WAL. A failed directory sync before new-profile publication stops it. If the final directory sync fails after atomic publication, a complete verified destination is preserved with a specific uncertainty message rather than deleting it or claiming durable success.

## Outstanding limitations

This is a source qualification on Linux/Qt5 (Qt 5.15.15), not native Qt6, Wayland, Windows portable/frozen, Factory or Suite intake qualification. Windows descriptor semantics were checked by Linux shims, not natively. A frozen Windows build needs locally supplied IANA time-zone data for full recurrence parity. Full JSON remains capped at 100 MiB. Slow I/O can stall the live safety-copy/restore transaction; bounded delay tests measured approximately 0.26 seconds with zero GUI timer ticks during an injected 0.25-second synchronous write. Worker verification and cooperative cancellation kept the event loop alive. Missing directory sync can defer automatic retention indefinitely. The last-published complete new profile may survive a failed final-directory sync with uncertain power-loss durability; preserve both copies.

The separate validation report accompanying the exact source ZIP records archive digest, final manifest and final fresh-extracted test results.
