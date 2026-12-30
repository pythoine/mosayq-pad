# Mosayq Pad — static analysis of ColorNote 4.9.4 APK
27 December 2026 | Technical evidence and independent implementation roadmap | No source release

## 1. Input, provenance and method

- Supplied file: ColorNote_Notepad_Notes_4.9.4_APKPure.apk.
- Exact size: 6,354,816 bytes. SHA-256: 5dd441a42beea372eefea1851a5f1c8aec6be56ef855de44a6dbe4b56cbfbfa6.
- Manifest package com.socialnmobile.dictapps.notepad.color.note; version name 4.9.4; version code 2104940; minimum SDK 21; target SDK 36; compile SDK 36.
- ZIP CRC validation: PASS, 1,571 entries. Two DEX files, both internal SHA-1 and Adler-32 checks PASS. An APK signing block and signature-related entries exist; no independent signing-certificate provenance verification and no claim this third-party-distributed APK is an official, unaltered build.
- Compare against the previous 43-screenshot evidence, including the latest functional gap audit and addendum; read their current Library versions. Exact prior Mosayq Pad 0.0.3 source archive SHA-256 da20c702e3a13941dfca9c09df9ed2af385b2801cb3b93d237843dcca9a4ea75. Checked the existing extracted 0.0.3 source manifest and inspected storage.py; all listed hashes matched.
- Static inspection only using local, purpose-built binary XML/Android resource-table and DEX metadata/instruction parsers. No installation, execution, network requests, account access, authentication bypass, proprietary application code or asset reuse. Temporary analysis intermediates are not deliverables. No credentials, internal service URLs, tokens, full resource dumps, SQL schema or proprietary program code reproduced in this report.
- Distinguish C = compiled code-body literal reference or SQL string reference; M = structured manifest/menu/preference/resource declaration; S = screenshot/user-confirmed; H = heuristic (identifier or bundled library only). C supports actual code presence but is not proof of reachable behavior, entitlement or correctness. No runtime feature tests. Resource parser omitted complex entries except separately decoded arrays and plurals, and did not fully reconstruct every resource variant. DEX instruction scan is not full decompilation or control-flow analysis.

## 2. Architecture and integrity statistics

| Metric | Observed |
|---|---|
| APK ZIP entries | 1,571, including 1,446 res/ entries |
| DEX files | 2 |
| DEX class definitions | 9,610 + 546 = 10,156, includes third-party libraries and obfuscated code |
| Classes named within primary ColorNote package | 310; not total proprietary implementation, because many classes are obfuscated |
| DEX method references | 60,828 + 5,311 = 66,139 (reference counts per DEX, not unique code implementations) |
| Method bodies scanned | 56,204; zero unknown/truncated opcodes encountered by local decoder |
| Distinct simple string resource IDs | 763, including dependencies; many localized variants |
| Distinct layout/menu resource IDs | 252 layouts, 18 menus |
| CPU native library directory | No lib/ entries observed |
| Manifest components | Application, note/search/editor/settings, calendar/today navigation, backup, local provider, widgets, share/print, reminders, sync, account, job services and third-party SDK components |

AndroidX, WorkManager, Google Play services, Firebase, Facebook integration and billing artifacts are bundled. These are packaging/dependency facts, not proof of endpoint use or data collection. They do not need to be ported into independent Qt desktop software.

## 3. Newly established capabilities and configuration

