# Mosayq Pad 0.2.4 — Coredump investigation and corrective scope

30 December 2026. The 0.2.3 desktop candidate failed acceptance; 0.2.2 remains rejected. 0.2.1 was the prior accepted baseline. 0.2.4 builds on the exact 0.2.3 source (SHA-256 8f97d25612b92f1a78eea644dab21b31d3eb366a9d6d345cb8ff3bd71cb6e6a9) to retain the audited corrections without reintroducing rejected rich text. It is a new candidate pending native desktop acceptance.

## Evidence

Two supplied crash reports are byte-identical (SHA-256 9edc66ff0299ad27176150472f52416cebb721d33016023d1875bf264f8bf6e6). They describe one SIGABRT on Fedora 44, KDE Plasma/Wayland, Python 3.14.11, PyQt6 6.11.0, Qt 6.11.3 and PyQt6-SIP package 13.11.1. Personal filesystem paths and the raw core report are not bundled.

Relevant native stack: `abort → qAbort → QMessageLogger::fatal → pyqt6_err_print → sip_api_parse_result_ex → sipQMainWindow::eventFilter → sendThroughApplicationEventFilters`. The calling stack includes `QWidgetWindow::event`, `processKeyEvent` and two `QDialog::exec` frames, one entered through a button-click path. This identifies the fatal Python/Qt callback boundary in the application-wide MainWindow filter, while a nested dialog was handling a keyboard event. It does not disclose the original Python exception, specific key or exact dialog; the precise exception and native-desktop reproduction are unconfirmed.

The global filter at 0.2.3 app.py:2760 was unchanged from the exact 0.2.1 source (SHA-256 df216324cecf2ae447088f2661bb05a9f5ec948bb16231cfdf6a2741b146366b). The old regression test used widget-level QTest delivery and a single shown modal, not the native-window receiver and nested exec path in this report. Previous passing automated results were insufficient for desktop acceptance.

## Findings and disposition

| ID | Finding | 0.2.4 corrective action |
|---|---|---|
| C24-01 | Application-wide keyboard event filter exposed the MainWindow Python override to unrelated windows, modal and popup event traffic. | Remove that override and QApplication installation/removal entirely. Keep native window-scoped QAction shortcuts, with a dedicated QObject filter installed only on known main-window inputs and their scroll viewports that may claim Ctrl+Tab. Require a genuine QKeyEvent; return explicit booleans and leave dialogs/popups and ordinary keys alone. No global fail-open exception handler. |
| C24-02 | Existing tests missed delivery through QWindow and nested executing modal dialogs. | New subprocess tests use QTest's QWindow overload, three nested-dialog cycles, actual settings/colour/input/backup dialogs, ordinary keys and popup escape. The entire subprocess must exit successfully. Structural test rejects application-global installation. |
| C24-03 | Suite identity classified a local notes database as Editor, and its test reinforced that error. | Set component_kind to extension in the manifest and contract test. Routing, open, create and registered extensions stay false/false/false/empty. No arbitrary-document editor integration. |
| C24-04 | Requested small brand icon in top-left content header. | Reuse the exact approved PNG at 24 logical pixels, immediately to the left of the unchanged app-name label; native layout with 6px gap. Scale original pixels explicitly so Qt does not apply DPR twice. No custom themes or additional imagery. |
| C24-05 | Unexpected termination could interrupt work; no database corruption established by this coredump. | New process probe waits for the real autosave timer, exits abruptly inside a dialog without graceful shutdown, verifies SQLite integrity and independent note identity/metadata. Existing interrupted-draft recovery test retained. No storage schema or engine changes. Three inherited test-only calendar connection leaks were traced with Python 3.13 allocation logging and closed explicitly; assertions retained. |

## Limits

The replacement structurally removes the specific global callback from the reported stack and passes representative Qt window-event tests. It cannot establish that the unknown original Python exception or every native Wayland/compositor path is fixed. Offscreen QWindow input exercises Qt's window event path, not actual KDE hardware/compositor delivery. Runtime qualification in this environment uses Linux Python 3.12/Qt6 and Python 3.13/Qt5, not Fedora's Python 3.14/Qt 6.11.3. No native Fedora/Wayland, Windows or frozen-binary acceptance is asserted. No profile deletion or restoration is needed for a valid schema-11 database; preserve the existing data and use a separate test profile for risky reproduction.
