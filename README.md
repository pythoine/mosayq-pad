<p align="center">
  <a href="https://github.com/pythoine/mosayq-pad">
    <img
      src="mosayq_pad/assets/mosayq-pad.png"
      alt="Mosayq Pad"
      width="256"
    >
  </a>
</p>

# Mosayq Pad

**Friendly. Fast. Focused.**

Mosayq Pad is an independent, offline, colour-organised notes and checklists desktop application built with Python and Qt. Inspired by the simplicity of ColorNote and the task organisation of Microsoft To Do, it brings fast note-taking, personal planning and reminders together in one local workspace.

**Current release:** `0.2.6`

Repository: <https://github.com/pythoine/mosayq-pad>

## What Mosayq Pad is

Mosayq Pad is designed for people who want to capture ideas, organise checklists and manage personal tasks without a cloud account, synchronisation service or network dependency. It is a standalone Suite Pythoine Extension, not a general-purpose file editor.

Notes and checklists belong to a local collection. Text and Markdown files may be imported as plain text; Markdown is not rendered and rich-text formatting is not supported.

## Highlights

- Plain-text notes and interactive checklists, with fast creation, automatic titles, automatic saving and optional reader or edit mode.
- Nine built-in colours, custom palettes, tags, folders and folder groups, and pinned notes.
- Four browser modes: Grid, Details, List and Large Grid.
- Search across note content, checklist items and tags; result types, colour filters, sorting and grouping.
- Internal note links and navigation history, with the option to create a missing linked note.
- Checklist ordering, item editing, checking, undo/redo, and separate whole-note completion.
- My Day, Important, Due today, Planned, Overdue, and Completed collections.
- Calendar dates, recurring deadlines, one-time and recurring reminders, snooze and acknowledgement.
- Recoverable Archive and Trash, multiselection operations, and deliberate permanent deletion.
- Import, export of selected or all notes, JSON backup and local recovery.
- Native Qt appearance, flexible workspace layout, colour-coordinated note surfaces, and optional system tray minimisation.

## Interface

The workspace brings browsing, filtering and editing together with a collapsible category sidebar and compact note controls.

- **Layout** — switch between side-by-side and stacked browsing/editing with `Ctrl+L`. Show or hide the sidebar with `F9` and change its side with `Shift+F9`.
- **Startup screen** — in **Edit → Settings**, choose All notes or Calendar.
- **Open existing notes** — choose Edit mode for direct editing or Reader mode for browsing. New notes start ready to write; leave the title blank to derive it from the first nonblank line or checklist item.
- **Views** — select Grid, Details, List or Large Grid with `Ctrl+1` through `Ctrl+4`. Sort, reverse, group and filter the browser without changing the note collection.
- **Colours** — manage custom colours and the default note colour from Settings. The note body and checklist surfaces reflect their selected colour; neutral notes follow the system palette.
- **Documentation and shortcuts** — `F1` opens this README; `Shift+F1` displays the searchable shortcut reference.

## Notes and checklists

Create notes and checklists, duplicate existing notes, organise them by folder, colour or tag, and pin important notes. Type directly into a new note and let automatic saving take care of your edits.

Checklist items support multiline text, checking, editing, reordering, removal, clearing completed items and ordering or hiding completed items. Marking the note itself complete is independent of its checked items.

Use internal links such as `[[Note title]]` to navigate between notes or create a new note when the target does not exist.

## Planning, calendar and reminders

Add notes to My Day, mark importance, set deadlines and find pending, overdue or completed tasks in dedicated categories.

Use the Calendar alongside the note browser. Calendar dates, task deadlines and reminders are separate scheduling features, with support for recurring rules. Completing a repeating task can create its next occurrence while retaining the completed task.

Reminders support one-time dates and times, recurrence, snoozing and acknowledgement. Desktop notifications depend on the platform notification service; due reminders are also available in Mosayq Pad. The application must remain running for reminder delivery.

## System tray

On desktops with a supported system tray, enable **Minimise to system tray** in **Edit → Settings**. The main window can then disappear from the taskbar while reminders, saving and configured backups continue to run. Use the tray icon to reopen the application or create a note or checklist.

Quit or close the main window to stop the application. Closing is not the same as minimising to the tray. If the tray is unavailable, normal window minimisation remains available.

## Archive and Trash

Archive notes to remove them from active browsing without deleting them. Move unwanted notes to Trash and recover them to their previous active or archived state. Trashing a note keeps you in the current view.

Permanent deletion and Empty Trash are deliberate operations with recovery safeguards.

## Import, export and backups

