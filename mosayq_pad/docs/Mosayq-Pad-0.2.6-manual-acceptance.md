# Mosayq Pad 0.2.6 — Desktop acceptance

Use a copied profile or new test profile. 0.2.5 notes require no reset or schema migration.

- [ ] F1 opens the bundled root README; Help opens the modeless new dialogs with correct application identity, exact tagline, direct repo/publisher links and current default/custom profile path.
- [ ] Shift+F1, filter All/each AppMenu and search command/shortcut; close and reopen. Ctrl+Y alias discoverable. Confirm native system light/dark palettes, title bar, global AppMenu, keyboard focus and normal input/clipboard/undo behaviour.
- [ ] Test approved new shortcuts from focused note body, checklist entry, note browser and sidebar; confirm existing Ctrl+Tab, F9, layout, display mode, note Find and clipboard behaviour. In KDE global AppMenu, F10 behaviour may depend on the desktop. Verify platform shortcuts in Windows separately.
- [ ] Settings → Colours still opens management; no duplicate in Edit. Startup screen Calendar persists.
- [ ] Switch colours while editing text and checklist; check cards/content, neutral reset, selected text, links, checkbox states, cursor position, save/reopen and live native palette changes.
- [ ] At wide and narrow widths, inspect planning and scheduling controls, both pane layouts, long recurrence labels, native tooltip content and high DPI. Wide rows align left/right; narrow ones wrap.
- [ ] Move a note to Trash in All notes, filtered search, folder and Calendar; next eligible visible note selected, prior when at end, blank when no notes. Repeat with multiple notes; restore and permanent deletion keep prior safety policy.
- [ ] Enable minimisation to tray in Settings. Minimise, restore via tray icon/Open, create note/checklist via context menu. Check timed autosave, reminders and configured backup policy while hidden. Close and Quit should stop app after saving; a failed save must keep it open. Test setting disabled and no tray; if tray becomes unavailable, restore a hidden window.
- [ ] Confirm no changed backup policy, no database corruption, no app-owned theme and no added runtime dependencies.

Offscreen simulated-tray tests do not certify actual tray integration, display-server behaviour, KDE global menu, or Windows native UI.
