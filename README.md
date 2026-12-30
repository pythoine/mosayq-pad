# Mosayq Pad 0.2.1

**Current release:** `0.2.4`

**Offline, colour-organised notes and checklists.**

Repository: https://github.com/pythoine/mosayq-pad

Mosayq Pad is an independent desktop prototype for Linux using Python and Qt. It does not connect to any cloud service or require an account. No source code or artwork from the supplied ColorNote web project has been incorporated.

## Run

Extract the source archive, enter the extracted directory, then run:

```bash
python3 main.py
```

Python 3.10+ and PyQt6 are recommended. If PyQt6 is not installed, use your distribution's PyQt6 package or a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r mosayq_pad/requirements.txt
python main.py
```

An installed PyQt5 binding is also supported as a compatibility fallback. Windows source operation is intended but not tested. Linux source operation is the target of this prototype.

```bash
python3 main.py --version
python3 main.py --data-dir /path/to/private-notes
```

## Features

- Create, edit and duplicate text notes and checklists.
- Nine colour choices, tags and pinning.
- Grid and list browsing, multi-term substring search, colour filtering, and modified/created/title sorting.
- Checklist creation, editing, completion, reordering, removal and clearing completed items.
- Debounced automatic saving and explicit Ctrl+S.
- Archive and recoverable Trash; restore to original location; deliberate permanent deletion.
- One-time reminders are requested while the application is open. Unacknowledged reminders remain in the Reminders view; notifications are best-effort, with a dialog fallback. No background reminder daemon.
- Import UTF-8 text/Markdown files as plain text; export selected notes to text or JSON.
- JSON backup and merge import, including notes, checklists, colours, tags, timestamps, archive/trash state and reminders. Restore validates first, creates a pre-restore recovery file, then replaces local notes transactionally.
- System, Light and Dark appearance; native filesystem dialogs.
- Persistent splitter/window/view/sort/theme settings.

## Data and privacy

Default Linux data directory: `$XDG_DATA_HOME/brunonlinespace/mosayq-pad/`, falling back to `~/.local/share/brunonlinespace/mosayq-pad/`.

On first default launch, valid Mosaic Pad 0.01 data is copied into the new directory if it has no database or settings; the old directory is retained. An existing Mosayq Pad database is never automatically merged or overwritten. Explicit `--data-dir` values are used as supplied. Legacy JSON backups remain readable.

The directory holds the SQLite database (`notes.sqlite3`), settings and a single-instance lock. SQLite may temporarily create WAL/SHM files; use the built-in JSON backup rather than copying an open database. The `--data-dir` argument selects an isolated store for testing or portability.

If the active database cannot be read, keep it untouched and recover a known-good JSON backup to a **new** directory:

```bash
python3 main.py --recover-backup backup.json --data-dir /path/to/new-recovery
python3 main.py --data-dir /path/to/new-recovery
```

There is no telemetry, account, synchronisation or network dependency at runtime. Notes and backups are **not encrypted**, so protect access to your data directory and backups. This prototype is not a password vault.

## Keyboard shortcuts

| Shortcut | Action |
|---|---|
| Ctrl+N | New text note |
| Ctrl+Shift+N | New checklist |
| Ctrl+S | Save |
| Ctrl+F | Search |
| Ctrl+1 / Ctrl+2 | Grid / List |
| Ctrl+P | Pin / Unpin |
| Ctrl+Shift+D | Duplicate |
| Ctrl+Shift+A | Archive / Unarchive |
| Ctrl+Shift+Delete | Trash / Restore |
| Ctrl+R | Reminder |
| F1 | Documentation |
| Shift+F1 | Shortcuts |
| Ctrl+Q | Quit |

## Development

The Python storage implementation is independent of Qt. To run the packaged tests:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s mosayq_pad/tests -v
```

The GUI tests use the offscreen Qt platform. On Linux the original Qt platform theme is retained in System mode on startup; Light/Dark deliberately use explicit Fusion palettes. Live platform theme changes and frozen targets require native qualification.

## Prototype limitations

Plain-text notes only: Markdown files are imported as text, not rendered. Reminders require the running process; no recurring reminders, OS background service, sync, encryption, rich-text editing, sharing, or installer integration is supplied. Test the prototype with a separate data directory before relying on it for important notes.

## Licence

GPL-3.0-or-later. See the root `LICENSE`.
