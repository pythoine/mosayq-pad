# Mosayq Pad — Consolidation and comprehensive functional audit

**Audit baseline:** 0.1.2, 28 December 2026  
**Status:** Audit completed; no source changes, version increment, new build or publication authorised.  
**Repository identity:** pythoine/mosayq-pad · brunonlinespace · GPL-3.0-or-later

## 1. Executive assessment

Mosayq Pad has reached a substantial offline desktop-notebook baseline. The product is no longer simply a coloured note editor: it has a persistent information model, four browsing presentations, checklists, independent completion, a local knowledge-link mechanism, calendar and reminder recurrence, automated recovery points, and authenticated per-note protection. Accelerating into folders, formatting, or other features before consolidating these interacting systems would expand the regression surface unnecessarily.

**Recommendation: freeze feature development.** Retain exact 0.1.2 as the issued source baseline. Approve a tightly scoped 0.1.3 corrective release, followed by qualification and, only where needed, another strictly numeric corrective iteration. Do not reuse 0.1.2 or label a changed source r1. There is no justification for an architectural rewrite based on the present evidence.

The existing 246-test suite is healthy: all tests passed on a fresh archive extraction. Independent probes found eight actionable behaviours (F01–F08), of which seven are concrete functional defects and one is a capacity/design constraint (F04). F09–F12 are additional source-reviewed documentation, error-handling, responsiveness and qualification findings. These are distinct from deferred product features or known security boundaries. No unrecoverable loss of committed data, successful corruption restore, or encryption bypass was observed in the tests. One new UI privacy edge case was demonstrated, and backup retention/verification presentation need particular attention.

## 2. Authority, scope and method

- Exact issued archive: Mosayq-Pad-0.1.2-source.zip.
- SHA-256: `daf4e6beaeccf1ae5a3f07fe319d8e52416c5c8b13445cd2b400314d34633872`.
- 1,596,286 bytes; 58 regular files; 57 source manifest entries. Checksum, extracted manifest and package version verified before testing and manifest reverified afterwards. No bytecode/cache artifacts. Source remains unchanged.
- Baseline intentions: historical ColorNote screenshot/APK functional reviews and Microsoft To Do review retained inside `mosayq_pad/docs/`, approved specifications 0.0.4–0.1.1, the 0.0.6 opening-mode addendum, and 0.1.2 Windows startup correction. Later approved scope supersedes older proposals (notably the rejected save-prompt workflow and all online features). Reference functions are evaluated conceptually; no proprietary UI/assets are reproduced.
- Direct inspection of 14 package Python files (13 application modules and identity initializer), root launcher, identity manifest and requirements; review of historical specifications and matching test coverage; full regression rerun; targeted independent source-behaviour probes; fresh and migrated isolated profiles; actual Qt application event-loop and process-termination/restart trials.
- Environment: Debian 13, Python 3.13.5, Qt 5.15.15/PyQt5 5.15.11, SQLite 3.46.1, cryptography 43.0.0. Offscreen Qt; IPv4 and IPv6 socket creation prohibited by inherited seccomp policy. Python zoneinfo uses host IANA data; no PyQt6 or tzdata wheel installed here. No Windows executor or native desktop compositor available.
- All probes use synthetic data or previous development-generated 293-record fixtures. No production notes, user passwords or real personal files accessed.
- Evidence tiers: **R** reproduced using actual code, with explicit fault simulation where stated; **S** direct source/contract finding without a separate failing runtime test; **B** established boundary or unqualified platform; **P** functionality positively exercised. Reproduction assertions in the evidence bundle deliberately demonstrate current defects; they are not desired acceptance assertions.

## 3. Whole-product functional inventory

Status: **Verified** = current implementation and representative test evidence; **Consolidate** = implemented with a finding or incomplete edge-case coverage; **Boundary** = deliberately absent/not fully qualified, not a defect merely because another app offers it.