- **Import** — bring UTF-8 text or Markdown files into the note collection as plain text, or merge notes from a supported JSON backup.
- **Export** — export a current note, selected notes or all notes as a single document or individual text/Markdown files, with selectable archive and Trash coverage where offered by the export dialog.
- **JSON backups** — portable backups retain note records, checklists, tags, colours, folder organisation, state and scheduling metadata.
- **Backup Manager** — configure local scheduled recovery points and retention, review backup health, and manage recovery.
- **Restore** — validates the chosen backup, preserves a pre-restore recovery point, and replaces the local collection transactionally.

## Data and privacy

Mosayq Pad does not require accounts, telemetry, synchronisation or network access at runtime. External repository and documentation links open only when requested.

The data directory stores the SQLite database (`notes.sqlite3`), settings and profile locks. SQLite may temporarily create WAL/SHM files, so prefer the built-in backup tools rather than copying an open database.

Notes and backups are **not encrypted**. Protect access to your data directory and backup files accordingly. Mosayq Pad is not a password vault.

## Appearance

Mosayq Pad uses the native Qt desktop style and system colour palette. Individual notes use their chosen colour for note cards and content surfaces, while the rest of the application follows the desktop's appearance.

## Useful keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl+N` | New text note |
| `Ctrl+Shift+N` | New checklist |
| `Ctrl+S` | Save |
| `Ctrl+F` | Search notes |
| `Ctrl+Shift+F` | Find in note |
| `Ctrl+1` / `Ctrl+2` / `Ctrl+3` / `Ctrl+4` | Grid / Details / List / Large Grid |
| `Ctrl+L` | Toggle layout |
| `Ctrl+Tab` / `Ctrl+Shift+Tab` | Next / previous category |
| `Ctrl+Page Up` / `Ctrl+Page Down` | Previous / next note |
| `F6` / `Shift+F6` | Next / previous workspace pane |
| `F8` | Toggle default open mode |
| `F9` / `Shift+F9` | Toggle sidebar / switch sidebar position |
| `F10` | Focus AppMenu |
| `F2` | Edit note |
| `Ctrl+P` | Pin / unpin |
| `Ctrl+Shift+D` | Duplicate |
| `Ctrl+Shift+C` | Complete / mark incomplete |
| `Ctrl+Shift+I` | Toggle importance |
| `Ctrl+Shift+Y` | Add to / remove from My Day |
| `Ctrl+Shift+M` | Move to folder |
| `Ctrl+Shift+K` | Recolour selected notes |
| `Ctrl+Shift+R` | Set due date |
| `Ctrl+R` | Set reminder |
| `Ctrl+Shift+A` | Archive / restore from Archive |
| `Ctrl+Shift+Delete` | Trash / restore from Trash |
| `Ctrl+,` | Settings |
| `F1` | Documentation |
| `Shift+F1` | Keyboard Shortcuts |
| `Ctrl+Q` | Quit |

Some commands are available only with a suitable note, selection or workspace view. Consult **Help → Keyboard Shortcuts** for the full inventory.

## Running from source

Python 3.10+ and **PyQt6** are recommended, with **PyQt5** supported as a compatibility fallback. Linux is the primary tested source platform.

From the extracted source root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r mosayq_pad/requirements.txt
python3 main.py
```

Other useful launch forms:

```bash
python3 main.py --version
python3 main.py --data-dir /path/to/private-notes
```

### Backup recovery

If the active database cannot be read, leave it untouched and recover a known-good JSON backup into a **new** directory:

```bash
python3 main.py --recover-backup backup.json --data-dir /path/to/new-recovery
python3 main.py --data-dir /path/to/new-recovery
```

## Data directory and configuration

On Linux, the default data directory is:

```text
$XDG_DATA_HOME/brunonlinespace/mosayq-pad/
```

falling back to:

```text
~/.local/share/brunonlinespace/mosayq-pad/
```

On Windows, the default is under `%LOCALAPPDATA%\brunonlinespace\mosayq-pad\` (or the local AppData fallback).

The current active data location can be found in **Help → About Mosayq Pad** or opened from **File → Open Data Folder**. Explicit `--data-dir` paths isolate stores for testing or portability.

## License

Mosayq Pad is licensed under the **GNU General Public License v3.0 or later (GPL-3.0-or-later)**.

See the root `LICENSE` for the complete licence text.

## Links

* Mosayq Pad: [https://github.com/pythoine/mosayq-pad](https://github.com/pythoine/mosayq-pad)
* Issues: [https://github.com/pythoine/mosayq-pad/issues](https://github.com/pythoine/mosayq-pad/issues)
* Suite Pythoine: [https://github.com/pythoine/suite](https://github.com/pythoine/suite)
* Publisher: [https://github.com/brunonlinespace/](https://github.com/brunonlinespace/)

Copyright © 2026 Bruno Machado.
