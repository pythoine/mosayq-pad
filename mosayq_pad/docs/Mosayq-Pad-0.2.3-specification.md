# Mosayq Pad 0.2.3 — Comprehensive consolidation and functional audit

**Proposed specification · 30 December 2026 · Awaiting launch authorisation**

**Repository:** https://github.com/pythoine/mosayq-pad · **Publisher:** brunonlinespace · GPLv3

## 1. Mandate and canonical lineage

Consolidation, not a feature release. Review the whole product and correct demonstrated defects and technical inconsistencies within the established offline functionality. Preserve the efficient desktop experience and native appearance. Do not introduce functionality merely because a reference application has it.

The user explicitly rejected 0.2.2 after the rich-text editing failure. Version 0.2.1 is canonical. Build 0.2.3 from the exact original 0.2.1 source (not from 0.2.2 and not by removing rich text from 0.2.2):

- Parent archive: Mosayq-Pad-0.2.1-source.zip
- SHA-256: df216324cecf2ae447088f2661bb05a9f5ec948bb16231cfdf6a2741b146366b
- Size: 1,790,848 bytes; 98 archived files; 97 manifest-covered files.
- At specification time, parent hash, archive CRC and all 97 manifest entries verified against the actual archive. Parent validation documented 354/354 passing Qt5-offscreen tests, also reproduced before 0.2.2 development.
- 0.2.2 remains a unique historical rejected source; do not modify or reissue either 0.2.1 or 0.2.2. No source from 0.2.2 is inherited. No schema 12, rich-text storage, formatting UI or labeled rich links.
- Retain database and portable JSON schema 11; no planned migration beyond existing supported historical upgrade paths. Any finding requiring a schema change must be separately raised and approved before implementation.
- 0.2.3 is not a data recovery or restoration release. The user elected a fresh test profile; do not write their previous app data, attempt to reverse schema 12, or provide a silent downgrade. Incompatible schema-12 input must be refused safely without modifying it. Preserve existing intentional isolated schema-6 conversion for supported unprotected inputs; do not resurrect the encryption feature.

**Deliverable at this stage:** specification only. No implementation, release archive or repository modification authorised by this document.

## 2. Evidence and audit method

Treat the complete exact-parent release as the test subject. Do not count historical test names alone as proof of a healthy desktop application. At implementation authorisation, before changing any behaviour:

1. Validate archive identity and all source-manifest entries. Extract a clean baseline. Record environment, binding, Qt runtime, Python, platform, display server and test command.
2. Inventory all implemented functionality, actions, shortcuts, settings, dialogs, persistence paths, data contracts, transaction boundaries and external effects. Inspect all production modules, including launcher, app.py, qt.py, storage.py, drafts.py, safety.py, backups.py, backup_ui.py, recurrence.py, recurrence_ui.py, calendar_ui.py, search_results.py, knowledge.py, knowledge_ui.py and legacy_conversion.py.
3. Run existing tests against the parent on actual PyQt6 whenever available, with further targeted probes on real UI event and asynchronous paths. Compare historical Qt5 results, but do not substitute Qt5 for Qt6.
4. Reconcile the earlier ColorNote screenshot/APK gap audits, Microsoft To Do functional review, 0.1.2 consolidation/Windows startup audits, 0.1.8 backup audit and all subsequently approved specifications up to 0.2.1. Treat each historical finding according to the current source, including intentional changes. Do not treat static APK hints as demonstrated behaviour.
5. Log findings with ID, severity, affected workflow, evidence/reproduction, actual and expected outcomes, fix or explicit disposition, regression test and retest result. Distinguish reproduced defects, source-level risks, qualified behaviour, untested combinations and deliberate exclusions. Prioritise data-loss/security/crash blockers, then functional correctness, then usability parity and maintainability. Scope corrections to evidence; no speculative redesign.
6. For each approved corrective change, reproduce or demonstrate the contract issue, test the failure, apply the smallest coherent fix, and prove the correction with regression coverage. Preserve existing named tests and assertions except evidence-justified fixture/contract corrections. Report before/after results, including any remaining limitations.

## 3. Functional audit matrix and acceptance contracts