| Area and origin | Current implemented contract | Audit outcome |
|---|---|---|
| Core note lifecycle (0.0.1–0.0.3) | Text/checklist, local SQLite, stable UUID, date created/modified, Unicode/multiline, tags, colour, pin, duplicate, import local TXT/Markdown | Verified. Body text is literal, not a rich document format; new meaningful content only. |
| Export requested by user (0.0.3 onward) | All, current and selected readable TXT/MD, combined document or individual files; independent JSON backup; state scope and safe filenames | Verified for ordinary notes, selected IDs and archive/trash scope; protected exclusions explicitly confirmed. All JSON includes sealed records. Current-note JSON is singular; multi-note readable export is separate. |
| Collections and browsing (0.0.4) | Grid, Large Grid, Details, List; colour swatches/counts, tags, Pinned, Checklists, Completed, Reminders, Archive, Trash and Calendar; five sorts + within-colour secondary | Verified. 293 and 3,000 records exercised; calendar uses own compact agenda, not a fifth ordinary mode. No note edits on browsing. F07 covers failure-transition consistency. |
| Multi-selection and batch operations (0.0.4–0.0.5) | Ctrl/Shift click, range, Ctrl+A scoped to browser, Escape; exact visible UUIDs; archive/trash/restore, recolour, tag, completion, export, delete only from Trash | Verified with existing tests; incompatible states fail transactionally. Protected tags cannot be batch modified; no hidden note chosen. Revalidate selection after filtered-failure transitions (F07). No bulk lock/reminder/duplicate added. |
| Reader/Edit, completion and checklist (0.0.5) | Optional edit mode, reader checkbox actions; whole-note completion independent of item completion; multiline items, stable item IDs, reordering, presentation sort, hide completed, check/uncheck all, clear checked, copy to text, native text/transactional checklist undo; Find | Verified. Trash read-only. Copy/duplicate protected content deliberately blocked. Checklist history is session-scoped, not persistent undo across sessions. |
| Seamless persistence (0.0.6, revised) | Default Edit for existing notes, optional Reader; 500 ms debounce and max 2 s, Ctrl+S/Done/leave, pending checklist input checkpoint; no routine Save/Discard/Cancel prompt; recovery journal | Verified normal and failure cases; actual crash/relaunch demonstrated for ordinary and protected drafts. F07 and F08 cover cross-feature departure/lock edges. Checkpoint does not promise zero loss before it is written. |
| Layout and preferences (0.0.6) | Side by side or stacked, full-height sidebar, top aligned intermediate states, persistent independent splitter proportions, System/Light/Dark, settings for checklist/presentation/default opening | Verified under Qt5 offscreen with regression geometry matrix; native Qt6/Wayland, Windows scaling and screen-reader/focus behaviour not certified. No automatic layout switching. |
| Knowledge links (0.0.7, cursor 0.0.8) | Exact normalized title/auto-title, stable explicit binding, missing/ambiguous resolver with create Text/Checklist, link hand cursor, Reader click / Edit Ctrl+click, Back/Forward and keyboard resolver | Verified matching and selection/undo/cursor including Unicode. F05: modification-time parity between ordinary and protected bindings. F08: session lifecycle. External URL autolinking deliberately not provided; no automatic web opening. |
| Colour and search history (0.0.7) | Ordered editable palette including safe reassignment across all states; default note colour; explicit search history bounded to 20, optional/clearable; global search separate from Find | Verified. Tags and title search do not inspect protected private data. Search history is local settings, not encrypted note payload; no secrets should be entered into global search with history enabled. |
| Calendar (0.0.8–0.0.9) | Independent civil date, month markers, day agenda, adjacent days, Today/date jump, local first weekday, archived toggle; daily/weekly/monthly/yearly independent recurrence; create with chosen date | Verified date associations, identity, month/day navigation, leap/month boundaries, colour/search filtering, archived/trash exclusion. No background calendar sync; no independent occurrence records. |
| Rapid entry (0.0.9) | Body-first text and composer-first checklist, automatic first nonblank title until explicitly overridden, body not rewritten; titles consistent in lists/search/link candidates/export | Verified. Link-target creation explicit title; no blank note on date/layout selection alone. |
| Local scheduling (0.0.9) | One time, Today, 15/30 min, daily/weekly/monthly/yearly recurrence, local wall time + stable zone, missed occurrence coalescing, snooze/ack independent of completion and calendar; count-only nonmodal due indicator and optional tray | Consolidate F02/F03. Baseline DST gap/fold, end-of-month, leap, stale occurrence and no modal interruption pass. No alarm after fully closing app; native notifications platform-dependent. |
| Managed backup/recovery (0.1.0) | Daily default, 14 automatic points, off or configurable interval/retention, manual/auto, separately verified safety points before destructive operation; local/removable destination, no silent fallback, checksummed bundle, import/replace/new-profile recovery | Consolidate F01/F04/F06/F09/F11. Full/selected JSON portability, non-clobber recovery and atomic replacement verified. Corrupt payload is refused despite verification display defect. |
| Per-note protection (0.1.1) | Same-slot Lock/Unlock; temporary authenticated opening, re-lock on departure/minimize/idle; real AES-256-GCM, scrypt, separate draft keys, immutable sealed backup; visible generic placeholders; public scheduling and colour metadata | Consolidate F05/F07/F08/F09. Positive encryption/backup/crash tests, no plaintext sentinel in tested sealed journal/backup. Per-note passwords not a master vault; historical copies and OS memory/clipboard outside guaranteed protection. |
| Cross-platform startup and migration (0.1.2) | Schema 1–5 to schema 6 via verified recovery snapshot, writable fsync, rollback; old sources reject newer schema; explicit profile location, single instance, recovery CLI | Verified on Linux and injected writable-descriptor rule for all five historical schemas. F03 and F10; not native Windows confirmation. |
| Pythoine integration and offline operation | Root launcher, GPL, icon, suite identity, package-local requirements, consistent numeric version, actual offline regression execution | App-owned contract verified. Factory and Suite installed acceptance, native packaged Windows/PyQt6/AppImage not verified (F12). No runtime service account or cloud component. |

### Deliberate scope boundaries (not defects)

