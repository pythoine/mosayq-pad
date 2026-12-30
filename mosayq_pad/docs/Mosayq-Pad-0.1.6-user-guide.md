# Mosayq Pad 0.1.6 — Deadlines and Importance

## Planning existing notes

Both text notes and checklists can be marked important or assigned a deadline. These are optional, independent metadata: importance is not pinning, and a deadline is neither a calendar event nor a reminder.

- In the reader or editor, click **Mark Important** (star) to mark the note. Click the same control to remove importance; the Note and context menus also offer the appropriate action. Pinned notes keep their existing pin-first ordering.
- Choose **Set Due Date… / Change Due Date…** in the Note menu, context menu or note's deadline control. Pick a date, use Today or Tomorrow, and choose Done. Choose No due date or Clear Due Date to remove it. Cancel does not change the deadline.
- Select multiple notes and use **Mark Selected Important**, **Remove Selected Importance**, **Change Due Date…** or **Clear Due Date** to apply a single explicit value to the selection. Changes are transactional; a stale or ineligible selection is refused, not partially changed.
- Archive preserves importance and deadline and permits metadata editing. Trash preserves metadata but prevents editing until restored. Completing or uncompleting a whole note does not erase its metadata. Checking individual checklist items does not complete the whole note.

## Collections and sorting

The global sidebar now includes Important (active, incomplete, marked), Due today (active, incomplete, today's deadline), Planned (active, incomplete, any deadline) and Overdue (active, incomplete, past deadline). These are views of the same notes, not folders or copies. Counts ignore search and colour filters. All notes continues to include completed active notes. Creation from a planning collection starts a normal Unfiled note in All notes, without implied deadline or importance. Existing folder and calendar creation remain unchanged.

The **Due date** sort lists earliest deadlines first, undated notes last, with existing pin precedence where applicable, then most recently modified and UUID tie-breaking. Dates are civil dates, not times. The app checks the local day when activated and on its existing reminder timer. A note leaving the view during rollover will not lose its open editor or unsaved text. No due date by itself creates a notification or appears on Calendar.

## Compatibility and recovery

Schema 8 adds importance and deadline fields. Previous schemas 1–5 and 7 migrate automatically using a verified prior SQLite snapshot; previous notes default to unimportant and undated, retaining all their other data and folder definitions. Preserve the prior snapshot. Do not delete a database to upgrade. Older releases cannot open schema 8. To roll back, use a copy of the compatible prior snapshot in a separate profile.

Full portable JSON and managed backups retain the new metadata. Selected JSON keeps the referenced folder definitions. TXT/Markdown remain readable exports, not fully restorable metadata backups. Existing schema-5 and schema-7 recovery points remain verifiable, exportable and restorable; this release does not automatically prune or delete those historical points. Metadata-only changes are included in automatic backup fingerprints. Recover into a new directory:

    python main.py --recover-backup FILE --data-dir NEW_DIRECTORY

The retired schema-6 protection line is not accepted by automatic migration or import. Its explicit unprotected conversion remains available:

    python main.py --convert-schema6 SOURCE --data-dir NEW_DIRECTORY

Use an actual existing source file or managed point and an unused destination. The converter refuses protected or invalid inputs. Keep the original. No password protection, crypto dependency, cloud, accounts or online functionality has been introduced. All records and backups remain plaintext local files. Existing 100 MiB serialized backup limit and filesystem durability limitations apply. See the 0.1.6 validation summary for qualification limits.
