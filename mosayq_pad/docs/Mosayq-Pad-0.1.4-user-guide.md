# Mosayq Pad 0.1.4 — Using the simplified offline edition

This version was rebuilt from the exact 0.1.0 source, not from the 0.1.3 password-protection branch. This is the current guide. Earlier specifications, audits and validation documents are retained under docs for provenance only; their descriptions of password protection, schema 6 and additional dependencies are **historical, not current operating instructions**.

## Existing users

If the profile was last used by 0.1.0 or earlier, normally start as before. Schema 1–4 upgrades retain verified prior-schema snapshots. Schema 5 is the native database and JSON format. The app is fully offline and does not request or use account credentials.

If the profile was opened by 0.1.1, 0.1.2 or 0.1.3 and became schema 6, this edition refuses normal startup on it. Do not delete the original, overwrite its database or point the old app at the new profile until you have checked the result. A new data directory is required.

### Moving from schema 6

1. Preserve the original directory and backups. Work on a separate copy using the compatible legacy version, preferably 0.1.3. If any note is password protected, use the legacy **permanent removal of protection** operation with its original passphrase, not just temporary reveal. This intentionally makes those notes readable in that disposable copy. Resolve pending edit journals and check all states (including Archive and Trash).
2. Export a full portable JSON backup. Alternatively select a verified, all-ordinary managed recovery point (its directory or canonical notes.json), or a closed separately copied schema-6 notes.sqlite3. For a database copy, close all legacy instances, copy the complete profile as a unit, including any required WAL/SHM companions, and ensure the copy is isolated and quiescent. A lock, unresolved edit journal, rollback journal, ambiguous sidecars or inconsistent WAL refuses conversion. Do not remove a live lock just to force conversion; obtain a clean legacy export instead.
3. Run from the 0.1.4 source folder:

```sh
python main.py --convert-schema6 "/path/to/full-backup.json" --data-dir "/path/to/new-mosayq-profile"
python main.py --data-dir "/path/to/new-mosayq-profile"
```

The new directory must be unused and outside the old profile or managed backup directory. All records must explicitly have null protection. A single non-null/missing protection field, malformed record, inconsistent checksum/fingerprint or unsafe source stops conversion. No password is requested; there is no decryption or automatic partial export. If a protected password is forgotten, preserve the legacy encrypted files; the new edition cannot unlock them. Check any complete new folder reported after an uncertain final directory sync and keep the original.

The converter retains note IDs, content (including checklist IDs/order), metadata, links, palette and order, dates and reminder series; it removes only the verified null protection field. Preferences, old journals, backup IDs, backup policy and historical points are not adopted. The destination begins with default preferences; configure automatic backups, layout and theme again as needed. Open the new profile explicitly; the original default profile is not silently switched. Keep the original backup history separately, including encrypted historical points.

## Normal use

Text and checklist notes, automatic first-line titles, body-first entry, autosave, optional Reader/Edit opening, completed notes, colours and tags, links, search, calendar, reminders and both split layouts retain the 0.1.0 workflows. Mark a whole note complete independently of checking its checklist items. Use the Backup Manager for verified local recovery points. Ordinary backups and notes are plaintext; use trusted local storage, OS account permissions or separately managed disk encryption as appropriate. No per-note password feature is supplied. Checksums verify recorded structure and integrity, not authenticity or confidentiality.

The portable JSON ceiling remains 100 MiB. The app reports measured snapshot capacity and refuses oversized full backups and irreversible actions requiring a safety point; partial exports are not equivalent to full recovery. Direct closed-database conversion can preserve a larger collection, but does not lift that operational limit. Recovery to a fresh profile via an ordinary schema 1–5 backup remains available:

```sh
python main.py --recover-backup "/path/to/backup.json" --data-dir "/path/to/new-profile"
```

Managed schema-6 points are shown read-only and are never selected for ordinary verification, deletion, restoration or pruning. Explicit conversion is the only supported route. Automatic retention is deferred when new directory durability is not confirmed. More backups than configured may accumulate on such a filesystem. Live restoration retains a synchronous safety-copy transaction; slow media can still temporarily stall the GUI. Use reliable local storage and preserve older verified points.

## Time zones and platform dependencies

The package-local requirements contain only PyQt6. The existing PyQt5 compatibility path remains. Python's standard-library zoneinfo uses available system IANA data or optional locally provisioned tzdata; it never downloads time-zone data. Recurring schedules that cannot be evaluated retain their original rule/current occurrence and show Needs review. Automatic delivery/advancement is suspended for those series, not the whole notebook. Deliberately repair/reschedule or clear them; quick one-time reminders based on the current instant remain available. A frozen build for a system without IANA data needs locally bundled time-zone data to qualify recurring scheduling. Native Windows cold start/frozen packaging and native Qt6 qualification remain to be tested.
