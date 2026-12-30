"""Gates for the 0.2.6 workflow and native presentation refinement."""
from dataclasses import replace
from unittest.mock import patch
import unittest
from pathlib import Path

from mosayq_pad.tests.test_category_024 import WindowFixture, QTest, W, C, G, q, enum, CTRL, SHIFT
from mosayq_pad.tests.test_interface_025 import actions
from mosayq_pad.app import note_background, ROLE
from mosayq_pad.storage import Note
from mosayq_pad.dialogs import shortcut_catalog

BASE=enum(G.QPalette,"ColorRole","Base")


class Refinement(unittest.TestCase):
    def test_readme_documentation_and_about(self):
        with WindowFixture() as f:
            w=f.window
            with patch.object(G.QDesktopServices,"openUrl",return_value=True) as open_url:
                w.documentation()
                self.assertEqual(Path(open_url.call_args.args[0].toLocalFile()),
                                 Path(__file__).resolve().parents[2]/"README.md")
            d=w.about();f.app.processEvents()
            self.assertEqual(d.size(),C.QSize(640,480));self.assertFalse(d.isModal())
            self.assertIs(w.about(),d)
            labels=[i.text() for i in d.findChildren(W.QLabel)]
            self.assertIn("<b>Friendly. Fast. Focused.</b>",labels)
            details=next(x for x in labels if "Current data location:" in x)
            self.assertIn(str(f.store.path.parent.resolve()),details)
            self.assertIn("https://github.com/pythoine/mosayq-pad",details)
            self.assertNotIn("Retro appearance",details)
            d.close();f.app.processEvents();self.assertIsNone(w.about_dialog)

    def test_live_shortcuts_modeless_inventory_and_filter(self):
        with WindowFixture() as f:
            w=f.window
            a=list(actions(w.menuBar()))
            self.assertFalse(any(x.text()=="Colour Management…" for x in a))
            catalog=shortcut_catalog(w);self.assertEqual(list(catalog),["File","Edit","Note","Folder","Navigate","View","Help"])
            for key in ("Ctrl+PgUp","Ctrl+PgDown","F6","Shift+F6","Ctrl+Shift+C","Ctrl+Shift+I",
                        "Ctrl+Shift+Y","Ctrl+Shift+M","Ctrl+Shift+R","Ctrl+Shift+K","Ctrl+,","F8","F10"):
                matches={id(x) for x in a if G.QKeySequence(key) in x.shortcuts()}
                self.assertEqual(len(matches),1,key)
                self.assertTrue(G.QKeySequence(key).toString(),key)
            self.assertEqual(len({id(x) for x in a if G.QKeySequence("Ctrl+Q") in x.shortcuts()}),1)
            d=w.shortcuts();f.app.processEvents()
            self.assertFalse(d.isModal());self.assertEqual(d.size(),C.QSize(700,560))
            self.assertIs(d,w.shortcuts());self.assertTrue(d.table.alternatingRowColors())
            search=d.findChild(W.QLineEdit);combo=d.findChild(W.QComboBox,"keyboardShortcutsMenu")
            search.setText("shift ctrl i")
            self.assertTrue(any(not d.table.isRowHidden(i) and "Important" in d.table.item(i,0).text()
                                for i in range(d.table.rowCount())))
            combo.setCurrentText("File");self.assertFalse(d.table.isVisible())
            combo.setCurrentText("All");search.setText("Ctrl+,")
            self.assertTrue(any(not d.table.isRowHidden(i) and d.table.item(i,0).text()=="Settings"
                                for i in range(d.table.rowCount())))
            search.setText("Ctrl+Y")
            self.assertTrue(any(not d.table.isRowHidden(i) and d.table.item(i,0).text()=="Redo"
                                for i in range(d.table.rowCount())))
            d.close();f.app.processEvents();self.assertIsNone(w.shortcuts_dialog)

    def test_real_navigation_and_planning_shortcuts(self):
        with WindowFixture() as f:
            w=f.window;w.set_view_mode("list");w.sort.setCurrentIndex(w.sort.findData("title"))
            w.refresh();ordered=w.visible_note_ids()
            w.select_visible_id(ordered[0]);f.app.processEvents()
            def key(name,mods=q("KeyboardModifier","NoModifier")):
                QTest.keyClick(w.windowHandle(),q("Key",name),mods);f.app.processEvents()
            def focus_body():
                (w.editor.body if w.current.kind=="text" else w.editor.item_input).setFocus();f.app.processEvents()
            focus_body();key("Key_PageDown",CTRL)
            self.assertEqual(w.current.id,ordered[1])
            focus_body();key("Key_PageUp",CTRL)
            self.assertEqual(w.current.id,ordered[0])
            focus_body();key("Key_I",CTRL|SHIFT);self.assertTrue(w.flush());self.assertTrue(f.store.get(ordered[0]).important)
            key("Key_Y",CTRL|SHIFT);self.assertTrue(w.flush());self.assertTrue(f.store.get(ordered[0]).my_day_date)
            key("Key_C",CTRL|SHIFT);self.assertTrue(w.flush());self.assertTrue(f.store.get(ordered[0]).completed)
            focus_body();key("Key_F6");self.assertIs(f.app.focusWidget(),w.nav)
            key("Key_F6");self.assertIs(f.app.focusWidget(),w.notes)
            old=w.open_mode;key("Key_F8");self.assertNotEqual(w.open_mode,old)

    def test_trash_stays_in_filtered_view_and_selects_next(self):
        with WindowFixture() as f:
            w=f.window
            notes=[f.store.save(replace(Note.new(),title=f"Test {i}",body="needle",color="blue")) for i in range(3)]
            w.select_view("all");w.sort.setCurrentIndex(w.sort.findData("title"))
            w.search.setText("needle");w.color_filter.setCurrentIndex(w.color_filter.findData("blue"))
            w.filter_changed();w.refresh()
            self.assertEqual(w.visible_note_ids(),[n.id for n in notes])
            w.select_visible_id(notes[1].id);w.editor.body.setPlainText("needle changed")
            w.trash();f.app.processEvents()
            self.assertEqual(w.view,"all");self.assertEqual(w.search.text(),"needle")
            self.assertEqual(w.color_filter.currentData(),"blue");self.assertEqual(w.sort.currentData(),"title")
            self.assertEqual(w.current.id,notes[2].id)
            self.assertEqual(f.store.get(notes[1].id).state,"trashed")
            self.assertEqual(f.store.get(notes[1].id).body,"needle changed")
            w.trash();self.assertEqual(w.current.id,notes[0].id)
            w.trash();self.assertIsNone(w.current);self.assertEqual(w.view,"all")
            self.assertEqual(w.selected_ids,set())

    def test_colours_match_cards_and_live_native_palette(self):
        with WindowFixture() as f:
            w=f.window;original=G.QPalette(f.app.palette())
            n=f.store.save(replace(f.text,color="blue"));w.refresh();f.edit(n);e=w.editor
            expected=note_background(e.palette(),e.colors,"blue")
            self.assertEqual(e.body.palette().color(BASE),expected)
            e.color.setCurrentIndex(e.color.findData("red"))
            self.assertEqual(e.body.palette().color(BASE),note_background(e.palette(),e.colors,"red"))
            self.assertEqual(w.palette(),original);self.assertEqual(e.more.palette().color(BASE),original.color(BASE))
            self.assertTrue(w.flush());self.assertEqual(f.store.get(n.id).color,"red")
            e.body.setPlainText("literal [[link]]");e.body.moveCursor(enum(G.QTextCursor,"MoveOperation","End"))
            cursor=e.body.textCursor().position()
            alternate=G.QPalette(original);alternate.setColor(BASE,G.QColor("#242424"))
            alternate.setColor(enum(G.QPalette,"ColorRole","Text"),G.QColor("#eeeeee"))
            try:
                f.app.setPalette(alternate);f.app.processEvents();QTest.qWait(10)
                self.assertEqual(e.body.palette().color(BASE),note_background(e.palette(),e.colors,"red"))
                self.assertEqual(e.body.textCursor().position(),cursor)
            finally:f.app.setPalette(original);f.app.processEvents()
            w.finish_edit();w.select_view("all");w.show_note(f.store.get(n.id),opening=False)
            self.assertEqual(e.body.palette().color(BASE),note_background(e.palette(),e.colors,"red"))
            w.select_view("all");w.show_note(f.store.get(f.check.id))
            self.assertEqual(e.checks.palette().color(BASE),e.palette().color(BASE))
            e.color.setCurrentIndex(e.color.findData("yellow"))
            self.assertEqual(e.checks.palette().color(BASE),note_background(e.palette(),e.colors,"yellow"))

    def test_planning_actions_single_row_and_wrapped(self):
        with WindowFixture() as f:
            w=f.window;f.edit(f.text);p=w.editor.planning_actions
            w.resize(1400,850);w.set_layout("stacked");f.app.processEvents();QTest.qWait(20)
            self.assertEqual(p.row.direction(),enum(W.QBoxLayout,"Direction","LeftToRight"))
            self.assertEqual(p.left.geometry().top(),p.right.geometry().top())
            self.assertGreaterEqual(p.right.geometry().left(),p.left.geometry().right())
            w.set_layout("side-by-side");w.resize(850,600);f.app.processEvents();QTest.qWait(20)
            # Force a real narrow scheduling row independent of splitter minimums.
            p.resize(300,p.height());p.reflow();f.app.processEvents()
            self.assertEqual(p.row.direction(),enum(W.QBoxLayout,"Direction","TopToBottom"))

    def test_tray_lifecycle_and_unavailable_fallback(self):
        with patch.object(W.QSystemTrayIcon,"isSystemTrayAvailable",return_value=True):
            with WindowFixture() as f:
                w=f.window;self.assertTrue(w.tray_available())
                self.assertEqual([a.text() for a in w.tray_menu.actions() if not a.isSeparator()],
                                 ["Open Mosayq Pad","New note","New checklist","Quit"])
                f.edit(f.text);w.editor.body.setPlainText("Save while hidden")
                w.minimise_to_tray=True
                w.showMinimized();f.app.processEvents();QTest.qWait(20)
                self.assertTrue(w.tray_hidden);self.assertFalse(w.isVisible())
                self.assertTrue(w.remind_timer.isActive());self.assertFalse(w.backups.closed)
                QTest.qWait(600)
                self.assertEqual(f.store.get(f.text.id).body,"Save while hidden")
                w.tray_click(enum(W.QSystemTrayIcon,"ActivationReason","Trigger"));f.app.processEvents()
                self.assertTrue(w.isVisible());self.assertFalse(w.tray_hidden)
                w.showMinimized();f.app.processEvents();QTest.qWait(20)
                self.assertTrue(w.tray_hidden)
                with patch.object(W.QSystemTrayIcon,"isSystemTrayAvailable",return_value=False):
                    w.check_tray();f.app.processEvents()
                    self.assertTrue(w.isVisible());self.assertFalse(w.tray_hidden)
                    w.showMinimized();f.app.processEvents()
                    self.assertFalse(w.tray_hidden)
                w.restore_from_tray()
                # Explicit quit follows the close gate even when currently hidden.
                w.showMinimized();f.app.processEvents();QTest.qWait(20)
                with patch.object(w,"close",return_value=True) as close:
                    w.quit_from_tray();close.assert_called_once()
                self.assertFalse(w.tray_hidden)

    def test_settings_tray_and_colour_management_remain_available(self):
        with patch.object(W.QSystemTrayIcon,"isSystemTrayAvailable",return_value=True):
            with WindowFixture() as f:
                w=f.window
                def inspect(dialog):
                    management=next(i for i in dialog.findChildren(W.QPushButton) if i.text()=="Manage colours and default…")
                    self.assertIsNotNone(management)
                    checkbox=next(i for i in dialog.findChildren(W.QCheckBox) if i.text()=="Minimise to system tray")
                    self.assertTrue(checkbox.isEnabled());checkbox.setChecked(True)
                    buttons=dialog.findChild(W.QDialogButtonBox)
                    buttons.button(enum(W.QDialogButtonBox,"StandardButton","Apply")).click()
                    return 0
                with patch("mosayq_pad.app.execute",side_effect=inspect):w.settings_dialog()
                self.assertTrue(w.minimise_to_tray)
                self.assertTrue(w.settings.value("minimise_to_tray",type=bool))