| Work area | Required coverage and expected outcomes |
|---|---|
| Startup and identity | Direct root main.py launch, --version and --help, default/custom/new profile, existing current profile, clean shutdown and restart. Native dependency/import failure is reported safely. Check single-instance/concurrent-access behaviour where relevant, permissions and existing unsupported/corrupt input refusal; no overwrite or surprise profile relocation. |
| Core capture and editing | New note focuses body first; first suitable line supplies automatic title until manually overridden. Literal Unicode/multiline plain text, clipboard, undo/redo, note-level find, empty/new/cancel behaviour, body and title edits. Existing Read/Edit preference honoured. Normal transitions autosave without a confirmation prompt; real save failure leaves recoverable edits and blocks destructive navigation appropriately. |
| Checklists | Add/edit/remove/copy/reorder items, check/uncheck and existing item visibility/sorting policies, completed item preview. Whole-note completion remains independent; complete/uncomplete without accidentally checking all items, modifying checklists or hiding unrelated notes. |
| Browser and presentation | Grid, Large Grid, List, Details; side-by-side/stacked split, resizable splitters and persistence; categories sidebar left/right/hidden and stable top alignment even in empty views. Native palette and readable colour notes in light/dark; no new custom themes, no app-owned global stylesheet. No stale content, unintended selection, hidden notes selected, lost focus or clipped essential controls. |
| Native application menu | Preserve existing application menu and native global menu integration. All categories/settings and relevant actions reachable with sidebar hidden; menus reflect current note/view/selection/edit state. Preserve Ctrl+L, Ctrl+Tab/Ctrl+Shift+Tab, F9/Shift+F9 and all existing agreed shortcuts. Real keypress tests in focused editors, list/grid, dialogs; avoid focus traversal and action collisions. Do not redesign or remove AppMenu to compensate for KDE behaviour. |
| Note organisation | Colours and counts, tags, pin/unpin, archive/unarchive, trash/restore and permanent deletion, deletion confirmations and empty-trash safety; duplication, folders, Unfiled, shallow folder groups, native icons and grouping. Preserve identities, children, attributes, note counts and scopes across rename/move/remove/reopen. |
| Multi-selection | Ctrl/Shift select and range, Ctrl+A browser-only, Escape, selection anchors, correct counts, existing bulk actions, selected export, conflict/refusal for unsupported mixtures. Snapshot exact IDs and revalidate after confirmation, filtering, refresh and selection changes. Group headers are not selectable notes. No hidden records modified. |
| Search and internal links | Global search, filters, search history, result snippets, match navigation, tags/colour/folder scope and state visibility; note search and navigation history. Existing wiki-link parsing and UUID bindings, title rename, duplicate-title chooser, missing target create-text/create-checklist flow, intentional link opening, normal hand cursor, reader/edit navigation and safe restoration. Do not add rich labels, backlink systems or online fetching. |
| Calendar | Month and day navigation, selected date, marker colours/counts, note association, removal/dismiss, archive visibility. Date-only and repeating calendar events; leap/year/month edges, skipped occurrences, finite recurrence, timezone/local-day boundaries. Keep calendar assignments independent of task deadlines and alarms. |
| Reminders | Existing quick and exact settings, due lists, persistent/snoozed/dismissed state, repeated and finite alarms, tray interaction while the app is running, dismiss/skip, startup overdue handling, date/time changes and DST. No background daemon or implication of delivery when application is closed. Verify the actual OS notification interaction separately from simulated tests. |
| Planning and completion | My Day, Important, Planned/Completed and all existing smart categories; due-today inclusion option, hide empty categories, hide completed ordinary notes, date shortcuts and sort direction/pin precedence. Group List/Details by due date/folder/colour; calendar/grid/special views unaffected. Midnight/day rollover and time changes must not fabricate notes, incorrectly carry My Day or conflate completion, deadlines, calendar and alarms. |
| Recurring deadlines | Preserve 0.2.1 completion-driven rule: exactly one next eligible note, new UUID and fresh unchecked item IDs, predecessor intact, existing note data retained according to the canonical contract. No passive advancement, accidental duplicates, or automatic carryover; finite end, early/late completion, stop and undo/uncomplete semantics. Verify transaction rollback and re-entrancy/stale-confirmation protection, individual-only actions and link identities. |
| Import/export | Existing local text/Markdown import; current, selected and all readable exports (combined or individual), scope choices, safe portable names and collision handling; full-fidelity JSON import/export and collision remapping. Preserve original plain source and expected checklist notation, folders, groups, colours, flags and schedules. No rich document formats, PDF or printing. |
| Settings and experience | Preferences, state restoration and correct native widget styling. Check defaults, disabled/enabled states, empty screens, coherent action names, modal focus, error and cancellation paths. Preserve the approved logo, presentation layout and shortcuts. Improve only demonstrated defects; no visual overhaul. |

Audit both success and invalid/empty/failure cases; representative cross-workflow journeys (capture → autosave → category switch → search → edit → archive → restore → export; checklist → recurring due date → complete → successor → backup → recover). Test app behaviour with non-ASCII, long and duplicate titles, notes with newlines/special characters, populated and empty collections. All expected semantics come from canonical specifications and source, not an indistinguishable recreation of either reference application.