Historical audits mention or propose normal URL detection/explicit browser opening, local folders, font/row density preferences, rich text or Markdown rendering, local spellchecking, print, note icons, sticky/pop-out windows, attachments, broader backup interchange and widgets. These were not approved as part of 0.0.4–0.1.2 or were explicitly deferred. Desktop-native alternatives would be considered separately only after consolidation. Do not introduce them in corrective work. One alarm series and one calendar date series per note remain intentional limits. Android status-bar pinning, system alarm daemon, cloud sync/backup, accounts, telemetry, online AI and remote notifications are outside current scope. The app may open local documentation/data folders or an explicitly selected repository link; must never initiate network-dependent operation itself.

## 4. Requalification results on exact 0.1.2

### 4.1 Packaged tests

**246/246 passed in 36.493 seconds**, no skips, errors or failures, from independently extracted ZIP. The earlier 0.1.2 validation counted 246; this is a separate rerun. Counts by packaged module:

| Module | Tests | Main coverage |
|---|---:|---|
| test_storage | 21 | Note/palette model, query, reminders, persistence |
| test_hardening | 10 | Validation, aliases, private files, atomic writes, import bounds |
| test_export | 13 | Readable exports, scope/collision, atomicity |
| test_gui | 24 | Original desktop workflows, menu/view/theme, input, persistence |
| test_organisation | 15 | Large collection, sorting, native selection, batch transactions |
| test_workflow | 28 | Reader/editor, completion, draft conflict, item history, Find, top alignment |
| test_autosave_layout | 17 | Auto-save, failure/retry, pending items, layout/prefs and geometry |
| test_knowledge | 24 | Link parsing/resolution/identity, palette, history, recovery |
| test_calendar | 24 | Date/CAS, markers/agenda, calendar links, exact hover/hit behavior |
| test_rapid_reminders | 21 | Effective titles, entry focus, repeat/snooze/ack, DST, scale |
| test_backups | 19 | Worker, retention, verification, fault injection, restore and recovery |
| test_protection | 22 | Envelope, authentication, redaction, encrypted journal, lock lifecycle |
| test_portable_durability | 4 | Writable descriptor contract, fsync failure and retry |
| test_contract | 4 | Version/identity, licence/assets, launcher, complete manifest |
| **Total** | **246** | |

Tests do not establish universal correctness; independent finding probes deliberately expose behaviours absent from the inherited suite.

### 4.2 Migration and backwards compatibility

Direct upgrade from each earlier schema to 6 used the earlier generated 293-record snapshots (not a guessed new synthetic version conversion). For v1–v4, used the preserved before-schema5 recovery databases created during earlier qualification; for v5, the actual 0.1.0-created profile. Each passed:
- 293 decoded canonical records (including stable item identity where historical schema permits), exact full palette order; preserved exact legacy raw rows, original schema and palette in before-schema6 recovery snapshot.
- New database schema 6; independent JSON backup and recovery into an unused directory; reopened data matches canonical records.
- Reopening idempotent (no second upgrade snapshot); input source left unchanged.
- Actual Linux file descriptor access mode checked; read-only regular-file fsync rejected with EBADF by shim. Fifteen write-capable regular-file syncs logged across five migration/export/recovery trials. This is a targeted Windows-style contract simulation, **not a Windows execution**.

Older applications must not be pointed at an already migrated schema-6 profile. Rollback requires a copy of the older-format snapshot in a separate profile, with corresponding compatible application.

### 4.3 Real cross-feature interaction

Independent probe P01: actual stored text/checklist, custom category, UUID association from checklist, calendar monthly rule and separate daily reminder, protection with real scrypt/AES-GCM, actual Qt open using a supplied synthetic passphrase, pending checklist composer checkpoint, switch to stacked/Dark without deleting pending text, re-lock safely commits final item, explicit snooze without ciphertext changes, keyless checksummed backup and new-profile recovery, authenticate recovered protected record and compare exact private fields, restore Trash entry to prior archive state. All passed, including full record/palette equality between source/recovered profile and absence of synthetic private sentinel from tested encrypted payload/journal. The protected body was not matched by global search.

### 4.4 Actual abrupt process termination and restart

Two separate Qt application subprocesses were terminated with exit 43 immediately after durable journal checkpoint, before committing edit to SQLite. On restart:
- Ordinary draft: real recovery prompt supplied Resume, latest unsaved text restored and flushed.
- Protected draft: sealed checkpoint remained, wrong passphrase refused without discarding it, correct passphrase + explicit Resume restored unsaved text; new ciphertext committed and re-locked.
- Both exited normally; reopened profile contains one original UUID with exact edited content, recovery file cleared, both lock files released.
- This is process-termination coverage, not physical power-loss durability or filesystem forensics.

### 4.5 Scale

Measured in the audit environment on short synthetic notes/checklists/tags, mixed states, nine colours and recurring civil dates. These are elapsed measurements, not responsiveness guarantees on the user's Windows system. No encrypted-volume or long-file performance conclusion from these fixtures.

