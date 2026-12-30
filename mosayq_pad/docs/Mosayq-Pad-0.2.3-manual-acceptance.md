# Mosayq Pad 0.2.3 — Manual desktop acceptance

Use an isolated fresh test profile. Do not point the application at a schema-12 database. A valid 0.2.1 schema-11 profile should open without migration; keep a separate backup if testing that path. No restoration is required.

From the source root on Fedora/Linux:

```bash
python main.py --version
python -c 'from PyQt6.QtCore import PYQT_VERSION_STR, qVersion; print(PYQT_VERSION_STR, qVersion())'
python main.py --data-dir "$HOME/mosayq-test-023-$(date +%Y%m%d-%H%M%S)"
```

Record actual OS, desktop/compositor, Python, binding, Qt runtime and source checksum. If testing Windows, use a new unused folder via `python main.py --data-dir "C:\path\to\new-test-profile"`; record native runtime and any later frozen build separately.

- [ ] Launch, close, reopen: no crash, duplicate instance blocked, title/version/icon correct.
- [ ] Native local/global application menu intact; F9, Shift+F9, Ctrl+L, Ctrl+Tab/Shift+Tab work in editor and browser; resize empty views, left/right/hidden sidebar and both layouts.
- [ ] Native light/dark/system palette switches legibly, no custom theme; grid/list and all colour names render literally.
- [ ] New text note focuses body; inferred title, explicit title override, paste NBSP/Unicode/emoji, normal autosave without prompt; switch from editor to note/category and reopen.
- [ ] New checklist, add/reorder/check/uncheck/edit, confirm an imported item without changing it; verify whole-note completion independent and duplicate behavior.
- [ ] Search/filter/tag, result hit, internal links (hand cursor, missing/ambiguous target), back/forward and native clipboard. Test real email/browser-style navigation.
- [ ] Pin/archive/trash/restore, selected note operations and correct counts, confirm deletion only from Trash; selected/current/all export with ordinary and Unicode filenames.
- [ ] Folders, groups/icons and Unfiled; My Day, Important, due-today/overdue, hide complete, sort/group; recurring deadline creates precisely one successor on completion, no passive copies.
- [ ] Calendar today's date, month/agenda and recurring event; reminders timed and all-day, repeat, snooze and dismiss while running. Observe actual tray notification on OS, including resume if feasible; quit does not promise notification delivery.
- [ ] Backup Manager Apply Policy twice in default and custom destinations (no false Needs Attention); manual backup, verify, recover to new unused profile and compare records. If safely testing unavailable custom drive, truthful warning and reselect/retry; do not delete live data.
- [ ] Native file pickers and menu remain usable, relaunch persisted preferences and last notes, verify no rich-text/print/PDF/password/online commands or app-owned theme.
- [ ] On a separate copy of a valid 0.2.1 profile compare notes/groups/schedules and backup fingerprints, no schema migration. Never test destructive cases on real notes without separate backup.

Record each pass/fail and reproduction/evidence. Offscreen Linux automated qualification is not native Fedora/KDE or Windows acceptance. Report any crash, missing menu, data loss, backup warning or unexpected stop before accepting this release as canonical.
