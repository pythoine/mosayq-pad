# Mosayq Pad 0.2.3 — Validation summary

30 December 2026 · Consolidation · Parent 0.2.1 (not rejected 0.2.2).

Canonical parent SHA-256 df216324cecf2ae447088f2661bb05a9f5ec948bb16231cfdf6a2741b146366b, 98 files, 97 manifest entries verified. No schema transition; schema 11 retained. No rich formatting, print/PDF, password protection, custom application theme, new dependency or new product feature.

## Integrated stage results

- Exact parent: 354/354 tests on Qt5 5.15.15 and actual Qt6 6.12.1.
- Integrated 0.2.3 stage: **365/365** on PyQt6 6.11.0 / Qt 6.11.2, Python 3.12.16, Linux offscreen, 31.502 seconds. IPv4/IPv6 socket creation denied before suite; explicit binding check. Eleven added named tests; all 354 names retained.
- Seven failed regression assertions reproduced against parent; plain body and checklist Unicode/no-op acceptance, literal custom-colour labels/tooltips, date control bounds, unpaired surrogate rejection corrected. New process-exit/resume and actual native dialog tests pass. Exact future schema-12 synthetic database refused without rewriting; valid source records untouched.
- Actual canonical-version synthetic profile opened with exact note/folder catalogue, no migration, resumable draft; default/custom original point verification, Apply Policy twice and new point/recovery both destinations passed. See comprehensive audit for fingerprint and scope.
- Representative scale assessment and optimized scalar-validation fast path documented in audit; no universal speed or physical power-loss claims.
- Native Fedora/KDE/Wayland and Windows desktop/binary acceptance not claimed. Offscreen actual Qt6 qualifies binding/API and event-loop contracts; user's real desktop qualification remains separate. See manual acceptance checklist.

Final issuance is contingent on clean exact archive verification and complete suite from that extraction; external companion validation report records final hash and results to avoid circular self-hash in this bundled summary.

## Changed scope

Production: app.py (plain native text extraction, checklist modal no-op, literal colour label/tooltip), calendar_ui.py (literal colour tooltip), recurrence_ui.py (date initialization order), knowledge.py (strict Unicode scalar validation). Release metadata only in README.md, suite-pythoine-component.json, __init__.py. Added tests and optional QA scripts; new audit, manual checklist, specification and this summary. SOURCE_MANIFEST.sha256 regenerated. No production source from 0.2.2. Requirements, logo, launcher, license, storage, backup, journal and recurrence algorithms retained byte-identically.

## Reproduction

From source root:
```bash
QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s mosayq_pad/tests -v
```

Optional Linux-only network-denial probe (libseccomp is used by the QA helper, not by Mosayq Pad):
```bash
QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. EXPECTED_QT_MAJOR=6 python mosayq_pad/tests/qualification_023_offline.py discover -s mosayq_pad/tests -v
```

Keep separate copies of canonical profiles; use an unused --data-dir for testing. No restoration from rejected 0.2.2.
