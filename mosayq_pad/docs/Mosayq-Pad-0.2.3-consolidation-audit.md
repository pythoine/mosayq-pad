# Mosayq Pad 0.2.3 — Comprehensive consolidation and functional audit

30 December 2026 · Feature freeze · canonical 0.2.1 → 0.2.3

## 1. Provenance and approach

The exact 0.2.1 source ZIP SHA-256 is `df216324cecf2ae447088f2661bb05a9f5ec948bb16231cfdf6a2741b146366b`. Archive CRC and all 97 manifest entries verified. The rejected 0.2.2 rich-text line contributes no implementation, database change or dependencies. It is not repaired or reused. Schema 11 and portable JSON schema 11 remain canonical, with existing supported earlier migrations and explicit retired-schema-6 conversion. User testing starts in a fresh profile if desired; no restoration is required.

Methods: exact-parent complete suite on Qt5 and on real PyQt6, production source contract review, independent reproducible regressions, parent-created synthetic profile, real Qt actions and queued event delivery including subprocess crash/exit monitoring, compatibility tests, default/custom backups, scale measurements and final archive verification. This is not a proof of all possible input/failure sequences or native desktop behaviour. Test evidence distinguishes actual execution, simulated faults, source-level risks and pending platform checks. No real user data accessed.

Exact parent: 354/354 on PyQt5 5.15.11 / Qt 5.15.15, Python 3.13.5 (31.690 s); and 354/354 on PyQt6 6.12.2 / Qt runtime 6.12.1, Python 3.12.16 (26.525 s), Linux offscreen. Actual PyQt6 wheels were installed into isolated test environments, not into the delivered application. The final gate includes Qt 6.11.2, matching the Qt runtime reported during the failed rich-text experiment, and Qt 6.12.1. Fedora KDE Wayland, Windows, native tray/global-menu delivery and frozen binary testing are not claimed.

### Review inventory

| Source area | Contracts reviewed | Evidence |
|---|---|---|
| main.py, __init__.py, qt.py | CLI, identity, dependency fallback, actual binding and enum/exec/action compatibility | test_contract, test_hardening, real QApplication subprocess |
| app.py | Capture, autosave, focus, literal editor, native actions, layouts/browser/navigation, multi-selection, calendar, reminders, planning, export, shutdown | test_gui, test_autosave_layout, test_workflow, test_navigation_search, test_daily_organisation, test_consolidation_023 |
| storage.py, safety.py | Strict JSON/SQLite layout and transactions, stable IDs, schema checks, path constraints, rollback, imports/exports, atomic writes | test_storage, test_hardening, test_export, test_portable_durability, test_conversion, test_folders, actual same-schema profile |
| drafts.py | Checkpoint, resume/conflict, pending item, failed writes, retained journal | test_autosave_layout, test_consolidation, test_workflow, real process test |
| backups.py, backup_ui.py | Directory/point member checks, worker and policy, cancellation, publication, retention, independent recovery | test_backups, test_backup_reliability, test_portable_durability, actual parent-created and new points |
| calendar_ui.py, recurrence.py, recurrence_ui.py | Civil date navigation, date bounds, calendars, finite/skip/custom schedules, wall-time/DST and shared editors | test_calendar, test_rapid_reminders, test_extended_recurrence, test_daily_organisation, new date control/literal tooltip cases |
| knowledge.py, knowledge_ui.py, search_results.py | Unicode/offsets, literal links, binding identities, ambiguity, palette, validated JSON and search summaries | test_knowledge, test_navigation_search, new Unicode/JSON/literal tests |
| legacy_conversion.py | Explicit isolated conversion, safe refusal, no protection reintroduced | test_conversion; source contract unchanged |

Source review is risk-oriented, with static inspection and specific probes, not a blanket claim of a line-by-line formal verification. Prior decisions govern all fixes.

## 2. Findings and corrective disposition

