# Mosayq Pad 0.2.7 — qualification scope

The external companion validation report identifies the final exact archive hash and observed full-suite results; this avoids a self-referential manifest. The 0.2.6 tray-minimisation acceptance tests are superseded by targeted 0.2.7 tests for feature removal, native minimise, reminder notification transport and continued autosave. All unrelated 0.2.6 gates remain.

Original source tests and the new corrective tests can be run using:

    QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s mosayq_pad/tests -v

Optional Linux QA helper (not a runtime dependency):

    QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. EXPECTED_QT_MAJOR=6 python mosayq_pad/tests/qualification_023_offline.py discover -s mosayq_pad/tests -v

Use EXPECTED_QT_MAJOR=5 for a Qt5-only environment. Test separately on actual KDE/Wayland with a built AppImage and actual Windows OneFile/OneDir executables; offscreen tests are not native shell-integration certification. Actual Suite installation requires the current catalogue and validator.
