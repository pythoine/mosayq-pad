# Mosayq Pad 0.2.4 — Validation scope

30 December 2026. The issued 0.2.3 exact archive is the parent; 0.2.1 is the prior accepted baseline. This release contains a scoped keyboard fix, corrected Extension identity, the small header logo, four new named regression tests, related documentation and version metadata. Three inherited read-only SQLite connection contexts in calendar test fixtures were explicitly closed after Python 3.13 exposed ResourceWarnings; no production storage changes or test-assertion changes.

The new tests cover structural removal of the global filter, non-key wrapper rejection, native QWindow delivery in main input controls, nested generic dialogs entered via an actual mouse event, actual Settings → Colour Management → New colour input, Settings → Backup Manager and menu popup; no category action inside these dialogs, normal typing/navigation/cancel, shortcuts active after closing. The existing logo is compared against the scaled original. The process durability probe waits for the real timer-driven autosave, exits abruptly while a nested dialog is executing, reopens SQLite and verifies integrity, saved body and unaffected note identity. The original 0.2.3 checkpoint/resume test is retained.

The external companion validation report gives exact archive SHA-256, test results and runtime versions. This avoids circular self-hashing of the bundled source. The archive's source manifest covers every other regular file. This summary is not a claim of native KDE acceptance or reproduction of the missing Python exception.

Run from source root:
```bash
QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s mosayq_pad/tests -v
QT_QPA_PLATFORM=offscreen QT_SCALE_FACTOR=2 PYTHONDONTWRITEBYTECODE=1 python -m unittest mosayq_pad.tests.test_category_024.CategoryScope.test_header_uses_existing_icon_beside_name -v
```

Optional Linux offline qualification using bundled 0.2.3 QA helper (not an app dependency):
```bash
QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. EXPECTED_QT_MAJOR=6 python mosayq_pad/tests/qualification_023_offline.py discover -s mosayq_pad/tests -v
```

Native Fedora/KDE/Wayland acceptance is a separate required gate; see manual acceptance checklist. No source from rejected 0.2.2 reintroduced. Schema remains 11, no new dependencies, and storage/backup/reminder code is unchanged.
