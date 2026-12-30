# Mosayq Pad 0.0.3 — ColorNote functional gap audit
27 December 2026 | Read-only study | Proposed roadmap, not a release

## Evidence and scope
Reference: 17 screenshots in user-supplied colornote.zip; About reports ColorNote 4.9.4. Baseline: Mosayq-Pad-0.0.3-source.zip, SHA-256 da20c702e3a13941dfca9c09df9ed2af385b2801cb3b93d237843dcca9a4ea75. Inspected all screenshots and app.py, storage.py and README.md of exact baseline. No source modifications, runtime tests or release issuance. Screenshot evidence establishes visible features, not implementation internals. Personal note contents and account information deliberately excluded. Independently implement desktop functionality, not Android presentation, branding or artwork.

## Evidence register
All filenames have the prefix Screenshot_20261227_ and suffix _com.socialnmobile.dictapps.notepad.color.note.jpg.

| Timestamp | Observed | Unconfirmed |
|---|---|---|
| 090111 | Compact grid, colour edge, previews, checklist marker, completed-item strikethrough, modified-time sort | Exact sizing and editor behaviour |
| 090118 | Nine colour swatches, diagonal all-colours-like control, numeric icon, pencil | Pencil semantics, exact all-colours action |
| 090124 | Counts 2, 13, 131, 24, 6, 13, 72, 20, 9; total 290 | Count scope |
| 090131 | List, Details, Grid, Large grid | Layout settings |
| 090134 | Details: title, brief preview, date/time, type, colour | Truncation |
| 090139 | Large grid; more multiline content and strikethrough | Density options |
| 090145 | Compact title-only list with date/time and indicators | Item height options |
| 090152 | Month calendar, selected day, month navigation, weekend differentiation | Event rendering |
| 090156 | Add Text/Checklist on selected date | Relationship between date and reminder |
| 090206 | Add Text/Checklist and Premium | Premium features |
| 090210 | Recent searches with per-entry delete | History limits and result behaviour |
| 090225 | All notes, Archive, Trash Can, Theme, Tutorial, Settings; account and apparent sync control | Sync mechanism |
| 090229 | Theme: Default, Light, Soft, Dark | Default vs system semantics; Soft palette |
| 090239 | Online Backup, Sync on launch; Default Screen, Default color, Default font size, List item height; Default notes sort order, Sort order in color | Submenu choices |
| 090243 | Count on widget; all-day reminder; widget transparency; first day of week, lunar date; Text editor, Checklist editor, Auto link, correction suggestions | Actual scheduling, editor and link behaviours |
| 090247 | Master password reset/clear; Backup, Auto Backup, Secured auto backup using master password; More Settings, FAQ, About | Password scope, crypto, backup format/retention |
| 090255 | Colour/Sort/View, sort by modified, created, alphabetical, colour, reminder | Direction/ties/unset dates |

## Gap register and proposed Linux analogues

| Capability | Baseline | Recommendation |
|---|---|---|
| Text/checklist creation | Present | Preserve both direct actions and shortcuts |
| Colour assignment/filter | Present, nine hardcoded categories | Accessible swatches, default, all colours |
| Colour counts | Missing | Live counts, optional display, defined scope |
| Colour editing | Missing, reference pencil details unknown | Editable names/swatches/order with stable IDs and safe reassignment |
| Compact List | Missing | Title-only, colour/type/date/status |
| Details | Partial, current list has one-line preview and no rendered metadata | Dedicated preview mode |
| Grid | Present | Preserve responsive cards; indicators, completion strikes, dates |
| Large grid | Missing | Roomier cards, more preview lines |
| Sort edit/creation/title | Present | Preserve; stable tie-breaks |
| Sort colour/reminder | Missing | Configurable colour and within-colour order; unset reminders last |
| Default sort | Partial, last sort at close | Fixed or last-used preference |
| Search | Present, active-view/filter scoped multi-term substring incl tags/checklists | History with individual delete/clear; optional global search and highlighting |
| Calendar | Missing | Month view, navigation, Today, selected-day agenda, first day of week |
| Date-associated note | Missing | Date-only field independent of creation/modification/reminder; create on selected day, reschedule/unassign |
| Lunar date | Missing | Optional later, clarify calendar convention |
| Default screen | Missing, always All notes | Startup view preference, last used option |
| Default colour | Missing, neutral | Configurable; optional contextual creation |
| Default font size | Missing | Editor font size with system default |
| List height | Missing | Compact/normal/comfortable density |
| Theme | Partial, System/Light/Dark | Optional Soft theme only by agreement; protect system awareness |
| Text/checklist settings | Missing dedicated screens | Inspect submenus; independently define actual preferences |
| Auto link | Missing, plain editor | Safe URL detection/explicit open; other link types unconfirmed |
| Correction suggestions | Missing | Optional offline spelling provider, locale-aware |
| Timed one-time reminders | Present while app runs | Preserve acknowledgement |
| All-day reminder | Missing | Separate date-only type, define visibility/delivery |
| Count on widget | Missing | Optional tray badge/count |
| Background reminders | Partial, tray while open; quit stops timer | Optional close-to-tray/service with explicit exit and missed alerts policy |
| Recurrence/snooze | Unverified, missing | Potential extension after scope confirmation |
| Archive/Trash | Present | Preserve restore state and deliberate permanent delete |
| Tutorial/FAQ | Partial, README/shortcuts/About | Native help/contextual discovery |
| Manual backup | Present, atomic JSON and transactional restore/recovery copy | Protect |
| Auto backup | Missing | Verified snapshots, destination, retention, last success/error, restore testing |
| Secured auto backup | Missing | Vetted authenticated encryption and KDF, no plaintext temp outputs |
| Master password | Missing | Define UI lock vs per-note lock vs at-rest encryption; no false security claims |
| Online Backup/sync on launch | Missing by offline design | Optional independent sync later; distinguish backup and sync |
| Widget/transparency | Missing, Android-specific | Optional desktop note pop-out/sticky window, opacity if supported |
| Premium/Facebook/account promotion | Not applicable | Exclude commercial/promotional interface |