| Collection | Import additions | All four GUI mode switches | Calendar workspace + day change | Consistent full backup encoding/validation | Payload |
|---:|---:|---:|---:|---:|---:|
| 293 | 0.023 s | 0.055 s | 0.036 s | 0.017 s | 166,570 bytes |
| 3,000 | 0.238 s (adds to first 293) | 0.556 s | 0.323 s | 0.201 s | 1,702,301 bytes |

Verified visible counts, recurring agenda selection, all modes and no data mutations from browsing. Sufficient to preserve current architecture for demonstrated collection size; not a reason to add indexing/Fast Search infrastructure prematurely.

## 5. Findings register

Severity: **High** = protect confidentiality, recoverability, reliable startup or time-critical integrity before further features; **Medium** = reproducible incorrect behaviour/operability that needs controlled correction; **Low** = parity or documentation unless combined with a higher-priority workflow. All proposed fixes require separate approval and new release validation.

| ID | Severity / evidence | Finding | Immediate decision |
|---|---|---|---|
| F01 | High / R (injected I/O result) | Prior automatic backup pruned despite unconfirmed new directory durability | Fix in 0.1.3 |
| F02 | High / R | Unchanged recurring reminder dialog Done resets an acknowledged alarm to old anchor | Fix in 0.1.3 |
| F03 | High / R (missing zone data injected) | An unavailable named time zone blocks opening entire valid profile and reading its backup | Fix/dependency and safe degraded behaviour in 0.1.3 |
| F04 | Medium / R (reduced size ceiling) | Recovery capacity trap: accepted data can exceed full-backup limit, blocking destructive operations | Preserve fail-closed gate; capacity planning and separately scoped format solution |
| F05 | Low / R | Protected binding changes Last edited although ordinary binding intentionally does not | Correct parity in 0.1.3 |
| F06 | High / R | Backup Manager continues reporting a corrupt point verified even after Verify refuses it | Fix in 0.1.3 |
| F07 | Medium / R (injected failed DB commit) | Failed protected departure leaves search control and actual results inconsistent | Fix in 0.1.3 |
| F08 | High / R (Qt offscreen event) | Minimize during in-flight passphrase KDF permits a revealed session to install after minimize | Fix in 0.1.3 |
| F09 | Medium / S | README and backup privacy guidance contradict actual current features/partial encryption | Correct in-app text; separate explicit README permission |
| F10 | Medium / S and prior incident | Generic startup/refresh diagnosis recommends backup recovery for non-corruption failures | Fix classification and actionable diagnostic in 0.1.3 |
| F11 | Medium / S/B | Blocking backup cancellation/verification/restore may stall UI on slow or unavailable media | Measure with slow-I/O harness; bound/cancel safely, separate if architectural |
| F12 | High release gate / B | Native target qualification incomplete since earliest releases; preferred Qt6 and Windows frozen build not exercised | Stop claiming portability from Qt5 tests; real platform/factory acceptance |

### F01 — Do not prune recovery history on uncertain durability
**Evidence:** `backups.py:94–104,388–421,448–500`. Repository.create returns durable flag from stage/parent directory sync. Repository.run produces warning yet immediately calls retention whenever automatic, including a failed sync on Linux. Probe created five verified automatic points, saved changed note, injected sync_dir returning false (actual file writes, content checksums and rename still real), then ran sixth point with retention 5. One prior verified point really disappeared although result warned "directory durability not confirmed." No actual power failure simulated and new point remained structurally valid; risk is removal of a known-good predecessor when durability is uncertain.

**Correction:** distinguish publication/verification from established durability. On failed supported flush, do not prune; preserve existing points and report deferred retention. If platform inherently lacks directory-flush capability, require an explicit documented safe publication/retention policy—do not silently treat genuine supported-platform failure as success. Preserve pre-destructive refusal when supported directory sync fails, no manual or safety point pruning, no bypass. Test failure of stage/parent sync separately, cancellation, replug and later successful retention.

### F02 — Unchanged confirmation must not rewind a reminder series
**Evidence:** `app.py:1088–1177` initializes recurring dialog from rule anchor and candidate() computes that anchor's UTC instant; `storage.py:883–910` creates a new generation for every schedule action. Probe persisted daily Dec 20 at 09:00 UTC, acknowledged (next Dec 21), opened actual dialog and clicked Done unchanged. It rescheduled Dec 20, immediately due, new generation. This violates the original distinction between advance/ack and actual schedule modification.

**Correction:** show original anchor, authoritative next nominal and effective snooze/delivery time separately. If schedule values unchanged, leave rule, generation, nominal, snooze, acknowledged state and timestamps intact. Reset only on explicit reschedule/clear or relative quick action. Test acknowledged one-time, future and overdue repeating series, snoozed series, month end and DST, no-op Done and cancellation; only deliberate changes may create a new generation.

### F03 — Portable scheduling cannot make an otherwise valid notebook unreadable
**Evidence:** `recurrence.py:47–52,77–106`; `storage.py:253–257,328–408`. ZoneInfo resolution/nominal validation occurs while decoding every recurring note, including startup and JSON import/recovery. requirements.txt declares PyQt6 and cryptography but not a fallback IANA database. A real valid profile with one Europe/London recurrence and an ordinary note, plus valid standalone backup, was tested with injected ZoneInfoNotFoundError: Store startup and Store.read_document both refuse the entire collection; bytes unchanged, reopen succeeds once zone access restored. Native Windows behaviour not observed, but missing or differently named/updated time-zone data is a material packaging risk.