| Feature | APK evidence | Implication for Mosayq Pad |
|---|---|---|
| Four browse modes | Labels M + S | List, Details, Grid, Large Grid |
| Sort order | Default-sort array M; code references to calendar/deleted sorts C | Existing edit/create/title sorts, add colour/reminder. Calendar date and deletion date sorts also exist in code; contextual availability to verify. Retain pinned-first policy explicitly |
| Intra-colour sort | Two choices M: last edited, alphabetical | Secondary sort when grouped by colour |
| Default screen | Notes/Calendar arrays M/C, premium array also Folders | Add startup view preference after calendar/folders exist |
| Font scale | Five qualitative presets Tiny through Huge M; numeric values vary by configuration | Independently map to Qt/system font scale, no literal mobile point conversion |
| List height | Normal, Small, Tiny M | Configurable compact/normal density and/or independently designed comfortable setting |
| Colour settings | Selector, colour picker, background selector declarations M; picker C | Existing colour count/selector evidence S. Actual rename/category editing semantics remain unverified; configurable categories still proposed independently |
| Multi-selection | Select all and range in compiled menu and code C, screenshot 10/293 S | Native Ctrl/Shift, visible count, scoped Select All, hide ineligible actions; transactional batch archive/trash/recolour |
| Checklist row controls | Compiled read-mode context menu M/C: Edit, Remove, Insert below, copy, web/commercial search; edit mode Insert below and Copy | Core item editing, insert-at-position, copy, safe explicit web search if desired. Do not add shopping platform promotion |
| Checklist completion/sorting | Check/uncheck all, remove checked, status/alphabetical sorting M/C; automatic status sort and drag/drop preferences M; defaults auto-sort off, drag enabled | Multiline editing, stable item identity/manual order, optional auto-sort, bulk actions and undo |
| Read/edit/discard | Menu resources and code references to revert C, screenshots S; tutorial suggests back saves | Distinct modes, explicit finish/revert policy while retaining existing autosave unless agreed |
| Note title | Edit-title switch M, default enabled | Configurable title field; automatic naming details unverified |
| Find within note | In-note search layout and menu M/S | Find next/previous, case options |
| Internal links | Wiki preferences explicitly bracket markup M, enabled by default, wiki-word auto-link off; S confirms missing target offers Text/Checklist | Stable UUID target design; create if missing, choose if ambiguous, no silent creation, external URL opening distinct |
| URL/telephone linking | Auto-link setting and phone-number format arrays M | Safe external URL opening; optional phone recognition only if desired; do not use mobile-specific patterns as exact desktop spec |
| Correction suggestions | Keyboard suggestions preference M; promotional Grammar & spelling/AI resources M | Distinguish basic offline spell suggestions from paid AI. No remote AI by default |
| Note completion | Check/Uncheck menus M/S | Whole-note state independent of pin/lock/archive/trash |
| Contextual locking | Separate Lock/Unlock menu refs C; user confirms same menu slot S | Same action slot, authentication before content |
| Reading timestamps | Creation/modification labels M, timestamp popup layout, S | Show both, relative display optional; preserve semantic change times |
| Sending/printing | Dedicated clipboard, attachment and printer activities M; SEND plain text and VIEW text/plain and text/html routes M | Copy, export, optional native print/PDF, desktop share/import routes; do not assume all formats supported by ColorNote backup import |
| Local backup management | Backup list/context menu M/C: view, restore, delete, send; import/clear saved data M/C | Snapshot catalogue, inspect/restore/copy/export/import compatible user backups, cleanup policy |
| Folder management | Folder selection/move/icon/name layouts M; folder-move resource C, folder field in notes DDL C | Optional folders with stable IDs and non-destructive moves; folder hierarchy not established |
| Rich formatting/icons | Premium text formatting controls for headings, emphasis, strike, hyperlink, highlighting; icon picker resources M | Optional interoperable formatting and note/calendar icons; actual entitlement/format not tested |
| Sync conflict resolution | Conflict UI strings/layout M, conflict resources C; UUID, revisions, dirty/staged states referenced DDL C | Offline-first revisions and explicit conflict handling if sync is later commissioned |
| Usage/diagnostics | Preference in settings defaults to true M; bundled analytics-related SDKs H | Mosayq should remain local, no telemetry by default |
| Help | About, privacy, translations, license listing and step-by-step tutorial M | Native Help, retain user identity and applicable licence notices; no copied promotional text |

## 4. Scheduling evidence

