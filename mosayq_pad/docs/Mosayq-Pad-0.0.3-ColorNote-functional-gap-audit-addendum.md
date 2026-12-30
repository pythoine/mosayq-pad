# Mosayq Pad 0.0.3 — ColorNote functional gap audit, addendum
27 December 2026 | Read-only study | Proposed revisions, not a source release

## Scope
This extends the initial functional gap audit (17 screenshots) with all 20 screenshots in colornote2.zip and the four individually supplied screenshots at 09:16 (24 additional), plus two further screenshots at 09:43 and 09:44 (26 additional, 43 total). Exact baseline remains Mosayq-Pad-0.0.3-source.zip, SHA-256 da20c702e3a13941dfca9c09df9ed2af385b2801cb3b93d237843dcca9a4ea75. Source inspected, no code changed or runtime tests performed. Personal contents and account details omitted. This document records functional evidence for an independent Linux implementation, not a proprietary UI or internal-code reconstruction.

## New screenshot register
All filenames use Screenshot_20261227_ prefix and _com.socialnmobile.dictapps.notepad.color.note.jpg suffix.

| Timestamp | Observed evidence | Limit |
|---|---|---|
| 091128 | Checklist reading mode with per-row status/actions and strike-through | Per-row menu not opened |
| 091135 | Checklist menu: List, Send, Reminder, Find, Lock, Archive, Delete | Exact send/lock behavior unknown |
| 091137 | Checklist List menu: Sort by status, Sort alphabetically, Check all items, Uncheck all items, Remove checked items | Whether sort is persistent or presentation-only unknown |
| 091153 | Coloured note-reference-like labels and note icons in checklist reading mode | Tap/navigation/result not shown |
| 091156 | Edit mode presents literal double-bracket references, add/delete/reorder, multiline items, undo/redo controls | Undo scope unknown |
| 091228 | Premium Features advertises Folders, Text formatting, Icons, Grammar & spelling | Advertised, not exercised |
| 091234 | Premium advertises Grammar & spelling, Writing assistant, Generate checklist items; calendar icon example | Advertised, not exercised |
| 091244 | New text note in edit mode: editable title, colour, ruled content, undo/redo | Automatic title generation unverified |
| 091248 | New note edit menu: Reminder, Send, Lock, Discard | Existing-note rollback not demonstrated; Discard is seen for new draft |
| 091306 | Saved test text note in reading mode; title, relative and absolute timestamps, edit action | Exact title derivation and save lifecycle unverified |
| 091310 | Text note menu: Check, Send, Reminder, Find, Lock, Archive, Delete | Check semantics further confirmed by subsequent screenshot |
| 091316 | Text note title/body subdued after Check | Exact completed styling not necessary to reproduce |
| 091321 | Selection mode with 1/291 count, selection control, archive/delete/colour/reminder/More | More than one selection not illustrated, count/control strongly indicate batch mode |
| 091331 | Selection More: Uncheck, Duplicate, Pin to the top, Send, Lock | Multi-note semantics for each action unverified |
| 091357 | Default Screen choices Notes and Calendar | No other choices confirmed |
| 091405 | Light appearance in More | Theme label not shown |
| 091413 | Pastel tinted grid cards in light appearance | Exact named theme unconfirmed |
| 091420 | Stronger colour fills in light grid | Exact named theme unconfirmed |
| 091426 | Dark cards with colour accent and dimmed completed text note | Exact named theme unconfirmed |
| 091431 | Dark grid variation | Exact named theme unconfirmed |
| 091631 | Reminder Type None; quick settings Pin to status bar, Remind me today, 15 minutes, 30 minutes; Clear/Cancel/Done | Other types, today alert semantics, persistence outside process, actual OS schedule unconfirmed |
| 091645 | Calendar scheduling dialog: Type Date, Today, selected calendar date, Repetition One-time event dropdown, Dismiss/Cancel/Done | Other recurrence options, Dismiss semantics, shared or independent reminder model unknown |
| 091648 | Saved note reading mode with visible assigned calendar date and status dot | Dot meaning unknown |
| 091650 | Calendar with selected day and tiny note-colour marker on it | Multiple markers, click agenda behavior not shown |
| 094310 | Link to existing note, visibly formatted URL and missing-note reference with Add Text/Checklist dialog, confirmed by user | Matching multiple existing titles and exact title prefill not shown |
| 094400 | 10/293 selected in grid; Archive, Delete, Color enabled; Reminder and More disabled | Other batch action combinations, select-control semantics, execution/confirmation not shown |

