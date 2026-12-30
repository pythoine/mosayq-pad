# Mosayq Pad 0.0.4 — Organisation and Navigation
Specification for approval, 27 December 2026. Not implemented or issued.

## 1. Baseline, mandate and scope
- Direct parent: Mosayq Pad 0.0.3, previously verified source archive SHA-256 da20c702e3a13941dfca9c09df9ed2af385b2801cb3b93d237843dcca9a4ea75. The existing extracted source manifest checks successfully. Reverify exact parent before launch.
- Evidence: 43 user-provided screenshots; verified static analysis of ColorNote 4.9.4; three retained audit documents in this same docs directory. These establish functions and preferences, not the need to copy an interface, code or assets.
- Goal: improve organisation, browsing, filtering, sorting and selection of large local collections. Keep the existing independently designed Qt desktop app and approved Mosayq identity, not an Android clone.
- Strictly offline: no accounts, remote sync, cloud backup, network permission/dependency, background web requests, telemetry, advertising, online AI, or online lookup features inside Mosayq. User-initiated external help/repository links may open the default browser; no automatic network access. Offline-only instruction supersedes all tentative online options in the historical audits.
- Next numeric release only: 0.0.4. No suffixes or multiple distinct issued code trees with the same version.
- Preserve established capabilities and scope: text/checklists, tags, colours, pin, reminders, archive/trash/restore, duplicate, manual backup/restore, all and current note export in TXT/MD, native controls/pickers, system/light/dark theme awareness, existing lightweight Python/Qt and SQLite. No opportunistic visual redesign or new dependency.

## 2. Four browsing modes (B01)
Provide List, Details, Grid, Large Grid through View menu and a single clearly labelled native browse-mode control (replace redundant Grid/List controls as appropriate); retain established note work area, toolbar and sidebar structure. One common query/model, no copies of notes per view.
- List: compact title-only row, colour accent, type/checklist progress, pin/notification indicator and modified time/date.
- Details: title, concise multiline preview, colour, type, date and status indicators.
- Grid: responsive compact cards, title, preview, colour and type/status indicators.
- Large Grid: larger responsive cards with more content, wrap preview lines sensibly, not fixed mobile column count.
- Completed checklist items struck through in any content preview; note editor remains as in 0.0.3. Do not interpret the tick beside a checklist type indicator as whole-note completion. Use native/palette-aware selection/focus, readable contrast and fixed geometry appropriate to Qt font metrics. Never force a light or dark scheme. No copying colours/artwork or recreating reference layouts.
- Persist view in QSettings. Migration: former grid -> Grid; former list (preview row) -> Details, preserving visible information. Unknown value -> Grid. Preserve Ctrl+1 (Grid) and previous Ctrl+2 visual behavior (Details); propose Ctrl+3 compact List and Ctrl+4 Large Grid. Exact shortcut labels in View and help match behavior. No duplicate shortcut assignments.
- Retain active note ID, visible selected ID set and scroll/focus where practical when switching modes. No writes or modified timestamp changes from viewing or switching.

## 3. Colour-based navigation (B02)
- Existing nine colour keys, names and swatches exactly preserved (Neutral, Butter, Apricot, Coral, Rose, Lavender, Sky, Lagoon, Sage). No colour schema change.
- Replace bare colour-filter dropdown with accessible native selector showing All Colours, coloured swatches/names and live optional counts. Colour is a classification independent of tags; keep existing tag sidebar.
- Count base = current collection/state/tag view and current text search, ignoring just colour selection. Every note counted once; total equals sum of categories. Counts refresh on create, deletion/restore, archive, tag/search changes, recolour, or refresh. With zero results show 0. No archived/trash leakage into active counts. All Colours clears only the colour filter, not search or tag. Persist count visibility; default on. Colour-filter and mode transitions retain still-visible selection.
- No editable palette/category names, category deletion, colour order customization or default-new-note colour yet. Leave for 0.0.6.