**Correction:** qualify a bundled/declared offline IANA timezone-data fallback and mapping from Qt system zone identifier. Separate structural record validity from scheduling availability; never silently reinterpret an archived UTC instant or invent a zone. Preserve valid note/envelope and recovery access when zone unavailable, surface pending scheduler failure for the affected series, permit intentional rescheduling/clearing and restore when data present. Keep validation strict when sufficient zone data exists; explicitly account for legitimate future timezone-rule changes. Test simulated absence, unknown zone, renamed/changed rule database, Windows portable/frozen distribution with no system IANA data, normal gap/fold semantics, verified backup/recovery. No online time lookup.

### F04 — Backup-size ceiling creates an operational capacity trap
**Evidence:** `storage.py:36,487–530,937–943,1018–1081`; `backups.py:238–255,502–511`. The approved portable JSON limit is 100 MiB. Independent local saves/imports can accumulate more than a fully recoverable document; no predictive capacity warning prevents that. Mandatory full pre-delete/pre-restore recovery fails then blocks permanent deletion/replace. Probe uses artificial 4 KiB backup ceiling (not a measured 100 MiB reproduction) and an accepted 8 KiB note; permanent deletion refuses and original collection remains intact. This is intentional fail-closed behaviour combined with an operational limitation, not observed data loss.

**Correction:** expose collection estimate/headroom and explicit export/recovery limit warnings, including encrypted/base64 overhead. Do not quietly raise the cap, bypass the safety point, delete without backup, or claim partial exports are complete recovery. A scalable streaming/segmented recovery format or verified database snapshot might be separately specified after core corrections; retain old schema readers and standalone portable interchange. Qualify actual near-limit payloads with memory/time constraints.

### F05 — Binding metadata must not change visible edit time based on protection
**Evidence:** `storage.py:677–701` ordinary bind changes literal association without modified; `703–725` protected bind re-seals and assigns now(). Probe bound two equivalent references; ordinary modified identical, protected modified advanced despite only relation metadata. Approved 0.0.7 contract deliberately says binding is not literal content editing.

**Correction:** preserve modified on protected relation-only binding while still generating new authenticated ciphertext and preserving independent metadata; target creation timestamps remain new; backup fingerprints still reflect any changed bindings. Test both already bound and explicit new/rebind, compare no-op/read-only/timestamps and encryption exactness.

### F06 — Verification UI contradicts latest failed checksum
**Evidence:** `backup_ui.py:263–307,327–346`. Verification cache is a set of paths; refresh adds controller.last.path before drawing regardless of recent verification failure. Probe created real manual backup, placed its actual controller result in last, corrupted notes.json with same-length edit, clicked actual Verify. Real verification refused checksum mismatch, yet refresh displayed "Structure + checksum verified" for that same point. Restore, export and recovery call verified_selection and continue rejecting invalid bytes; no corrupt restore was performed. The catalogue guidance itself is unsafe.

**Correction:** explicit states Unchecked / Last verified at / Changed since verified / Failed; tie success to metadata and actual file identity/revision rather than path, invalidate it on changed/deleted files or explicit failure, never resurrect prior success from stale last-result object. Distinguish structurally valid sealed payload vs passphrase authentication. No synchronous mass hashing on each refresh; always reverify before destructive/recovery use. Test after corruption, replace/replug same path, failed Verify, controller refresh, foreign/legacy entries and no restore after corrupt verification.

### F07 — Roll back failed protected filter transition
**Evidence:** `app.py:2222–2239,2420–2427,2539–2615` and `protection_ui.py:319–341`. Ordinary failed save rolls back visible search/colour controls. Protected early return from failed re-lock skips that rollback. Probe set new unmatched search during revealed edit, injected commit failure, actual re-lock kept encrypted journal and masked editor. Search showed "no match anywhere" while the two old rows remained and applied_filters was empty. Authenticating resumed and saved pending draft; no data loss. Archive-toggle early return has analogous source-only risk.

**Correction:** centralize transition outcome/restoring applied search/colour/calendar-controls and valid selection on protected failure, same invariants as ordinary saves. Stop pending search debounce safely. Store/selection safety remains fail-closed. Tests for search text/history, colour filter, calendar archive toggle with both recoverable journal and masked memory failure; ensure no hidden batch target can be acted on and journal remains recoverable.

### F08 — In-flight authentication must be invalidated on minimize
**Evidence:** `protection_ui.py:39–66,102–120,155–205`. Async KDF begins with no protected_session. Minimize handler schedules re-lock only if a session already exists. Probe triggered actual Qt minimize while real KDF worker ran (QTimer 30 ms, offscreen platform, actual supplied test passphrase). Completion installed temporary session and plaintext editor while minimized; restoring window still showed plaintext without new authentication. Session was then re-locked. This is a UI lifecycle/privacy defect, not cryptanalytic break or unauthenticated password bypass. Native OS window-manager timing remains to verify.

