# Mosayq Pad 0.2.5 — Validation scope

The companion release validation report contains the exact final archive hash and fresh-extraction results; it is external to the source to avoid self-hashing.

Presentation-only release from exact 0.2.4: changes are app UI, native presentation helpers, five adjustments to presentation assertions in existing tests, six new interface tests, documentation, version and regenerated manifest. Production storage, schema, backup, reminder, calendar and recurrence engines, launcher, package requirements, assets and licence are unchanged.

Run from source root:

```bash
QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s mosayq_pad/tests -v
```

Linux offline qualification (optional QA helper; not a runtime dependency):

```bash
QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. EXPECTED_QT_MAJOR=6 python mosayq_pad/tests/qualification_023_offline.py discover -s mosayq_pad/tests -v
```

Qt5 fallback can be qualified with EXPECTED_QT_MAJOR=5 using a Python interpreter carrying PyQt5 alone. The helper explicitly denies IPv4 and IPv6 socket creation. The manual desktop checklist covers native platform behaviour that an offscreen suite cannot establish.