## 4. Sorting (B03)
- Five primary orders: Last edited (newest first), Date created (newest first), Title A–Z (case-insensitive), Colour, Reminder time.
- Add within-colour order selection: Last edited (default) or Title A–Z, only relevant to Colour; use current palette's stable order. Persist preferences. Meaningful date/time sorting via parsed canonical UTC fields (existing data).
- Preserve existing pinned-first behavior in active views, then primary order within each pin group, including Colour. Do not change pin state or timestamp merely because sorting changes. Archive and Trash do not introduce pin priority.
- Reminder sorting: scheduled, not acknowledged reminders first, oldest due then nearest future chronologically; acknowledged/no reminder afterwards by last edited. Archived/trashed dates are informational, not scheduled to deliver. Deterministic UUID tie-break across all sorts. Sorting/query in storage layer; consistent between views. No date or deletion sorting with invented data: calendar/deletion-date order later when real fields exist.
- Change sort without losing current filter or selecting a different existing note if it remains visible; preserve selected UUIDs when feasible. Existing last-used sort setting migrated unchanged where applicable.

## 5. Native multiselection (B04)
- Click selects one; Ctrl+Click toggles individual items; Shift+Click selects visual range; Ctrl+A selects all visible query results only when note browser focused; never intercept Ctrl+A while editing or searching. Escape clears multi-selection while preserving appropriate editor focus. Keyboard equivalents and accessible visible focus/selection. Works identically in all four modes including grid.
- Count N of M visible notes, not global count; no stale/hidden targets after filtering. Preserve intersection of selected IDs with changed visible query results, clear incompatible selections when changing collections. Selection must be independent from note state.
- Selection, sort and view state tracked by stable UUIDs, not rows. Flush pending edits once before action/selection change or abort on failure; prevent accidentally acting on a different note. Single selected -> existing editor. Multiple selected -> editor content cannot be changed; display compact count/eligible actions rather than binding editor to arbitrary note. Return to appropriate single-note editor when one remains.
- Contextual command surface (keyboard/menu/context actions); no redundant labels or visible ineligible controls. Existing single-note actions preserved with labels and shortcut intent; avoid ambiguous invocation on multiple items. Do not show multi-note Reminder, Duplicate or Lock controls. Lock/completion not implemented in this release; whole-note completion deferred.

## 6. Batch operations (B05)
| Action | Eligible selection |
|---|---|
| Archive | active only |
| Restore from Archive | archived only, to active |
| Move to Trash | active/archived; retain original state for restore |
| Restore from Trash | trashed only; original active/archived state per note |
| Recolour | active/archived only; fixed nine-colour selector |
| Add/remove tag(s) | active/archived only; preserve unrelated tags and case-insensitive identity |
| Export Selected | selected notes in current view; explicit count, include archived/trashed only if deliberately selected |
| Permanently delete | trash only; explicit destructive confirmation with number |

- Archive/trash/restore/recolour/tag mutations are all-or-nothing single SQLite transactions; validate each selected UUID and eligibility in advance. No partial changes for incompatible mixed sets. Preserve UUID, note content/checklist state, other metadata, existing reminder semantics and pin rules except state-specific baseline behavior. Real user edits follow existing modified-date policy; a no-op does not rewrite note/timestamp. Never discard unsaved edits or silently delete. Show clear success/failure status and actual affected count; native confirmation of destructive actions, with cancellation no-op. User selects targets; no hidden/filter-scoped accidental mutations.
- Bulk pin/duplicate, completion, reminder editing, lock/unlock deferred; single-note pin/duplicate/reminder commands remain.
- Export Selected should reuse current readable export formatter, not invent a separate file format: single document or individual files, TXT/MD, native destination pickers, collision-safe names, atomic file operations, path traversal/symlink protection and safe failure handling. Existing Export All combined/individual functions unchanged, independent of selection. Keep JSON backup/restore and selected note exports. For multiple notes no arbitrary current-note export; explicit Selected command uses exactly selected IDs. On cancellation or export failure, no notes mutated and no arbitrary user file overwritten.

## 7. Technical and compatibility boundaries (T01)
- Storage schema remains 1; existing fields support all agreed 0.0.4 functions. No new database fields, destructive migration, schema/versioned backup changes or data-directory change. Preserve stable notes and timestamps. If schema change unexpectedly required, stop/specify rather than smuggle into scope.
- Separate store batch logic and deterministic sorting/count/query from GUI; use transactions, validate IDs and existing backup constraints; test without Qt. No proprietary code/artwork/resources, APK, decompiled bytecode, screenshots or secrets distributed. Existing app assets unchanged.
- Persist new preferences using validated existing QSettings backend (view, secondary sort, count visibility); support old values; maintain native appearance, theme setting and Window geometry. No changes to Qt or requirements dependency locations, no forced global stylesheet. Existing System mode, Light and Dark work unchanged.
- No new editor mode, full-note completion, calendar, note linking, scheduling, reminder background service, encryption, folders, rich formatting, backup automation or sync. These remain separately planned. Do not add placeholders for unsupported actions. Never claim archive/deletion date or account state without data.
- Preserve explicit native file import/export and all security validations from baseline. Application fully functional without network. No online settings entries. No tracking.