| ID | Evidence / severity | Parent finding | Correction / qualification |
|---|---|---|---|
| C01 | Reproduced / medium data correctness | Actual clipboard Ctrl+A/Ctrl+V changed ordinary space to NBSP, but Qt toPlainText returned the same displayed string, so autosave silently discarded the edit. U+2028 soft-line and NBSP content were normalized even when newly entered; affected wiki-link keys too. | Use one native document plain-text extraction preserving NBSP and U+2028. All body capture, title, links, highlighting, find, live search and checkpoint paths use it. Regression: real key events, emoji/soft-line link persistence and metadata-only exact preservation. |
| C02 | Reproduced / medium data correctness | Checklist composer silently lost the same characters. Native getMultiLineText confirmation converted the stored item, even with no edit, changing NBSP and line separators. | Shared extraction for composer; use the same native QInputDialog with its native plain-text field, compare initial document and final text. Unchanged acceptance retains exact item text/ID; changed text retains NBSP/soft-line. Regression: actual Ctrl+Enter, real modal OK and edit. |
| C03 | Reproduced / low functional presentation | A valid custom colour name containing angle-bracket markup is interpreted by QLabel AutoText, and unescaped tooltip content can be interpreted as rich markup. | Explicit plain colour label, escaped tooltips with literal accessible data; calendar markers unchanged. |
| C04 | Reproduced / low boundary correctness | Qt's default minimum date clamps the shared recurrence editor's end/skip controls before custom range is applied. Year 0001 anchor loads as 1752-09-14 in controls not initialized again by an existing end rule. | Set date after setting supported range; no recurrence model change. Regression asserts exact date. |
| C05 | Reproduced / medium input integrity | JSON escaped lone surrogates were reported as valid by backup import validation even though SQLite UTF-8 cannot persist them. | Reject isolated surrogate code points in decoded strings/keys (including UTF-16 input). Legitimate paired escapes decode to one scalar and pass. Do not relax duplicate-member or schema checks. Optimized normal UTF-8 path after benchmark. |
| C06 | Boundary / high release gate | 0.2.2 demonstrated that passing Qt5 alone is not meaningful qualification for user Qt6. | Real primary Qt6 runtimes and explicit no-fallback check; real event-loop/subprocess qualification. No 0.2.2 code. Platform-specific desktop acceptance remains separate. |
| C07 | Positive contract checks | Schema 12 is not canonical and must not be opened, restored or downgraded. | Tested synthetic wrong-version database refusal with original bytes intact; no new conversion. |
| C08 | Positive contract checks | Draft durability across process interruption is essential for automatic save. | New process test drives actual app startup, real paste, checkpoint, deliberate immediate exit 43, restart and native Resume action, Ctrl+L and normal close; compare preserved exact Unicode and identity, released locks. |

Baseline targeted probes: original six tests reproduced five failures (C01 two, C03, C04, C05) and one existing correct contract. Two further native checklist probes reproduced both C02 failures under Qt 6.11.2. All seven failing assertions corrected; 11 new named tests include positive controls, accepted astral scalars, invalid UTF-16 escape refusal, future-schema byte integrity and real process-exit recovery. No existing named test removed or weakened.

Plain-text boundary: untouched note/item bodies retain original CRLF/CR/U+2029 exactly. A genuinely edited native document uses LF for paragraph/block boundaries; the native widget cannot distinguish original block delimiters after editing. NBSP and U+2028 soft breaks are now preserved. No claim of byte-for-byte preservation of all original line delimiters after a genuine text edit, no rich annotation store, and no editor rewrite.

### Historical consolidation reconciliation

- 0.1.2 F01/F06: durable publication/retention and verification state covered by backup/portable durability/backup reliability fault tests; prior 0.1.8 sticky-directory-cursor correction is unchanged and exercised by repeated Apply Policy. No warning suppression or member-list relaxation.
- F02/F03: unchanged alarm dialogue and unavailable zone handling covered in rapid/extended reminder tests. Actual DST gap/fold, finite schedules and calendar independence tested. Real OS timezone changes and DST tray delivery still need platform trials.
- F04: bounded backup capacity is a known operational limit. Still fail closed: do not delete/restore without required verified safety point. Large-profile format expansion requires explicit future scope; not falsely treated as unlimited capacity.
- F05/F07/F08: retired protection workflows are intentionally absent. Ordinary label/UUID binding and failed navigation/commit contracts remain covered. No encryption or authentication added back.
- F09: privacy guidance in backup manager states no encryption; native help/readme guarded. Root README changed only version.
- F10: differentiated startup failure and schema refusal remain; previous Windows writable-descriptor tests pass as simulations, not Windows execution.
- F11: worker-backed backup reads/writes, cancellation/failure paths covered; physical slow removable media and worst-case I/O wait are not qualified. No claim of interrupting an arbitrary blocked OS write.
- F12: primary Qt6 gate addressed by actual tests. Native Fedora KDE Wayland, Windows and frozen launch acceptance remain outstanding.

## 3. Whole-product capability and reference closure

Evidence comes from the existing ColorNote screenshot/APK gap documents and Microsoft To Do functional review in this docs folder, not current external app research. Static APK evidence is not proof of live behaviour or a demand to recreate proprietary UI. “Covered” below means code and representative automated evidence; not exhaustive native user acceptance.