## Corrections/extensions to original audit
- Double-bracket links were previously only a literal-text hypothesis. The reading/edit screenshots establish special internal-reference presentation. The further screenshot and user account confirm creation-on-demand for a missing target: choosing Text or Checklist. Existing target matching, multiple-title ambiguity, deleted targets and renames still need tests.
- Whole-text-note completion is established separately from checklist completion, pin, archive, trash. Uncheck is visible in selection More.
- Distinct reader/editor, Find within note, Send, Lock, Discard action, relative+absolute timestamps, explicit edit/finish controls are present. The Discard screenshot is a new draft, so existing-note undo/rollback semantics are not proven. A separate safe reader/edit/cancel workflow is our proposal.
- Checklist status/alphabetical sorting, bulk check/uncheck and remove checked are confirmed. Long/multiline entries and reorder/remove controls are visible; actual drag gesture is not proven. Checklists can contain reference-like links.
- Selection mode is now conclusively demonstrated (10/293 notes selected); Archive, Delete and Color enabled, Reminder and More disabled. Exact execution and mixed-state behavior remain unknown.
- Calendar has date association visible in note, tiny colour marker on selected day, date scheduler with Today and Repetition. Calendar and reminders expose separate named dialogs, but shared underlying state is unknown. Repetition control is confirmed, choices beyond One-time event not shown.
- Quick reminder presets and persistent-status notification request are confirmed labels; today semantics, persistence, notification permissions and snooze/recurrence are unverified.
- Per-note Lock action is confirmed; encryption/authentication behavior is not. Master-password setting was shown in batch 1.
- Premium page advertises folders, formatting (H1/H2, link, colour/highlighting-like and B/I/U controls), calendar icons, grammar/spelling, AI writing assistant and checklist generation. These are advertised features, not exercised. Do not assume exact format or implement AI automatically.
- Theme differences visible: pastel/stronger light colour fills and dark accent treatments. Preserve existing System awareness and user-defined palette contrast. The captions do not establish which specific screenshots correspond to named Soft/Default options.

## Independent desktop functional proposal and 0.0.3 impact

| Area | Current baseline | Proposed outcome |
|---|---|---|
| Internal links | Plain text; no parsing or navigation | Resolve bracket syntax to stable UUIDs, visible missing/ambiguous targets, explicit creation/link selection, keyboard nav/back, preserve literal text in readable export; backup relationship data if used |
| Note completion | Note has no whole-note completed field; checklist items have done booleans | Independent completed status, reversible check/uncheck, clear display; not archive, delete, pin or security; define applicability for checklists separately |
| Reading/editing | NoteEditor widgets editable except trash; debounced automatic save | Optional/readable view with explicit Edit; checklist quick check and link navigation without accidental text edits; guard unsaved drafts, preserve existing autosave unless agreed; explicit discard semantics with confirmation |
| Find/send | Global search only; export text/Markdown/JSON present | In-note find, next/previous, case control; safe copy/share via clipboard or portable export instead of Android intents |
| Checklist | Single-line QLineEdit input, QListWidget single-line value editor, checkbox and move buttons; multiline storage possible | Real multiline item edit/wrapping, reorder, sort status/alphabetical, check/uncheck all, remove completed, keyboard actions; checklist undo/redo transactional and item identity retained |
| Undo/redo | Qt text widgets provide native editing undo where available, no coordinated checklist undo | Explicit actions, per-note undo scopes, avoid resetting history on autosave/refresh; no cross-note undo |
| Batch | QListWidget single selection; current-note mutation handlers | Conventional keyboard selection (Ctrl+A select all, Ctrl+Click and Shift+Click), scoped selection count, batch colour/tag, completion/pin/archive/trash/duplicate/export; transaction and mixed-state eligibility; no destructive silent action |
| Note timestamps | Edited absolute footer | Optional relative alongside absolute created/modified; calendar date badge distinct |
| Calendar | No note date field | Date-only associations with coloured markers, selected-day notes, create/reschedule/unassign; recurrence data designed with event occurrences and exceptions; no duplicated note records |
| Reminders | One UTC instant and acknowledged flag; timer in open app | Quick presets (today, 15/30 minutes), explicit date/time/all-day, separate tray/persistent attention from note list pin, overdue/acknowledge/clear; support recurrence only once exact policy agreed and tested; don't promise notification survives exit without service |
| Security | Plain SQLite/JSON, no lock | Distinguish per-note access lock vs encrypted at-rest content vs secure backup; protected previews/search/export/notifications, explicit unlock/re-authentication; vetted crypto only |
| Folders | Tags and colours, independent | Optional folder model (stable IDs, parent relationships if needed, counts, safe rename/move/reassignment, preserve tags/colours), later |
| Formatting | Plain text | Explicit, interoperable optional rich text/Markdown design later; do not silently change existing text storage or export |
| Icons | No calendar/note icons | Optional local icons/emoji metadata; separate from colour, platform accessibility |
| AI | No AI | Do not add by default; privacy/offline-first remains governing |