**Correction:** authenticate with a generation/token invalidated by minimize, selection, lock/close or explicit cancellation; check window state and target immediately before accepting KDF result; on invalidation discard result and session, remain redacted. Apply to open, masked retry, new protection/rotation and deferred signals appropriately; one worker max, no credential leak, no unsafe termination. Test actual asynchronous minimize during KDF, close/cancel, target change, successful normal open, re-lock after reveal and masked failure paths on native supported Qt.

### F09 — Public product/help and in-app privacy statements are stale
**Evidence (source):** root README lines 29–43,64,68–86,96 still imply nine fixed colours, Grid/List only, one-time reminders, no encryption and no recurrence; keyboard reference is outdated; some instructions describe old baseline. Backup Manager footer `backup_ui.py:217` says notes not encrypted, external chooser :240 says backups unencrypted without distinction. Actual protection is per note; newly generated backups retain sealed data for protected notes, ordinary notes and public metadata remain readable, earlier copies can retain plaintext. The current README's stale wording results from faithfully preserving user's root README freeze, not consent to rewrite it.

**Correction:** update inaccurate runtime help/backup wording without changing layout or implying whole-profile encryption. Include current offline threat model, immutable history, independent per-note credentials, no password recovery and external drive limitations. Prepare accurate user guide and shortcut reference under docs. **Root README requires user's explicit permission for content refresh**; otherwise only version bump in next release, no opportunistic rewrite. Help F1 currently opens root README; consider user-approved documentation route that preserves F1 guardrails. Record approved decision.

### F10 — Startup diagnostics should discriminate access failures from corruption
**Evidence (source + documented prior incident):** `app.py:3392–3452` wraps startup exceptions with generic "Existing data retained. Recover a valid backup..." even for I/O or dependency/zone/permission issues. refresh(:2241–2273) also suggests backup recovery on any exception. 0.1.1 screenshot is the concrete false-diagnosis incident; 0.1.2 fixed descriptor modes, not error classification. F03 supplies another reproducible general failure category.

**Correction:** retain existing data, distinguish bad lock, wrong permissions, unsupported version/required dependency, unavailable timezone, true corrupt DB, migration/fsync failure. Offer relevant local next step; never present restore as automatic first response to a non-corruption exception. Include local non-secret diagnosis (component, phase, exception type/error code, schema if safely known), not note contents/keys. Exercise before/after migration and genuine corruption, verify rollback and lock release. No telemetry or automatic upload.

### F11 — Slow-drive and verification responsiveness remains a risk
**Evidence (source):** backup auto worker uses independent thread, good; `backup_ui.py:151–163` stops job cooperatively then waits synchronously without time bound from GUI before protected transitions/close/replace/delete; manual verify/recover selection :327–379 and pre-destructive snapshot are synchronous; open/catalogue reads limited manifests but a slow/disconnected removable file operation may block. No actual slow drive/forced OS I/O hang in this audit.

**Correction:** add delayed I/O/cancel/close tests, actionable waiting state, no force-kill or incomplete publication, no blocking GUI indefinitely for cooperative steps where feasible. Maintain verified transactional pre-destructive gate and actual authentication rules. If changes require broad async architectural redesign, specification and separate corrective release first; no opportunistic thread rewrite.

### F12 — Native platform and release-contract qualification gap
**Evidence:** package requires PyQt6 >=6.5,<7 and cryptography >=41,<53 (package-local); all repeatable runtime tests here on Qt5. User's actual 0.1.0 Windows opened, 0.1.1 failed, 0.1.2 native Windows confirmation not recorded in this audit. Source component identity, launcher and manifest pass app-owned tests; cannot infer Factory or Suite acceptance. Windows permissions/ACLs, removable drive identity, Qt6 native API/event semantics, desktop tray notifications, Wayland theme/scale, frozen cryptography and timezone-data packaging, unsupported directory durability all need real target qualification. Linux no-clobber renameat2 requires supporting libc/filesystem; fail closed otherwise. No promise of POSIX file permissions on Windows.

**Correction:** freeze platform acceptance matrix, execute native Python/Qt6 and both target packaged apps, build from exact source and SHA, verify first-launch/offline operation, schema-5 migration, restored data dir, backup on same/removable drive, session events, scaling and all UI/shortcut paths. No code change until proven needed. Release reports separate executed tests from unavailable gates; source passing does not certify binaries.

## 6. Security and data-integrity disposition

**Strengths confirmed:** strict schema version/record shape and UUID validation; deterministic older checklist migration; transaction/CAS for edited fields; separate calendar/reminder metadata; stable UUID link identity; mandatory verified recovery before irreversible operations; checksum/manifest verification, quarantine-based explicit deletion; ciphertext authenticated under note ID/content and draft purpose; keyless structural backup verification clearly distinct from passphrase authentication; named safe directories and no silent fallback; no network necessary; rejection of protected-ID remapping collisions.

