# Mosayq Pad 0.1.3 — Current operating guide

Mosayq Pad is an offline, local-first notebook. No account, cloud, sync or network is required. Start from the source root using a supported Python installation with package-local dependencies in `mosayq_pad/requirements.txt` (PyQt6 preferred; PyQt5 development compatibility). The `tzdata` package is the offline IANA fallback; provision its data with the app in frozen builds. The root README is retained as published, with version only updated; this guide reflects current functionality.

## Everyday use

- Create text or checklist notes from the toolbar or existing keyboard shortcuts. New text notes begin in the body; the first meaningful line becomes the display title unless a title is explicitly entered.
- Edits save automatically. A failed save is reported and retains recoverable work; do not dismiss errors or delete the recovery file. Existing notes can open in edit or reader mode per preferences.
- Check individual checklist items with their checkbox. Whole-note completion is separate; use Mark Complete/Incomplete. Use All Notes, Pinned, Checklists, Calendar, Reminders, Completed, Archive and Trash for navigation. Search includes ordinary note text, titles and tags; protected private content is excluded.
- Choose colours, tags, sort, list/grid modes and side-by-side or stacked presentation. Select multiple notes for supported bulk actions. Archive is reversible; Trash is also reversible until permanent deletion, which requires a verified safety point.
- Internal links use [[Note title]]. The hand cursor marks clickable links. Resolve missing/ambiguous titles deliberately or create a new text/checklist target; explicit bindings survive title changes. External links are opened by the desktop only on user action; the application does not retrieve remote content itself.
- Calendar dates are independent of reminders and may recur. Reminders are delivered only while Mosayq Pad runs. The repeating anchor and current nominal/snoozed occurrence are distinguished. Unchanged Done does not rearm or rewind a schedule; choose Reschedule or a quick action to intentionally change it. Review or clear reminders whose zone data/rules disagree with recorded occurrence; affected alarms do not fire while unavailable/inconsistent. Other notes and backups remain accessible. An available zone whose rules again match the stored occurrence can be evaluated normally.

## Protection and backup

Lock/protect an individual note using its passphrase. Protected private payload (title/body/checklist/tags/link bindings) is sealed, not the entire database. Public metadata (e.g. ID, state, colour, dates, reminders) and ordinary notes are readable. Passphrases cannot be recovered. On minimize or relock the editor masks/locks; interrupted authentication cannot install an obsolete reveal. If a protected save fails, follow the masked recovery workflow and keep encrypted recovery files until resolved. Older backups, exports and storage history may retain formerly plaintext content, including after protection or password changes. The app does not guarantee secure historical erasure.

Backup Manager creates full, verified recovery points on the profile drive or a deliberately chosen local destination. Same-drive backups do not protect against disk loss. Keep independently verified copies on trusted storage. Automatic retention applies only to eligible, verified automatic points; manual, safety, legacy, foreign and corrupt points are not automatically removed. If new directory durability cannot be confirmed, auto retention is deferred and the number of points can exceed the configured count. On platforms without directory-sync support the verified-file safety policy has this explicit durability limitation. On POSIX, uncertainty blocks an irreversible operation.

The integrity column reports unchecked, last verified (time), changed or failed for managed points. A last-verified result describes prior structure/checksum checking, not live proof or passphrase authentication. A failed verification requires a fresh explicit Verify. Never delete other recovery points because a badge was once green. Restore, recovery and export validate selected data; deletion revalidates its target. Verification and recovery-to-new-profile show a waiting dialog; closing/cancelling backup work waits safely at cooperative boundaries. Live-database restore and destructive safety-point transactions remain synchronous; slow or disconnected storage can still stall them. Never force-quit during publication if avoidable.

Full portable JSON is limited to 100 MiB. Capacity messages show bytes or a proven lower bound. Snapshot sizes in the manager are recorded sizes, not current live estimates. A too-large notebook is still editable, but full backups and actions requiring a safety point can be refused. Partial readable or JSON exports are not full notebook recovery. Preserve data; do not delete the original or bypass recovery checks. A scalable full-backup solution needs further explicit design.

## Restore and diagnosis

Before upgrading or testing a new build, close the current app, preserve the original profile and make independently verified copies. Test with a separate directory. Use Backup Manager > Recover to New Folder for non-destructive recovery or run:

```
python main.py --recover-backup /path/to/backup.json --data-dir /path/to/unused-folder
python main.py --data-dir /path/to/unused-folder
```

A managed notes.json is checked with its manifest; use the original managed recovery point, not an alias. Restore into the current profile is intentional replacement with a mandatory safety point; it is not needed for most startup errors. For a permission, descriptor, lock, dependency or unavailable drive diagnosis, address that condition first. A corruption or unsupported format diagnosis is different; keep original files and use a verified compatible recovery copy when appropriate. No automatic deletion or replacement is attempted solely because startup fails.

Native Windows packaging, Qt6/Wayland, ApplicationFactory and actual Suite Pythoine acceptance still require qualification; the Linux Qt5 test evidence is not native certification.