## Important engineering decisions
Source data uses JSON payloads in SQLite schema 1, with version-validated backups; whole-note completion, links with stable targets, date association, repeat rules, custom colours, folders and encryption all require planned schema evolution. New fields must survive backup/restore, duplicate, import/export, archive/trash and migration. Legacy v1 notes remain readable. New completion flag must default safely to incomplete. Do not update content modification timestamp for mere selection or browsing. For batch mutations validate and commit atomically, confirm deletion, protect locked/trash data. Undo/redo should be isolated per note; checklist sorting must not lose completion status or unexpectedly destroy manually ordered lists. Date values are calendar dates (not UTC-midnight timestamps), while timed reminders must have a defined zone and daylight-saving policy. Acknowledging a notification must not silently delete a date association or mark a note completed. Recurrence should preserve original note identity; distinguish event occurrence state from note state. User should explicitly choose whether app exit stops notification service.

## Revised proposed roadmap (not approved)
The new findings raise ordinary reading/editing, checklist and internal links above calendar and preferences. Proposed versions only, with strictly advancing numeric source identifiers if issued.

| Version | Focus |
|---|---|
| 0.0.4 | Organisation: four browsing modes, colour counts and extra sorts; multi-select/batch actions for supported existing states and fields |
| 0.0.5 | Note workflow: read/edit safety and discard policy, whole-note completion, multiline checklist, checklist bulk and sorting, in-note Find, undo/redo |
| 0.0.6 | Knowledge organisation: internal note links, navigation and safe resolver; central settings, defaults and editable colour management, search history |
| 0.0.7 | Calendar: date associations, markers, selected day, first weekday, reschedule/unassign; recurrence-capable data contract with explicit policy |
| 0.0.8 | Reminder engine: quick presets, all-day and timed reminders, recurrence if agreed, pending/overdue/dismiss/clear, desktop tray/notification integration with honest limits |
| 0.0.9 | Reliable automatic local backup, retention, verification, recovery |
| 0.1.0 | Security scope agreed first: per-note lock and secure backup/at-rest protection as specified; independent security review |
| Later | Folders, formatting, icons, offline spelling, optional desktop stickies and opt-in sync; AI only by explicit request |

Each version may be split if scope needs it, never reuse a version after code changes. Existing identity, README guardrails, Qt system-awareness and Pythoine packaging protected.

## Remaining investigation
Most valuable screenshots or experiments: open an existing internal link and inspect genuinely ambiguous references (multiple existing title matches); open row menu; inspect recurrence and Reminder Type dropdowns and Dismiss effect; open colour pencil; examine Text editor, Checklist editor and Auto link submenus; verify title generation and Discard behavior with test notes; inspect on-device backup/lock with non-sensitive demo data. Test multi-selection, sort/order preservation and calendar marker behavior with multiple notes. Not necessary to disclose passwords, note contents or account data.

## Further confirmed behavior (09:43–09:44)
- Missing internal target: offer creation of a text note or checklist rather than silently creating it. User calls this ambiguous; distinguish zero matches from multiple matching titles. Existing target opens normally as proposed; for multiple existing matches offer a resolver or new-note option, not arbitrary selection. Pre-fill title from link text and bind to the new stable UUID after successful creation, if accepted; Cancel must not create anything. Preserve literal source text and link bindings through rename, export and backup.
- Selection: 10 of 293 notes, highlighted cards. In that selection Archive, Delete and Color are enabled; Reminder and More are disabled. Prior single-selection menu is not evidence that the same actions work in batch. Native Ctrl+Click, Shift+Click, Ctrl+A (visible scope) and Escape are proposed. Hide unsuitable actions, show selected count, confirm destructive action, use atomic transactions and preserve selection across view modes. Bulk tags/export are independent proposed enhancements.
- URL autolink presentation is also demonstrated in the note reading screen. Safe explicit opening via native browser is proposed; no automatic launch.
- Roadmap remains 0.0.4 for organisation/batch actions and 0.0.6 for internal links/creation on demand. No source change.

## Further user-confirmed lock behavior
- When the note is unlocked its menu contains Lock; once locked the same menu position changes to Unlock. This is a contextual state-dependent command, not two simultaneously displayed commands. User-confirmed, not independently exercised.
- Proposed Mosayq behavior: authorize actual unlock before exposing protected note content, update every action/indicator after successful state transition, keep locked content out of unauthorized preview/search/export/notification paths, and define credential/encryption/recovery model before issuing security features. The reversible menu label is a UI requirement and does not establish at-rest encryption in the reference. Proposed security milestone 0.1.0.