| Capability | Mosayq canonical contract and evidence | Status |
|---|---|---|
| Text/checklist, colours including counts, editable palette/default | body-first automatic title, optional reader/edit, native coloured cards, literal text, checkbox progress; test_rapid_reminders, test_knowledge, test_workflow | Covered |
| Compact/Details/Grid/Large Grid, sort/filter, choice of density and startup screen | native modes, category counts, persistent split and sidebar position; test_navigation_search, test_gui, test_autosave_layout | Covered |
| Search history, search result types and snippet navigation | literal AND, casefold highlights, UUID and checklist identity, scoped filters, find; test_navigation_search, test_knowledge | Covered |
| Date association, calendar/month agenda, recurrence | date field independent of reminders and due date; civil date edge cases and exceptions; test_calendar, test_extended_recurrence | Covered |
| Reminder, all-day, timed, snooze, repeat and due list | local scheduler while app runs; native OS delivery not guaranteed when app is closed; test_rapid_reminders, test_extended_recurrence | Covered with native delivery pending |
| Archive/trash, complete/uncomplete, duplication | independent whole-note vs item state, pin and state restoration, exact bulk IDs; test_organisation, test_storage, test_workflow | Covered |
| Folders and grouped collections | shallow named groups, icons, Unfiled, moves and recovery point before removal; test_folders, test_daily_organisation | Covered |
| My Day/Important/Planned/Completed/Overdue | local virtual collections; optional due-today inclusion and hide-empty/complete policies; no auto carryover; test_my_day, test_planning, test_daily_organisation | Covered |
| Due dates distinct from reminder/calendar, recurrence | completion creates at most one new task, previous history retained, individual recurring edits, stop/finite semantics; test_daily_organisation | Covered |
| Sort/group/reverse and bulk action | ordered pin precedence; grouped headers not selectable; selected operations scope checked; test_daily_organisation, test_navigation_search | Covered |
| Internal links, ambiguity and create target | wiki labels, UUID binding, duplicate chooser, missing target flow, hand cursor and back/forward; test_knowledge, test_calendar | Covered |
| Local manual/automatic backup and recovery | full schema 11 JSON, default/custom verified points, truthful warnings, export scope and safe names; test_backup_reliability, test_backups, actual parent profile | Covered |
| Native appearance and help | system palette, native widgets/AppMenu, F1 documentation; removed application-owned themes except note colours; test_my_day, test_contract, test_navigation_search | Covered; actual KDE global menu pending |
| Rich text and printing/PDF | rejected 0.2.2; plain notes only | Intentionally excluded |
| Per-note lock/password, secured backup encryption | removed by user decision, explicit plain data | Intentionally excluded |
| Accounts, sync, shared tasks, premium features, flagged mail and attachments | outside offline app | Intentionally excluded |
| OS widgets, persistent status-bar notification/background service, lunar calendar, spelling suggestions, URL auto-handling beyond existing links, task promotion/carryover/extra metadata | mobile/platform-dependent, unapproved or not verified against current product direction | Not implemented; no implied obligation |
| Native Windows and KDE behaviour | appmenu/tray/window focus/file picker/packaged runtime | Requires actual platform acceptance |

## 4. Data safety and practical qualification

Exact-parent-generated 5-note profile: original identities, Unicode/CRLF/NBSP body, checked and unchecked items, UUID link, grouped/icon folder, empty group/folder, pinned, archived, trashed and completed records, My Day/importance, independent monthly calendar/deadline and finite snoozed alarm, pending journal. Copy reopened under 0.2.3 with exact records, palette, catalogue and resumable draft; no migration/snapshot. Original default and custom points both verified and independently recovered. On work copy, actual BackupManager Apply Policy was run twice in each destination (default not-due/not-due, custom created/not-due), no warning; manual point and independent recovery in both locations, exact data/folder catalogue. All four point fingerprints equal:

`7f496f44ba89ee73b48a3ffc2127b44ae89b7216decea075bbafc58d7fbf7d0b`

This is a synthetic fixture, including previous archived/trash state. No actual user's data accessed. Original points and original journal remained; copied draft explicitly classified before being cleared for policy testing. Independent runtime regression handles real resume.

Scale: GUI offscreen Qt6.12.1 at 0/1/300/3000 mixed synthetic notes, actual SQLite decode, four browse mode changes, search, calendar and edit/flush; no hangs/crashes. Initial recursive JSON scalar validation incurred material overhead; optimized ordinary valid JSON path. Interleaved isolated parser-only 3000-record median 16.21 ms parent vs 18.93 ms final algorithm (8 runs, variable ranges). GUI wall-clock samples varied significantly between runs; at 3000 notes latest sample parent vs stage: startup 336/492 ms; decode 188/251 ms; four mode switches 1617/1719 ms; search apply/clear 989/1063 ms; calendar enter/exit 542/413 ms; edit 256/238 ms. These are representative smoke measurements, not deterministic throughput/regression thresholds. Small extra validation cost is intentional; no unsupported speed claim. Heavy profiles and physical slow I/O remain worth native testing.

Reproduction:
- From source root: `QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s mosayq_pad/tests -v` (Python must import actual intended binding).
- `mosayq_pad/tests/qualification_023_profile.py`: run with PYTHONPATH set to the exact 0.2.1 source root, providing an unused absolute temporary directory and `seed`; run again with PYTHONPATH at 0.2.3 source root and `verify` against the same synthetic root using Qt6. The script is a manual qualification helper, not a user-profile tool.
- `QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python mosayq_pad/tests/qualification_023_benchmark.py` in a scratch extraction; for parent comparison use the same script and parent PYTHONPATH. Test data resides in temporary folders.
- See validation summary for exact final-archive run, changes, and manual native acceptance.

## 5. Disposition

Targeted correctness fixes and evidence-only consolidation, not a feature expansion. No version reuse, no 0.2.2 restoration/migration, no new runtime dependency, no theme or menu redesign. Retain historical docs including rejected password-era findings as historical—not current functionality. User desktop acceptance remains pending; no claim of full exhaustive correctness, native compositor qualification or physical power-loss testing.