Reminder choices from compiled array: none, all-day, time alarm and status-bar pin. Separate calendar type array: date and time. Duration list (resource arrays referenced in code): 5, 10, 15, 20, 25, 30 and 45 minutes; 1, 2, 3, 6, 12 and 24 hours. Exact UI use of this list was not exercised (do not assume all are snooze options). Screenshot quick presets Today, 15 minutes, 30 minutes confirmed.

Recurrence resources with actual literal references in decoded method bodies:
- One-time, daily, weekday-only, weekly, biweekly.
- Monthly by date, monthly by ordinal weekday (first/second/third/fourth/last resource labels).
- Yearly and lunar-year recurrence.
- Repetition ending controls, including no end; next-occurrence scheduling and overdue/not-current occurrence handling described by resources. Other end choices/exception rules need runtime qualification.
- Code references confirmation when archiving notes with reminders and when completing a note with a reminder; an explicit distinction between note completion and reminder dismissal is required.

Manifest has boot/time-zone/date/exact-alarm permission-change receiver declarations, separate day/time reminder receiver, boot and renewal jobs, local backup service, daily sync and background services; notifications/exact alarms/foreground processing/boot/network permissions declared. Android widget types include note sticky variants and Today widget with count/transparency preferences (0–90% in ten-point increments). This is architecture evidence, not a promise that any reminder fires under every OS policy.

For Mosayq: define date-only versus local timed values, timezone and DST behavior, event occurrence/series identity, separate notification acknowledgment and whole-note completion, explicit user control of exit/service operation, recovery of missed occurrences, no duplicate alerts. Calendar and notification can be conceptually separate while sharing scheduling contracts; the APK's DDL includes generalized reminder fields (base, duration, repeat rule/end, last occurrence), so do not assume separate stored calendar and reminder records in ColorNote. Week-start choices Sunday/Monday/Saturday; lunar calendar choices off/Korean/Chinese. These should be optional for our desktop product.

## 5. Data and security architecture

Actual APK code contains SQLite creation/schema-evolution statements referenced by decoded methods (22 matched notes-table references, 3 sync-account, 2 widget; counts are scan results, not unique migrations). SQLite APIs and the note data provider are present.

Conceptual schema evidence (not reproducing the original table):
- Stable UUID and local identifier; separate account and folder associations.
- Distinct status/lifecycle, note kind, title/content/extension data, classification (colour and tags-related fields), importance.
- Creation, meaningful modification and minor-modification timestamps.
- Reminder type, scheduling base/date/duration/last-occurrence and repetition/end metadata.
- Note-level encrypted marker; synchronization revision/pending states.
- Separate widget records and synchronization-account records. Historic schema migration strings contain additional fields; these are not evidence of currently accessible location/attachment features.
- Presence of tag data does not prove a user-facing tag manager; do not assert ColorNote has no tag-related storage.

Security evidence is stronger than screenshot UI: password help explicitly describes encryption/decryption of protected notes and backups; note encryption marker is present in actual DDL, decryption error resources, Lock and Unlock references, secure auto-backup option dependent on auto-backup, crypto API type references. This establishes intended encrypted-note functionality, not cryptographic strength, algorithms, full database encryption or protection of metadata and external backups. Do not reuse original password format or crypto mechanism. The password-clear warning describes deletion of locked notes: a destructive recovery route which should NOT be copied silently. Design explicit export/recovery policies, password rotation, authenticated encryption with independently reviewed and tested libraries, no protected-preview/search/export/notification leakage, explicit confirmation of irreversible data loss. Do not advertise security before testing. Current Mosayq is plain SQLite/JSON.

Mosayq baseline already has local UUIDs, colour/tag/pin/archive/trash metadata, timestamps, one timed reminder, acknowledgment, safe JSON and readable exports. Keep that independent model; plan schema migrations/backwards compatibility and transactional updates instead of reproducing APK data format. Existing note/query logic is separate from UI and manifest verification passed. Add only necessary data fields and optional feature tables, preserve old data and backups. Test migration, validation, duplicate, import, restore, export, mixed-selection mutation, sorting and stable note relationships.

## 6. Prior gaps resolved vs remaining

