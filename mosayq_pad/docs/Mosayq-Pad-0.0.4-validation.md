# Mosayq Pad 0.0.4 — release validation record

Release date: 27 December 2026 (Europe/London). Organisation and Navigation.

## Provenance

- Direct parent: Mosayq-Pad-0.0.3-source.zip; SHA-256 `da20c702e3a13941dfca9c09df9ed2af385b2801cb3b93d237843dcca9a4ea75`. Exact archive was materialized and its complete source manifest verified before modifying.
- Approved documentation pack: SHA-256 `8170a4d78fe22f9cef912146dfd227fa9045aba956d49087c13b7edea8f29947`. Five planning/evidence documents copied verbatim, including the Microsoft To Do review. The historical specification is retained as approved intent, not silently rewritten.
- Version: 0.0.4, no experimental or revision suffix. SQLite schema 1, app identity, entry point, existing package requirements and official icon unchanged. README changed only in its two version references.

## Implementation by scope item

- B01: List, Details, Grid, Large Grid, shared persisted mode and native combo/menu. Ctrl+1–4 mapping Grid/Details/List/Large Grid. Preview formatting uses plain-text QTextDocument, per-item strikeout and complete-line clipping, palette selection/focus. Old list mode migrates to Details.
- B02: existing nine colours and swatches, All colours and optional live counts based on state/tag/search before colour filtering. Updates on refresh/mutation. Count preference persisted.
- B03: five orderings, secondary within-colour order, pinned-first only active collections, deterministic UUID ties. No ordering writes.
- B04: Qt extended selection, stable IDs, visible count and intersection, native Ctrl/Shift click and Ctrl+A, Escape clears multiple selection, single editor or multi-selection action page. Failed save cancels a change, and changed filter cancels a pending batch rather than silently substituting targets.
- B05: transactional batch archive/unarchive, trash/restore, colour, add/remove tags and permanent delete. Prevalidation, rollback, no-op stability, original restore state, explicit destructive confirmation. Export Selected TXT/MD (combined or individual), with existing safe formatter and atomic file guard; independent Export All remains unchanged.
- T01: no database migration, no network services, no new runtime dependencies, no proprietary code/asset imports, no unrelated redesign. Local explicit browse links and native desktop dialogs remain unchanged.

## Executed verification prior to final packaging

87/87 tests passed (72 original tests unchanged, 15 new organisation tests), 4.516 seconds in the source test run. Linux Python 3.13, PyQt5 5.15.11 / Qt 5.15.15, offscreen platform. IPv4 and IPv6 socket creation denied through inherited Linux seccomp filter; denial explicitly verified before test process was started. All tests passed in this condition.

- Storage stress: 326 notes, including 293 active, 17 archived and 16 trashed, all colours, both kinds, repeated/empty titles, pins, tags, acknowledged/pending/no reminders. All collection/search/colour counts and five sort orders plus both secondary choices checked against independently calculated ordering; database write count unchanged by query.
- GUI stress: 293 notes, all selected, switch mode, filter to 146 yellow notes, archive precisely the selected set, 147 active retained.
- Native Qt test events: Ctrl toggle, Shift range, browser Ctrl+A, editor Ctrl+A, Escape, mode retention, filtering, count visibility, themes (System/Light/Dark), pending edit and injected save failure, selection change cancellation, selected exports, batch deletion cancellation, colour/tag mutations, preview strikeout.
- Storage batch: each action, case-insensitive tags, no-op timestamp stability, mixed/stale IDs rejected, simulated second-write failure rolls back all changes. Export exact selection in TXT/MD, notes with same/path-like title, selected trash, failure cleanup, guarded runtime path, backup roundtrip.
- Actual 0.0.3 compatibility: parent code created a 3-note database (active, archived checklist, trash) and JSON backup and old list/created-sort settings; 0.0.4 opened all records unchanged, migrated list to Details, persisted Large Grid, successfully exported and restored new batch data. Schema and SQLite integrity check passed.
- Visual review: all four modes and multi-selection captured under Qt offscreen; corrected grid column fit and incomplete-line preview clipping; verified final readable metadata and selection. No screen captures included in source.
- Final extracted archive qualification and whole ZIP SHA-256 are recorded separately, to avoid a self-referential archive digest.

## Limitations and explicit exclusions

PyQt6, actual desktop compositor / native platform file chooser interaction, tray notifications and Suite Pythoine installation could not be independently exercised in this environment. Qt5 headless event tests and application-owned Pythoine contract checks were executed; file chooser/dialog paths were tested with controlled responses. No real user notes were accessed. No AppImage, Windows build, GitHub push or remote release was performed. No calendar, recurring reminders, whole-note completion, encryption, wiki links, new editor, sync, cloud backup or Microsoft To Do service features are in this release.
