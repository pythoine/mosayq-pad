# Mosayq Pad 0.2.4 — Manual desktop acceptance

Run from freshly extracted source on Fedora/KDE/Wayland. Start with a new isolated profile; do not delete existing notes or backups.

```bash
python main.py --version
python -X faulthandler -u main.py --data-dir "$HOME/mosayq-test-024-$(date +%Y%m%d-%H%M%S)" 2>&1 | tee mosayq-024-desktop.log
```

- [ ] Header logo is small and beside Mosayq Pad; title 0.2.4; menu still present (including KDE global menu if enabled); no custom app theme. Check normal and scaled displays.
- [ ] New text/checklist creation, ordinary Tab/Shift+Tab, typing, arrow/backspace, Ctrl+Tab/Ctrl+Shift+Tab from body, title, tags, checklist composer, list, search and find. Category must change exactly once in main window only.
- [ ] Ctrl+L, F9, Shift+F9, main menu category actions; left/right/hidden sidebar and both layout orientations.
- [ ] Open Settings, Colour Management, Add/Rename dialogue; type normally, try Tab, Ctrl+Tab, Ctrl+Shift+Tab, Enter/Esc/Cancel. Repeat multiple times. Ensure no unexpected category change or crash. Try Backup Manager through Settings; default/custom Apply Policy, verify, close. Repeat original triggering action if identifiable. Test context menu and native popups.
- [ ] Edit note, let autosave finish, switch categories, close and reopen; verify persisted note. If testing unclean termination, use only a disposable profile.
- [ ] Repeat 0.2.3 manual acceptance list for prior features. Test a separate copy of valid schema-11 notes only after the fresh smoke test.
- [ ] Verify Suite reports Extension, not Editor, when testing integration; no file routing/Open/Create integration.

If a crash recurs, retain desktop log, the exact action/dialog/key, and coredump. Do not reset the live database. The faulthandler log may expose the original Python traceback missing in the supplied native dump.

No native desktop acceptance claimed by the automated run.