Resolved with stronger evidence: checklist item actions and automatic sorting; exact reminder types, duration arrays, supported recurrence resource variants, repetition terminator; default settings options, wiki link preference, calendar and deleted-date sort labels; backup catalogue, import/restore/delete actions, send/print routes, sync conflict UI, encrypted-note intent and folder infrastructure.

Still unverified: exact live availability by free/premium/account state; complete recurrence rule/exception behavior and today/dismiss semantics; actual color-edit pencil behavior; multiple matching titles/rename/delete link resolution; timing and format of automatic backups, compatibility with user backup exports, security implementation and what metadata is protected; offline spellcheck provider, rich-text serialization, folder hierarchy, attachment handling. APK itself contains no user's notes. This is not a security audit of ColorNote or evidence for running/installing the file safely. No remote services have been contacted.

## 7. Proposed Mosayq implementation sequence (no release authorized)

| Version | Scope refined by APK | Acceptance gate |
|---|---|---|
| 0.0.4 | Four browsing modes, count/filter colours, colour/reminder sorts, intra-colour sort, contextual native multi-select incl archive/trash/recolour; hooks for contextual future date sorts | Current note selection/filter/pin preserved; 293+ synthetic notes; no regression to readable exports, native theme or data safety |
| 0.0.5 | Reader/editor safety, completion, checklist bulk/insert/reorder/multiline, auto-sort, item context menu, safe undo/revert, in-note Find and copy | Preserve data, order and item completion, keyboard interactions, autosave policy and old backups |
| 0.0.6 | Central preferences, defaults and visual density, colours, wiki/autolink, note-link navigation and creation-on-demand, search history | Migrate settings/categories safely; missing/multiple targets; no unintended links/creation; external link opens only by action |
| 0.0.7 | Calendar/date/time associations, day markers and agenda, starting screen and week-start; recurrence-ready shared contract | DST/date-only correctness, stable UUID, backward-compatible migration, date sorting once dates exist |
| 0.0.8 | Reminder scheduling, duration presets, all-day/time/status attention, repetition/end if agreed, overdue/next occurrence, explicit desktop background mode | No duplicate/missed-alert claims without operational tests; separate completion and notification dismissal; archive interaction |
| 0.0.9 | Automatic local backup catalogue, view/copy/restore/delete/import, retention and integrity/recovery | Atomic verified snapshots, last-good backup, recovery rehearsal, no destructive implicit restore |
| 0.1.0 | Security after threat model: per-note Lock/Unlock, protected previews and secured backups, established password recovery and encryption guarantees | Independent cryptographic review; no leakage, safe migration and wrong-password tests; no silent note deletion |
| Later | Optional folders/formatting/icons, native print/PDF, desktop pop-out, local spelling, optional user-authorized backup migration and sync with conflict resolution | Independent offline, privacy-first architecture |

Preserve own appearance, branding and desktop conventions. Pythoine source structure and root README guardrails, existing exports, system-aware theme and strict numeric revision sequence are protected; each future distinct issued source advances. Do not include APK assets or application code. No source modifications made.

## 8. Migration opportunity

The user has a mature collection of approximately 293 ColorNote notes. A separate, read-only compatibility investigation using an intentionally exported non-sensitive sample backup, if the user chooses to provide one, could establish whether import is feasible. The APK alone does not contain that note data, cannot validate the user's backup format, and does not establish a compatible exporter/importer. Do not request master password or bypass protected content. Prefer a supported plaintext/exported representation where available, or locally supplied test backup and explicit user choice. Validate counts, title/body/checklist/status, colour mappings, date/reminder states and link targets, preserve original file, preview import and avoid duplicates.

## 9. Conclusion

The APK establishes a more mature organizational, scheduling and persistence model than screenshots alone. The greatest immediate value remains 0.0.4 browsing and batch operations; nevertheless, establish independent data-model contracts before calendar, recurrence, links, locking and future sync. Avoid exact UI replication, code/asset reuse, security overclaims or forced cloud dependencies. This is a static analysis and roadmap refinement only.
