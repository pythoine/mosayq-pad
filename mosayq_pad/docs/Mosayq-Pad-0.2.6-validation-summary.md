# Mosayq Pad 0.2.6 — Validation scope

The source archive's external companion report records the exact hash and full fresh-extraction test results. This avoids self-hashing. Eight new targeted interface tests cover README routing/About, Nuxpad shortcut inventory/filter, real QWindow shortcut delivery, filtered trash workflow, native colour surfaces/live palette, responsive action alignment, simulated tray lifecycle/unavailability and preference integration. The previous bulk trash test now expects one remaining selected note rather than no selection; its original transaction and target assertions are retained. Root README was explicitly replaced and version marker preserved for the existing identity contract.

Production data/schema 11, backups, recurrence and reminder scheduling engines, launcher, requirements, assets and licence unchanged. Test the package on both bindings, and separately perform manual native desktop acceptance.

From source root:

```bash
QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s mosayq_pad/tests -v
```

Optional Linux QA helper (not an app dependency):

```bash
QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. EXPECTED_QT_MAJOR=6 python mosayq_pad/tests/qualification_023_offline.py discover -s mosayq_pad/tests -v
```

Use EXPECTED_QT_MAJOR=5 with a PyQt5-only interpreter for fallback. The helper denies IPv4/IPv6 socket creation. Native Fedora/KDE/Wayland and Windows validation remains a separate acceptance gate.