**Do not claim:** whole-database, whole-profile or historical-backup encryption; forensic erasure; wiping from Python/Qt RAM, swap, clipboard, screenshot, external copies, disk sectors or crash dump; protection against a compromised OS; password recovery; actual physical crash/power-failure durability. A user-created plaintext link label outside protected record remains plaintext. Public operational metadata (note kind, colour, state, completion / timestamps and scheduling) is intentionally visible, and local settings/search history are not protected content. Protection transitions preserve earlier backups/exports/snapshots or retained draft files; they are potential plaintext history. Historical encrypted copies may require old passwords. Noncanonical legacy IDs cannot be protected without an approved migration. Retained interrupted journals can be preserved, but there is not yet a guided independent retained-file re-open/merge workflow. This is a known boundary in earlier validation, worth a separate recovery usability scope if needed.

Do not add a weakened lock/PIN gate or a master-password redesign under the guise of consolidation. No independent cryptographic security audit was performed. Strengthen existing UI lifecycle and tests, keep encryption envelope 1 and schema 6 unless a specific separately approved compatibility requirement proves otherwise. No secret diagnostic output.

## 7. Architecture and maintainability

Code volume (excluding docs/assets): 6,823 lines across 14 package Python files (including the identity initializer), plus 3,537 lines across 14 test files (10,360 total). `app.py` is 3,452 lines and coordinates editor, delegates, events, state, menus, views, scheduling, export and app startup. `storage.py` (1,125 lines) is Qt-independent; modules already separate recurrence, backups, protection, draft journals, safety, knowledge and calendar/backup/protection UI. This separation should be preserved. The growing central MainWindow transition logic is the main risk for cross-feature state divergence. F07/F08 prove specific seams, not a reason to rewrite the product.

- Keep one authoritative Note, one editor, one profile/store, stable UUIDs, no parallel frontend/state model. Document transitions (ordinary clean/dirty, protected redacted/revealed/masked, pending journal, multi-selection, outside filter) and use shared invariant helpers for observed inconsistencies.
- Separate last-known verification from current catalogue state, schedule rule/anchor from nominal/effective occurrence, and authentication result from session ownership. The implementation already mostly recognises these boundaries; consolidate the defects.
- Preserve performance: current full collection snapshot and UI rebuild on refresh are adequate for tested 293/3,000 short notes; avoid gratuitous model/database overhaul. Profile actual larger bodies, protected collections, note counts, periodic polling and editor autosave before optimization.
- Retain historical docs/validation as immutable evidence; add current functional contract, regression map, actual test logs and this audit. Correct external help only by explicit decision.
- Keep app version distinct from schema/envelope formats. Schema revision 6 is a data-contract version; do not increment it for mere GUI fixes. Source version increments for every issued distinct code tree. No release suffixes or reused version IDs.

## 8. Recommended consolidation programme

**Proposed 0.1.3 — Safety and functional parity (approval required)**

1. F01/F06 backup retention and honest verification state: retain earlier recovery points on uncertain durability, no save/recovery bypass.
2. F08 authentication lifecycle: invalidate stale key-job result across minimize/lock/close, protect masked work; actual async regression tests.
3. F02/F03 scheduling: unchanged dialog preserves occurrence, missing timezone does not masquerade as corruption. Define offline timezone delivery and safe degraded scheduling without schema rewrite where feasible; qualify frozen target dependency.
4. F07/F05 transition parity: restore prior query controls/visible target on failed protected save, consistent binding edit-time semantics.
5. F09/F10 accurate user-facing security/recovery guidance and startup diagnosis; add precise audit/current user documentation in internal docs; root README remains version-only unless specifically approved for rewrite.
6. F04 safe capacity reporting (no bypass); F11 measure actual slow-I/O behaviour, narrowly fix only proven necessary in scope; if new recovery format/worker architecture is required, spec separately rather than slipping it in.
7. F12 platform acceptance before declaring stability. Preserve logo, component contract, requirements under package, offline policy, layouts, quick-save/auto-title, browser modes, prior docs/test history. No new user features.

**Possible 0.1.4 — only if closure needs it:** capacity strategy/recovery usability or slow-media correction, driven by actual acceptance findings. Do not pre-approve a feature release; do not issue another version just to conform to a roadmap. If 0.1.3 is fully qualified and known boundaries are accepted, close consolidation and respec next product features.

### Required corrected acceptance gates

