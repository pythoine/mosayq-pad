# Mosayq Pad 0.1.7 — My Day and Native Appearance

## Native appearance

The application now adopts the style, palette and control appearance supplied by Qt and the desktop environment. There is no application Theme menu, forced Fusion style, Light/Dark selector or application palette override. An old theme preference is retired automatically. Change appearance through the desktop's own settings. Where the platform provides a live palette/style change, note cards, checklist text, native controls, links, Find highlighting and calendar markers update without a note edit. If the desktop does not propagate a live change to Qt, restart the application.

Your note colours are unchanged: colour swatches, card tint and accent, filters, custom palette, default colour, calendar markers and stored colours are preserved. Active Find matches use platform selection colours with a distinct underline; hyperlinks remain underlined and clickable. Checkboxes are rendered by the platform style. Layout and opening mode are still adjustable.

## My Day

My Day is a manual selection of work for the current local civil day, not a deadline or a recurring alarm. It appears in the sidebar beside the planning collections. Add or remove an active incomplete note using the reader/editor control, Note menu, or note context menu. Select multiple notes to use the explicit Add Selected to My Day / Remove Selected from My Day commands. These operate on the full eligible selection, not a subset. A stale day or changed selection may require retrying the action.

Creating a note or checklist directly in My Day adds it to that day once it is meaningfully saved. A blank abandoned draft is not stored. Its captured membership is independent of deadline, reminder, importance, pin, tags and folder. If the local day changes before the draft is saved, it remains assigned to the original selected day; the editor remains available with an outside-current-view indication. Creating elsewhere does not preassign My Day.

At midnight (or other local date change) the visible list follows the new civil day. There is no automatic carry-over, no clearing of note data and no invented deadline. Unfinished notes remain in their existing folder and All notes. Re-add notes you intend to work on today. The most recent explicitly selected day is stored, not a diary of daily memberships; a backwards clock correction can reveal a matching previous stamp if it has not been replaced. Completion/Archive/Trash hide the note from My Day without deleting the date; restoring or uncompleting on that same selected day makes it eligible again. Checking individual checklist items is not the same as completing the whole note. Duplicates and copied/new linked notes begin outside My Day. Portable JSON imports and restores keep their exact original stamp.

## Migration and backups

Native storage and portable JSON now use schema 9. Prior schemas 1–5, 7 and 8 migrate after a verified prior SQLite snapshot is retained. Existing notes receive no My Day assignment; all earlier data, including folders, important/deadline flags, calendars and reminders, remains unchanged. Do not delete the database. Earlier releases cannot open schema 9. For rollback use a separate copy of the compatible prior SQLite snapshot with its corresponding older version.

Full JSON and selected JSON retain My Day dates, including expired dates. TXT/Markdown remain readable exports, not complete restorable metadata. Schema-5, schema-7 and schema-8 managed backup points continue to verify with their original fingerprints and can be restored or recovered; they are protected against ordinary deletion/pruning. Adding or removing a real My Day assignment changes the backup fingerprint; midnight itself does not. Recovery into a new directory:

    python main.py --recover-backup FILE --data-dir NEW_DIRECTORY

The retired schema-6 line still requires the explicit unprotected converter:

    python main.py --convert-schema6 SOURCE --data-dir NEW_DIRECTORY

Provide an existing valid source and unused destination. Protected or malformed inputs are refused. Keep the original. Notes, journals and backups remain local plaintext. Existing serialized 100 MiB backup cap and filesystem durability limitations apply.

## Documentation and qualification

The public root README is intentionally protected (version change only), so its two historical theme references are now obsolete. This versioned guide is the current native-appearance contract. All historical audits remain available under docs. See the accompanying validation summary/report; Qt5 offscreen testing, including simulated platform palettes and actual Qt style-switch events, is not equivalent to native desktop acceptance on Fedora/Qt6/Wayland or Windows.
