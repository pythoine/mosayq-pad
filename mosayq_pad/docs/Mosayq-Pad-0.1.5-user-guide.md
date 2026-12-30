# Mosayq Pad 0.1.5 — Folders and Collections

## Working with folders

Folders are optional, single-level collections. Each text note or checklist belongs to at most one folder. The **Folders** section appears underneath the built-in collections in the left sidebar; **Unfiled** is a virtual collection, not a physical folder. Counts include only active notes, independent of search and colour filters. All notes continues to show all active notes. Tags, colours, pins, completion, calendar, reminders, Archive and Trash work globally as before.

- Use **Folder → New Folder…** or the sidebar context menu. Empty folders persist. Names are trimmed, limited to 200 characters, unique under Unicode NFC/casefold comparison; Unfiled is reserved.
- Select a folder, then create a text note or checklist as usual. The first meaningful save associates it with that folder. No extra dialog or routine save confirmation. Creating in a global view makes an Unfiled note; Calendar still assigns its selected date.
- Select one or more notes and use **Note → Move to Folder…**, the selection menu, or the note context menu. Choose a folder or Unfiled. Moving a note does not duplicate it. Trashed notes must be restored before moving. Archived notes can move; Archive and Trash preserve membership.
- Duplicate, checklist-item-to-note and missing wiki-link note creation inherit the source folder. Plain text import into the selected folder assigns it there. JSON import follows the backup's folder definitions.
- Use **Rename Folder…** to change the display name without changing the notes or their timestamps.
- **Remove Folder…** confirms active, archived and trashed counts and creates a verified full safety recovery point first. Notes stay in their existing states and become Unfiled; none are deleted. If the safety point or transaction fails, the folder and notes remain unchanged.

## Data and recovery

This version uses database and portable JSON schema 7. Existing schema 1–5 profiles migrate automatically after a verified prior SQLite snapshot is created. The app does not use retired schema 6 for folders. Keep the original profile and prior snapshot; do not open a schema-7 database in older Mosayq Pad versions. If rolling back, open an isolated copy of the appropriate prior SQLite snapshot with the compatible older release.

Full JSON exports and managed backups include all folders, even empty folders. Selected-note JSON exports include only the referenced folder definitions. TXT/Markdown formatting is unchanged. Additive JSON imports never merge folders merely because they have the same name; conflicts are assigned distinct IDs and, where necessary, an imported suffix. Compatible prior schema-5 managed backups can be verified, exported, restored or recovered, but not deleted or automatically pruned by this release. Restore replaces all notes, colours and folders only after a full verified safety point. Legacy JSON records are Unfiled.

An interrupted new note whose folder is gone can be resumed in Unfiled only by an explicit recovery choice. Keep or discard are also available. Drafts of existing notes merge their content with the latest saved folder membership.

For a schema-6 source, keep the original and use explicit conversion into a new directory:

    python main.py --convert-schema6 SOURCE --data-dir NEW_DIRECTORY

Conversion refuses protected or invalid sources. There is no password protection or crypto dependency in this release.

For ordinary backup recovery into a separate unused directory:

    python main.py --recover-backup FILE --data-dir NEW_DIRECTORY

Notes and backups are plaintext and local. Protect access using your operating system's profile permissions and disk encryption as appropriate. The existing 100 MiB serialized backup limit still applies. Removal and live restore may briefly block the interface while the mandatory safety point and transaction complete. Directory-sync support is filesystem/platform dependent. See the qualification report before treating this source as native Windows or Qt6/Wayland qualified.