## 8. Documentation / packaging (D01)
Include original/current versions of all three functional evidence audits verbatim in application-internal mosayq_pad/docs/:
- Mosayq-Pad-0.0.3-ColorNote-functional-gap-audit.md
- Mosayq-Pad-0.0.3-ColorNote-functional-gap-audit-addendum.md (includes missing-link creation, 10-note selection and contextual Lock/Unlock)
- Mosayq-Pad-0.0.3-ColorNote-4.9.4-APK-analysis.md
- Mosayq-Pad-0.0.4-specification.md (this specification, preserved as approved intent)
- Add 0.0.4 validation/release record at launch after actual tests, not in advance.
Historical proposals in audits are evidence: current offline-only policy and approved scope supersede any outdated online feature proposals. Do not embed the APK/screenshots or proprietary artifacts. Carry docs forward in future source packages; include files in SOURCE_MANIFEST.sha256. Source archive retains exact root organization and suite-pythoine-component manifest, main.py launcher, LICENSE and README.md. Root README only version bump as user guardrail. Requirements remain in mosayq_pad/. Version in app/manifest/title etc consistently 0.0.4. Native source packaging, Pythoine identity, GitHub repo and official logo unchanged. No additional root files/directories.

## 9. Acceptance and release gate (Q01)
1. Fresh extraction, root layout and manifest hashes; no caches/pyc, secrets, test DBs, APKs/screenshots or unexpected root changes. README diff version only. All prior 0.0.3 72 tests rerun on final extracted archive (do not claim before executing).
2. New tests for each of four modes, labels/shortcuts, migration/persistence, content previews, theme, indicators, visible selection and keyboard behavior. Native desktop smoke test where available; honestly disclose platform limitations.
3. Synthetic data >=293 notes across all colours, both kinds, duplicates, empty notes, pins, states, archived and empty/pending/acknowledged reminders. Verify all counts under queries, five sorts, secondary order, deterministic ties, pinned-first and no writes during sort/view. Stress with larger collection if feasible; report actual measured results, no invented timing commitments.
4. Ctrl/Shift range/toggle/Select All, Esc, changed search/filter/navigation, switch between all view modes, unsaved note flush failure, mixed eligibility, no selection/edit ambiguity. Assert no hidden target changed.
5. Each batch action atomic; simulate failure/rollback and cancellation; original archived/active restoration, permanent trash delete confirmation, no-op timestamp stability. Verify add/remove tags and count refresh. Existing per-note actions unaffected.
6. Export Selected one document/individual TXT/MD; preserve exact IDs, content and completed items; duplicate/path-like titles, pre-existing destinations, cancelled and failed batch exports, archived/trash explicit selected scope. Existing all/current export and JSON backup roundtrip unchanged.
7. Fresh 0.0.3 profile/data test: open existing schema 1 DB, old backup remains readable and new batch data restores; old settings migrated; no corruption or loss. Run offline with network inaccessible; no internal network calls.
8. Exact release package naming and SHA-256 with independent validation. If launch requested, deliver Mosayq-Pad-0.0.4-source.zip, checksum and validation report only once distinct source ready; numeric version cannot be reused for a changed source.

## 10. Downstream scope (not authorised for implementation)
0.0.5: reader/editor, complete/uncomplete entire notes, advanced checklist operations/undo/Find.
0.0.6: central preferences, configurable colours, inline links/Wiki, missing-target creation/duplicate resolution, search history.
0.0.7: calendar/date associations, markers and date sorting.
0.0.8: recurrence/reminder engine and local desktop notification scheduling.
0.0.9: local automatic backup catalogue and recovery.
0.1.0: security after reviewing threat model, per-note lock/unlock and secure backups.
Later: optional local folders/formatting/print/spellcheck, user-authorized local backup import. No online features within this programme. Every version subject to explicit approval and validation.

## Decision requested
Approve 0.0.4 scope or specify adjustments. This archive contains only planning/audit documents. No source launch or code change has been made.