- Exact 0.1.2 source parent verified; root README changes version only unless explicit content permission; unmodified prior tests kept except assertions intentionally replaced with documented rationale. All 246 baseline tests rerun and each confirmed defect receives corrected regression tests; no feature removed.
- F01: fault injection stage/root sync, missing directory support vs actual error, retention leaves all prior known-good points when new durability uncertain; no manual/safety prune, never silently bypass pre-delete/restore.
- F06: corrupt same-size notes.json, explicitly verify, refresh controller; status remains Failed; restore/export/delete safety independently enforce verification.
- F02: acknowledge recurring event then unchanged Done; nominal/generation/snooze unchanged; no duplicate immediate from prior occurrence. One-time ack/noop, schedule explicit change, month-end and DST.
- F03: no IANA zone data, changed rule version, valid profile opens safely and nonaffected notes/recovery available; clear unavailable reminder status, no guessed firing, valid normal zones unchanged.
- F08: real KDF plus minimize/close/cancel/selection, stale result refused; no plaintext exposed upon restoration; masked/journal/pending data recoverable; protection on disk intact.
- F07/F05: failed protected transitions preserve exact prior query/visible selection; no hidden target; editable bytes recover; relation-only binding equal ordinary timestamps and preserved sealed link map.
- F04/F11: truthful size/durability status and bounds; capacity limit unchanged without approved portable format; slow-media, interrupted write and cancel behaviour measured, no partially published or clobbered recovery.
- F09/F10: accurate UI/help text incl partial encryption and older plaintext history, generic non-corruption errors not sent automatically to backup recovery; no diagnostic disclosure.
- Re-run actual subprocess crash/restart, Linux descriptor shim for schema 1–5 migration, mixed protected collection (all states/custom palette/dates/links/reminders) exact recovery, corrupted managed backups and wrong password. Previous schema readers stay safe.
- Native qualification checklist in section 9. For any unmet gate, explicitly disclose, defer publication or limit release claims; no pretend Windows or Suite certification.
- Verify archive hash, every manifest entry, version metadata, GPL, app icon and launcher, exact archive root layout, no caches/bytecode/secrets/sample DB/APK, no root requirements or unrelated documentation edits. Archive this audit and appropriate regression evidence inside `mosayq_pad/docs/` in approved next issue. Keep audit evidence and report separate from 0.1.2 issued archive.

## 9. Native user/packaging acceptance matrix (outstanding)

The native test list is intentionally finite; do not risk production profile in qualification. Use copy or isolated `--data-dir`, with a protected backup and known test passphrase. Native Windows tester should confirm the 0.1.2 startup correction first if not already verified.

| Gate | Linux native (Qt6/Wayland) | Windows portable/frozen | Expected |
|---|---|---|---|
| Source & compiled startup | Pending | Pending | Version, icon, profile path, launch offline, close and reopen once |
| Existing schema-5 profile upgrade | Pending | Pending | 293 mixed-note fixture; before-schema6 copy; no EBADF; exact canonical data |
| ApplicationFactory / Suite acceptance | Pending | Pending for supported factory | Build with package requirements, correct title/version, runtime local resources, logo, launcher, dependency packaging |
| Theme/layout/browser | Pending | Pending | System/Light/Dark, 4 browse modes, 2 layouts, 850×500 and wide/tall, high DPI, top-aligned empty and multi |
| Rapid entry & checklist | Pending | Pending | Ctrl+N / Ctrl+Shift+N focus, auto-save after navigation, title override, undo/redo, Ctrl+A scoped, keyboard and pointer accessibility |
| Links | Pending | Pending | Hand cursor and exact click, ambiguous/missing choose new/cancel, Back/Forward, protected target redacted |
| Calendar/reminders | Pending | Pending | Locale/zone, anchor/next/snooze, recurrence across restart/suspend; count-only notifications permitted by desktop |
| Backup location | Pending | Pending | Default and removable, drive detachment/reconnect, durability/retention, no silent fallback, actual CLI recovery |
| Protected workflow | Pending | Pending | Worker responsiveness; wrong/valid passphrase, minimize during KDF, relock, encrypted crash journal, rotate/remove, readable exclusion |
| Destructive operations | Pending | Pending | Copy fixture only; permanent delete/empty Trash/restore require verified safety point; ensure source and older recovery copies retained |
| Cold dependency check | Pending | Pending | Python/Qt6 and bundled cryptography + offline IANA data available on clean target; app offline and recoverable even if scheduler disabled |

## 10. User decisions and immediate guidance

- **Do not accelerate features.** The clean standard suite and historical migrations demonstrate a strong base, but eight independent probes found meaningful gaps. In particular, do not trust a cached "verified" badge as current integrity: explicitly Verify and heed failure, and preserve independent copies. Before any upgrade or corrective testing, close current app and preserve current profile/backups. Do not delete existing data or run recovery solely because of a generic startup dialogue.
- Keep automated retention conservative; the user may choose Unlimited or Off while maintaining manually verified independent recovery copies if desired pending correction. Remember that a manual full JSON backup includes unprotected content, public metadata and sealed notes as appropriate, and a separate disk matters for media loss. Historical backups must not be destroyed solely because a note was protected.
- Do not assume a reopened repeating reminder is unchanged if Done is pressed in 0.1.2; Cancel preserves schedule. If minimize occurs while protected access is opening, deliberately re-lock after returning.
- The next launch should be 0.1.3 from exact 0.1.2 and confined to the approved fixes above. Decide separately whether to release README freeze for a one-time current documentation refresh, and arrange actual Windows and preferred Qt6/factory testing. No source release was made by this audit.

**Evidence companion:** independent probe Python scripts, full standard-suite log, targeted finding/scale log, direct migration log, interrupted-process log and manifest check are included in the separate consolidation audit evidence ZIP. This is an audit deliverable, not an updated application source. No personal note content or historical app APK included.
