# Mosayq Pad 0.2.4 — Corrective consolidation

Approved 30 December 2026. Parent: issued 0.2.3; prior baseline 0.2.1; rejected 0.2.2 excluded.

- Correct Suite classification to Extension, including the application-owned identity test; retain non-routing, non-open, non-create contracts.
- Remove the global keyboard event filter. Preserve native appmenu and category navigation with Ctrl+Tab / Ctrl+Shift+Tab, normal dialog/popup behaviour and other agreed shortcuts (Ctrl+L, F9, Shift+F9).
- Place the existing Mosayq Pad logo directly beside the top-left application-name label. A 24 logical-pixel icon, normal native presentation, no change to branding asset or titlebar.
- Exercise window-level and nested dialog keyboard events in independent subprocesses, preserving modal isolation and keyboard editing. Verify storage after abrupt process termination.
- Retain all unrelated source behavior: fully offline, plain text, schema 11, native theming, unchanged reminder/planning/backup algorithms, existing user features. No password or rich text, printing/PDF or new dependencies.
- Archive crash findings and validation. Maintain root README except current version, canonical root structure, package-local requirements and clean source manifest; no pycache or bytecode.

Release gate: tested exact extracted archive, full suite on actual Qt6 and compatibility Qt5 where available. Separate native desktop acceptance remains required; do not claim the original unidentified native exception is reproduced or universally fixed.
