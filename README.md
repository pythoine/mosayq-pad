<p align="center">
  <a href="https://github.com/pythoine/mosayq-pad">
    <img
      src="mosayq_pad/assets/icons/mosayq-pad.png"
      alt="Mosayq Pad"
      width="256"
    >
  </a>
</p>

# Mosayq Pad

**Friendly. Fast. Focused.**

Mosayq Pad is an offline, colour-organised notes and checklists desktop prototype built with Python and Qt. It focuses on local plain-text notes and checklists without connecting to any cloud service, requiring an account, or introducing a private sync backend.

Current release: **0.2.4**

Repository: <https://github.com/pythoine/mosayq-pad>

## What Mosayq Pad is

Mosayq Pad is designed for people who want local notes, checklists, colours, tags, archiving, and JSON backups in a standalone Linux desktop application.

Notes remain plain-text oriented rather than rich-text documents; Markdown files are imported as plain text rather than rendered. No source code or artwork from the supplied ColorNote web project has been incorporated.

## Highlights

- Create, edit, and duplicate plain-text notes and checklists.
- Nine colour choices, tags, and pinning.
- Grid and list browsing, multi-term substring search, colour filtering, and modified/created/title sorting.
- Checklist creation, editing, completion, reordering, removal, and clearing completed items.
- Debounced automatic saving alongside explicit `Ctrl+S` saves.
- Archive and recoverable Trash with restoration to the original location and deliberate permanent deletion.
- One-time in-session reminders with best-effort notifications, dialog fallback, and a Reminders view (no background daemon).
- Plain-text/Markdown import as text and selected-note export to text or JSON.
- Validated JSON backup and merge import covering notes, checklists, colours, tags, timestamps, archive/trash state, and reminders.
- Pre-restore recovery snapshot creation and transactional local replacement on restore.
- System, Light, and Dark appearance with native filesystem dialogs and persistent splitter, window, view, sort, and theme settings.

## Interface

Mosayq Pad keeps its workspace centred on browsing, filtering, and editing local notes and checklists with persistent layout, view, sort, and theme state.

- **Grid and List views** — switch between card/grid and list browsing (`Ctrl+1` / `Ctrl+2`).
- **Search and filtering** — multi-term substring search (`Ctrl+F`), colour filtering, and sorting by modified date, created date, or title.
- **Reminders view** — retains unacknowledged one-time reminders requested while the application is running.
- **Documentation & Shortcuts** — built-in documentation (`F1`) and shortcut reference (`Shift+F1`).

## Notes and checklists

Notes can be created, edited, and duplicated locally without cloud accounts or proprietary lock-in.

Checklists support item creation, editing, completion toggling, reordering, removal, and clearing completed entries. Each item can use one of nine colour choices, tags, and pinning to keep active lists easy to spot.

## Archive, trash, and reminders

Items can be moved to **Archive** or **Trash** rather than immediately discarded. Trashed items can be restored to their original location or permanently deleted deliberately.

One-time reminders are requested while Mosayq Pad is open. Notifications are best-effort with a dialog fallback, and unacknowledged reminders remain visible in the Reminders view. There is no background reminder daemon or recurring-reminder scheduler.

## Import, export, and backups

- **Import** — brings UTF-8 text or Markdown files into the collection as plain text.
- **Export** — exports selected notes to text or JSON.
- **JSON backup & merge import** — preserves notes, checklists, colours, tags, timestamps, archive/trash state, and reminders.
- **Recovery-safe restore** — validates backup data first, writes a pre-restore recovery file, and replaces local notes transactionally.

## Data and privacy

Mosayq Pad has no telemetry, accounts, synchronisation, or network dependency at runtime.

The data directory stores the SQLite database (`notes.sqlite3`), settings, and a single-instance lock. SQLite may temporarily create WAL/SHM files, so prefer the built-in JSON backup over copying an open database.

Notes and backups are **not encrypted**. Protect access to your data directory and backup files accordingly; this prototype is not a password vault.

## Appearance

Mosayq Pad supports **System**, **Light**, and **Dark** appearance modes.

On Linux, **System** retains the original Qt platform theme at startup, while **Light** and **Dark** deliberately apply explicit Fusion palettes. Live platform theme changes and frozen targets require native qualification.

## Useful keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl+N` | New text note |
| `Ctrl+Shift+N` | New checklist |
| `Ctrl+S` | Save |
| `Ctrl+F` | Search |
| `Ctrl+1` / `Ctrl+2` | Grid / List |
| `Ctrl+P` | Pin / Unpin |
| `Ctrl+Shift+D` | Duplicate |
| `Ctrl+Shift+A` | Archive / Unarchive |
| `Ctrl+Shift+Delete` | Trash / Restore |
| `Ctrl+R` | Reminder |
| `F1` | Documentation |
| `Shift+F1` | Shortcuts |
| `Ctrl+Q` | Quit |

 

## Running from source

Python 3.10+ and **PyQt6** are recommended, with **PyQt5** supported as a compatibility fallback. Linux source operation is the target of this prototype; Windows source operation is intended but not tested.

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



## Validation

The Python storage implementation is independent of Qt. Run the packaged tests from the source root:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s mosayq_pad/tests -v

```

GUI tests run against the offscreen Qt platform.

## Data directory and configuration

On Linux, the default data directory is:

```text
$XDG_DATA_HOME/brunonlinespace/mosayq-pad/

```

falling back to:

```text
~/.local/share/brunonlinespace/mosayq-pad/

```

On first default launch, valid Mosaic Pad 0.01 data is copied into a new directory that has no database or settings yet, leaving the old directory in place. An existing Mosayq Pad database is never automatically merged or overwritten, and legacy JSON backups remain readable. Explicit `--data-dir` paths isolate stores for testing or portability.

## Scope

Mosayq Pad is an **offline, colour-organised notes and checklists prototype**.

It intentionally omits Markdown rendering, rich-text editing, recurring reminders, OS background services, sync, encryption, sharing, password-vault guarantees, and installer integration. Test it against a separate data directory before relying on it for important notes.

## License

Mosayq Pad is licensed under the **GNU General Public License v3.0 or later (GPL-3.0-or-later)**.

See the root `LICENSE` for the complete licence text.

## Links

* Mosayq Pad: [https://github.com/pythoine/mosayq-pad](https://www.google.com/url?sa=E&source=gmail&q=https://github.com/pythoine/mosayq-pad)
* Issues: [https://github.com/pythoine/mosayq-pad/issues](https://www.google.com/search?q=https://github.com/pythoine/mosayq-pad/issues)
* Suite Pythoine: [https://github.com/pythoine/suite](https://github.com/pythoine/suite)
* Publisher: [https://github.com/brunonlinespace/](https://github.com/brunonlinespace/)

Copyright © 2026 Bruno Machado.