## 4. Data integrity, backups and portability (critical)

Prior verified backup fix (0.1.8) is protected. The user confirmed that correction worked; validate the real controller again, not just backup writer tests.

- Keep schema 11 and exact current record/folder/group/attribute/recurrence contracts. Test round-trip losslessness of representative data including empty groups, checked items, UUID links, independent time fields and archived/trashed records. Exercise existing supported historical schema migration and backup verification; keep original legacy fingerprints, manifests, catalogues and pre-upgrade snapshots intact. Unsupported/untrusted inputs refuse rather than coerce data away.
- Examine SQLite transactions, atomic logical mutations, rollback, foreign-key/reference consistency, draft journal checkpoints, autosave, optimistic conflict handling, startup recovery, shutdown and fallback errors. Reproduce abrupt-process-exit before/after checkpoint and commit; ensure recovery does not duplicate or lose content. Do not claim physical power-loss guarantees not tested.
- Run actual default and custom backup-destination flows, Apply Policy repeatedly, scheduled/manual recovery points, reopen and verify, and restore both into separate unused directories. A healthy point clears genuine Needs Attention; damaged/missing/unexpected files continue to cause truthful failure. No warning suppression, loosening manifest checks, ignoring errors or deleting old points to hide failure.
- Exercise missing/read-only/unavailable destination, insufficient space or simulated write error, publication interrupted at important phases, damaged data, path traversal and unsafe paths, stale state and failed restore/import. Tests use isolated synthetic profiles only and must distinguish simulated failure from physical tests. Backup/restore operations must not overwrite unrelated files. Preserve recovery options and feedback.
- Test the current schema-11 source with an actual profile produced by exact 0.2.1, not only fabricated fixtures; compare all meaningful records, catalogues, settings, backup fingerprints and recoverable draft state before and after 0.2.3. No forced migration, reset or destructive data cleanup.

Testing fresh is optional for the user and does not excuse failure to open a valid canonical profile. Safe isolated launch from extracted source:
```bash
python main.py --data-dir "$HOME/mosayq-test-023-$(date +%Y%m%d-%H%M%S)"
```
Choose an unused path and never point this test at a rejected schema-12 profile. Existing default location on Linux is `$XDG_DATA_HOME/brunonlinespace/mosayq-pad` (or `~/.local/share/brunonlinespace/mosayq-pad` when unset). Do not remove it just to test. Default profile migration from a legacy mosaic-pad location is an existing behaviour; explicit --data-dir avoids that route. Nothing is restored automatically from the rejected experiment.

## 5. Technical and native-Qt qualification

The decisive lesson from 0.2.2 is that its 378 passing Qt5-offscreen tests did not protect the actual user Qt6 desktop from a crash. Exact cause of that rejected experiment is not established by the passing tests and is not to be pursued by reintroducing its code.

- Primary runtime is actual PyQt6 according to the unchanged existing dependency PyQt6>=6.5,<7. Retain existing PyQt5 compatibility unless a concrete blocker requires separate approval. Record exact binding, Qt runtime and Python versions in validation. The preparation environment presently exposes PyQt5 through /usr/bin/python3, not PyQt6; do not mislabel this.
- Audit Qt5/Qt6 differences in enum/flag types, native actions and signal signatures, overloads, event types and event filters, shortcuts, models/selection, document/cursor/clipboard interactions, dialog lifecycle and object ownership, timers and tray. Investigate exceptions propagating from GUI slots or callbacks that could terminate the app; prevent crashes by addressing the specific contracts and report errors truthfully, not suppressing exceptions globally.
- Test actual UI actions using Qt event dispatch, not just directly calling methods. Add targeted event-loop regression tests with bounded subprocess exit-code/crash/traceback monitoring for relevant sequences. No fatal errors, uncaught callback exceptions, silent loss of note content or stuck state. Do not add a blanket process-level exception swallow.
- Full inherited and new suites must run under PyQt6 with explicit binding verification (no silent Qt5 fallback); also run retained Qt5 suite where available. Offscreen Qt6 verifies real binding/API behaviour, not native compositor integration. Native testing should include Fedora/KDE Plasma/Wayland, system light/dark palette and native global menu, plus Windows desktop/frozen launch if available. Clearly distinguish performed tests from pending manual platform acceptance. No changes to supported platforms through implication.
- If real Qt6 qualification cannot be performed, stop before source issuance, report the blocker and arrange an explicit alternative with the user. A prior Qt5 pass, static inspection or simulated palette cannot satisfy the gate. A user-approved diagnostic candidate, if needed, must have unambiguous identity and cannot be silently treated as a qualified release or reused after code changes. Native platform acceptance remains separately pending until actual native trials are recorded.
- Check resource lifecycle, transaction/resource cleanup, cancellation, stale timers, file handles and repeated open/close/navigation. Profile ordinary database/search/list/filter/calendar startup and editing at synthetic 0, 1, approximately 300 and 3,000 notes, with test environment and timings, and compare against 0.2.1 on the same platform. Investigate material regressions, repeated excessive work or UI stalls with evidence; no arbitrary speed claims or architecture rewrite.
- Verify standalone offline operation, including network-denied test execution where feasible. No runtime connections, accounts, cloud services, telemetry, external JS/assets or new runtime dependencies. No changes to native app theming except targeted fixes protecting existing note colours and legibility.

