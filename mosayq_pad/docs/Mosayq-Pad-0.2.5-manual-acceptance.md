# Mosayq Pad 0.2.5 — Desktop acceptance checklist

Test on a copied profile or a fresh test profile, not the only copy of important data. No reset or migration is required for 0.2.4 data.

- [ ] Launch normally and confirm the version, small existing Mosayq icon and global header, including at narrow desktop widths and high DPI.
- [ ] Inspect native system light and dark palettes, native KDE global menu and locally displayed menu bar. Confirm no custom app theme and no clipping; coloured note cards remain distinct.
- [ ] Open File, Edit, Note, Folder, Navigate, View and Help; check that commands are logically grouped and help/shortcuts still work.
- [ ] Use New note/checklist, first-line title generation, edit-on-open and reader-on-open, autosave when navigating, and internal links.
- [ ] Test all four display modes, colour filtering and counts, sort, secondary order, grouping, reverse, result types and clearing search. Switch into/out of Calendar.
- [ ] Collapse individual sidebar sections and reopen the app. Navigate via menu and Ctrl+Tab / Ctrl+Shift+Tab. Check long grouped folder and tag labels, count alignment, F9, Shift+F9, Ctrl+L.
- [ ] Select a note, open More and context menu; test pin, completion, tags, colour, move, duplicate, due date, reminder, calendar, archive, trash, restore.
- [ ] Test checklist editing, ordering, hiding completed, undo/redo and reading mode. Trash a test checklist and confirm display preferences still work.
- [ ] Select multiple notes and use quick commands; check disabled/hidden operations in inappropriate contexts. Verify permanent deletion only applies to trashed notes and retains its recovery gate.
- [ ] Run export all, import, Backup Manager / Apply Policy and recovery verification; reopen and inspect saved test data.
- [ ] Repeat nested modal dialogs and note navigation, confirming no native crash.

Offscreen tests are not a substitute for platform integration checks, especially KDE global menu and real Wayland rendering. Record any reproduction with version, desktop/Qt version and exact steps.