## Source-level findings
- Note schema 1 uses UUID, text/checklist, hardcoded colour ID, tags, pin, state (active/archived/trashed), UTC created/modified, optional timed reminder, acknowledgement, original trash state. Date association, editable categories and cryptographic metadata absent.
- SQLite JSON payloads; Store.query scans the notes and filters by state, tag, colour and search words. Three sorts plus pinned-first. Counts and new sort options belong in non-presentation logic. Test hundreds/thousands of synthetic notes before considering indexing.
- COLORS is hardcoded, validated by key. Editable categories require stable IDs, safe reassignment/deletion and backup/migration. Renames/colour-order changes must not invalidate note references.
- CardDelegate/NoteList use a boolean grid flag. List paints one preview line and no metadata. Grid metadata is conditional. Checklist preview uses checkbox characters, not strike-through. Replace flag with explicit mode identifiers; preserve palette-aware rendering and responsive geometry.
- Creation always calls Note.new with neutral default and clears filters/search; startup selects All notes. Define startup/default/contextual creation policy, without hiding new notes.
- ReminderDialog uses QDateTimeEdit; timer checks while running; closeEvent stops timer. Date association must not overload existing reminder field. Background limitations must be explicit.
- QSettings persists geometry, splitter, view, sort, theme. Centralized validated preferences should preserve old files and established System mode.
- Backup reader/writer currently require schema 1. Add versioned migration and backwards-readable v1 backups when fields are introduced; all new data must round-trip through duplicate/import/restore/export appropriately. Protect combined and individual readable export from 0.0.3.
- Current selection is single-note only. Bulk colour/tag/archive/trash/export operations would be a useful independent enhancement, not verified reference behaviour.
- Some reference notes contain double-bracket text, but screenshots do not prove navigable internal note links. Stable UUID-based linking could be considered separately. Attachments, rich text, per-note security, reminder recurrence, import formats, conflict resolution and share behaviour are not established.

## Proposed roadmap (not authorised or issued)
| Version | Scope | Acceptance gate |
|---|---|---|
| 0.0.4 | Four browsing modes, checklist previews, colour counts/filter, colour/reminder sorts | Selection, filters, pins, dates, theme unchanged across modes; 290+ synthetic notes; regression tests |
| 0.0.5 | Central preferences, startup/default colour/font/density/sort, category naming/order/swatches/counts, search history | Restart persistence; safe category migration; metadata backup; native theme parity |
| 0.0.6 | Calendar/date-associated notes with agenda and week start | Date-only semantics in time zones/DST; backwards compatibility; date survives roundtrip and archive/trash |
| 0.0.7 | Reminders, all-day, overdue and pending states, optional tray badge, optional close-to-tray | No duplicate alerts, explicit quit, missed-reminder behaviour, honest background limits |
| 0.0.8 | Editor convenience, safe autolinks, offline spelling if provider qualified, search/result refinement | No network spellcheck/auto-opening links; plain text roundtrip; keyboard accessibility |
| 0.0.9 | Automatic local backups, configurable destination/retention/history | Atomic verified snapshots; failure preserves last good copy; restore rehearsal |
| 0.1.0 | Security after defining threat model: secure backups, password lifecycle, optional locks | Vetted crypto, no password/plaintext leakage, migration/recovery; do not issue if gates fail |
| Later | Optional sync/data exchange, note pop-outs, lunar calendar and mobile analogues | Opt-in, offline operation retained, tested conflict/deletion handling |

Versions are proposed only. Each distinct issued source must advance in normal numeric order; no revision suffixes. Scope may be split as needed. Protect Pythoine packaging, root README guardrails, native pickers, offline-first operation, identity, data integrity, and established functionality.

## Next screenshot pass
- Open text and checklist notes in view and edit, including menus, item movement/completion and any link navigation.
- Open colour pencil, default colour, sort within colour, list height/density.
- Create/view/reschedule calendar note and compare with timed reminder.
- Open reminder type/options including all-day, recurrence/snooze if present.
- Open Text editor, Checklist editor, Auto link and More Settings submenus.
- Inspect password/lock and backup controls using test notes, without sharing any secrets.
- Show search results/scopes and deleting history.
- Show non-personal test notes in alternate themes, archive/trash recovery and any bulk selection.

## Recommendation
Start with 0.0.4: browsing, colour counting and sorting give the greatest immediate value at the demonstrated collection size. Then preferences and calendar. Treat security and sync as separate engineering work, not imitation of mobile menu labels. Preserve user-owned Mosayq identity and existing superior capabilities (tags, pinning, combined/individual exports, local SQLite, native desktop interface).
