# Mosayq Pad 0.2.7 — corrective consolidation

Issued from the exact 0.2.6 source. No additional feature expansion.

- Repair the outer splitter's index-dependent stretch assignment. The content pane grows; the sidebar remains bounded, with the selected edge, layout and saved width preserved.
- Retire **Minimise to system tray** and its persisted setting, window-hiding callback, tray menu and availability polling. Native minimisation remains. Keep the pre-existing desktop reminder notification transport, where available, and the in-app reminder list. No background-on-close behaviour.
- Use the existing desktop launcher basename `mosayq-pad` for Qt's Linux desktop-file association, with the human application display name. Keep the existing AppStream ID `io.github.brunonlinespace.mosayq-pad`, all Suite identity and routing declarations, canonical entry point, resource paths, native appearance and Windows executable integration unchanged. No new dependencies or factory changes.
- On a retired schema-6 database rejection, display the actual affected directory, offer opening it in the native file manager or selecting a distinct empty directory for this session, or cancel. Never automatically delete, convert, overwrite or move the original. Release existing profile locks before asking. Subsequent alternate-profile launches require the existing `--data-dir` option; no hidden default-profile redirect. Windows normal profile directory is `%LOCALAPPDATA%\brunonlinespace\mosayq-pad`; the older migration source can be the sibling `mosaic-pad`.
- Render checked checklist items with strike-through in both reader and edit modes. The original Qt6 integer/enum mismatch prevented checked-state detection; explicitly set fragment strike-through as well, including link and search overlays. No rich-text storage or editing.
- Keep the root README locked except release marker and obsolete tray-minimisation description. Preserve remaining historical audits and source structure.

## Standards and acceptance boundaries

Reviewed the supplied Pythoine Universal Technical Standards Chunks 01–03 and Suite-Pythoine Package Acceptance Contract 1.3.0 (not a current installed Suite catalogue). Chunk 02 requires that the distinct existing native desktop ID and AppStream ID remain stable. The supplied Suite document's static ID/directory mapping does not list Mosayq Pad; actual acceptance depends on the later installed Suite catalogue. Validate the source contract independently; do not modify Suite or its acceptance policy. Native factory rebuilds and platform integration are separate acceptance gates.

Test real Qt5/Qt6 widgets for both sidebar positions/layouts and restart/resize, checked item states and text overlays, retired setting and normal minimise, and actual startup against a schema-6 fixture including cancellation, fresh profile initiation and migration-source refusal. Run full qualification with networking denied. Native KDE snapping/taskbar identity and Windows packaged startup require user/platform acceptance.