## 6. Closure of reference-app roadmap

Produce an updated capability matrix grounded in original ColorNote screenshot/APK and Microsoft To Do functional review files already bundled in docs. Cross-link each existing contract to tests and findings, record implemented/partially qualified/intentionally excluded/not applicable/unverified separately. Confirm the original offline roadmap (folders and collections, search/result presentation, extended reminders and recurrence, daily planning and task organisation) against current code instead of reopening it indiscriminately.

Explicitly excluded indefinitely unless the user later changes the product direction:

- Rich text, printing and PDF export (rejected/postponed by user).
- Password-protected notes, encryption and external crypto dependencies (removed earlier by deliberate decision).
- Online sync, account features, sharing services, premium or monetisation models, background cloud/notification services.
- Additional knowledge-management, task-dependency, automatic carryover, deep folder hierarchy, or other speculative features beyond the approved baseline.
- Copying proprietary assets or visual interfaces of reference applications; keep Mosayq Pad's own identity, original assets and desktop-native workflow.

Remaining legitimate gaps or desirable enhancements belong in a separate follow-up proposal, not unapproved changes in this iteration. No obligation to implement every reference capability.

## 7. Packaging and documentation

Keep canonical Pythoine structure, original app name and logo, app menu, publisher, license and repository identity. Root main.py, README.md, LICENSE, suite-pythoine-component.json and mosayq_pad/ package layout unchanged. Requirements remain inside mosayq_pad/; no dependency additions. Root README version only. Keep existing audits, guidance and historical specs under mosayq_pad/docs/. No external dependencies or bundler work unless essential to a reproduced in-scope defect and separately agreed.

New records to include under docs:
1. This approved 0.2.3 specification.
2. A comprehensive functional and technical audit report: baseline lineage, source scope, evidence-led capability matrix, findings/dispositions, reproducible probes and limitations.
3. Validation summary and concise manual acceptance checklist for actual Fedora/KDE/Wayland and Windows as appropriate, documenting pending checks.

If implementation is authorised, deliver Mosayq-Pad-0.2.3-source.zip, matching SHA-256 and validation report. Update version identifiers consistently; regenerate complete package-level SOURCE_MANIFEST.sha256. Fresh-extract and verify archive CRC, every manifest entry, structure, version CLI and full runtime test suite. No __pycache__, .pyc, test-generated databases/exports, unneeded secret/private files or intermediate working files in source. Ensure pristine exact parent retained and identify changed/new/removed files with rationale; no opportunistic README, icon, dependency or unrelated edits. Audit documents must distinguish historical 0.2.2 rejection from implemented 0.2.3 scope.

## 8. Release gates and disposition

| Gate | Required outcome |
|---|---|
| Canonical provenance | Exact 0.2.1 parent verified, no 0.2.2 code carried forward, schema 11 retained. |
| Existing feature contracts | Inherited 354 named cases retained, pass on real Qt6, all approved new regression cases pass; evidence of complete functional audit and explicit limitations. |
| Data safety | No unresolved data loss, corruption, startup crash, backup/recovery failure or destructive unsafe behaviour; both destination policies and canonical-profile/fresh-profile workflows qualified. |
| Native runtime | Actual PyQt6 gate mandatory; real UI events and exit monitoring. Record real native environment checks separately; no claim of Fedora/Windows qualification if unavailable. |
| Scope | Only verified corrections, tests, audit/documentation, release metadata. No rich text, PDF/print, password, online features, custom themes or new product capabilities. |
| Packaging | Exact final source ZIP validated, cache-free, version and SHA-256 correct, manifest complete; final extraction tested. |
| User acceptance | Source issuance only after qualification. Explicit user desktop validation remains separate from issuance. Any unresolved problem affecting an agreed core workflow blocks release rather than being disguised as acceptable. |

**Decision requested:** authorise implementation of 0.2.3 on this scope. No code changes, launch or release yet. Future feature planning should be informed by the comprehensive audit only after this consolidation is complete.
