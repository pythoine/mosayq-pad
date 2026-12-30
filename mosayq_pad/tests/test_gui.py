"""Headless GUI regression tests using either Qt binding."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
try:
    from mosayq_pad.qt import QtCore as C, QtWidgets as W, QtGui as G, q, enum
    from mosayq_pad.app import MainWindow
    from mosayq_pad.storage import Store
    HAS_QT = True
except ImportError:
    HAS_QT = False

@unittest.skipUnless(HAS_QT,"PyQt is not installed")
class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = W.QApplication.instance() or W.QApplication([])


    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.store = Store(root/"notes.sqlite3")
        self.settings = C.QSettings(str(root/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
        self.settings.setValue("open_existing_notes","reader")
        self.window = MainWindow(self.store,self.settings)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        with patch("mosayq_pad.app.execute",side_effect=AssertionError("Unexpected prompt")):
            self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        self.store.close()
        self.tmp.cleanup()

    def create_note(self,title="Example",body="Text"):
        self.window.create("text")
        self.window.editor.title.setText(title)
        self.window.editor.body.setPlainText(body)
        self.assertTrue(self.window.flush())
        self.window.finish_edit()
        return self.window.current.id

    def test_bulk_export_menu_separate_from_backups(self):
        file=self.window.menuBar().actions()[0].menu()
        menus={a.text():a.menu() for a in file.actions() if a.menu()}
        self.assertIn("Export",menus)
        self.assertIn("Backup",menus)
        exports={a.text():a.menu() for a in menus["Export"].actions()}
        self.assertEqual(list(exports),["Current Note…","Selected Notes","All Notes"])
        self.assertEqual([a.text() for a in exports["All Notes"].actions()],["Single Document…","Individual Files…"])
        self.assertEqual([a.text() for a in exports["Selected Notes"].actions()],["Single Document…","Individual Files…"])
        self.assertEqual([a.text() for a in menus["Backup"].actions() if not a.isSeparator()],
                         ["Current Note (JSON)…","All Notes…","Backup Manager…","Restore Backup…"])

    def test_bulk_export_all_despite_filter_and_pending_edit(self):
        from mosayq_pad.storage import Note
        w=self.window
        self.create_note("Visible","Original")
        self.store.save(replace(Note.new(),title="Hidden",body="Other note"))
        w.search.setText("Visible")
        w.filter_changed()
        self.assertEqual(w.notes.count(),1)
        w.begin_edit()
        w.editor.body.setPlainText("Pending edit")
        target=Path(self.tmp.name)/"all.md"
        with patch.object(w,"export_scope_dialog",return_value=(True,False,None)), patch.object(W.QFileDialog,"getSaveFileName",return_value=(str(target),"Markdown (*.md)")):
            w.export_all(False)
        content=target.read_text()
        self.assertIn("Pending edit",content)
        self.assertIn("Other note",content)
        self.assertIn("Exported 2 notes",w.statusBar().currentMessage())

    def test_bulk_export_individual_archived_trash(self):
        from mosayq_pad.storage import Note
        w=self.window
        self.create_note("Active")
        self.store.save(replace(Note.new(),title="Archived",state="archived"))
        self.store.save(replace(Note.new(),title="Trashed",state="trashed"))
        with patch.object(w,"export_scope_dialog",return_value=(True,True,"md")), patch.object(W.QFileDialog,"getExistingDirectory",return_value=self.tmp.name):
            w.export_all(True)
        folder=next(Path(self.tmp.name).glob("Mosayq-Pad-notes-*"))
        self.assertEqual(len(list(folder.glob("*.md"))),3)

    def test_bulk_export_default_scope_and_cancel(self):
        w=self.window
        with patch("mosayq_pad.app.execute",return_value=1):
            self.assertEqual(w.export_scope_dialog(True),(True,False,"txt"))
            self.assertEqual(w.export_scope_dialog(False),(True,False,None))
        with patch.object(w,"export_scope_dialog",return_value=None), patch.object(W.QFileDialog,"getSaveFileName") as picker:
            w.export_all(False)
            picker.assert_not_called()

    def test_appended_extension_overwrite_requires_confirmation(self):
        w=self.window
        target=Path(self.tmp.name)/"existing.md"
        target.write_text("original")
        with patch.object(W.QFileDialog,"getSaveFileName",return_value=(str(target.with_suffix("")),"Markdown (*.md)")), patch("mosayq_pad.app.confirm",return_value=False):
            self.assertIsNone(w.readable_save_path("Export","note"))
        self.assertEqual(target.read_text(),"original")

    def test_current_note_export_format_and_tags(self):
        w=self.window
        self.create_note("A title")
        w.begin_edit()
        w.editor.tags.setText("work, personal")
        target=Path(self.tmp.name)/"note"
        with patch.object(W.QFileDialog,"getSaveFileName",return_value=(str(target),"Markdown (*.md)")):
            w.export_text()
        content=target.with_suffix(".md").read_text()
        self.assertIn("# A title",content)
        self.assertIn("work",content)
        self.assertIn("personal",content)

    def test_create_edit_switch(self):
        a = self.create_note("First")
        self.window.begin_edit()
        self.window.editor.body.setPlainText("Pending edit")
        with patch("mosayq_pad.app.execute",side_effect=AssertionError("Unexpected prompt")):
            b = self.create_note("Second")
        self.assertNotEqual(a,b)
        self.assertEqual(self.store.get(a).body,"Pending edit")
        self.assertEqual(self.store.get(b).title,"Second")

    def test_checklist_add_toggle_reorder_remove(self):
        w=self.window
        w.create("checklist")
        for text in ("One","Two","Three"):
            w.editor.item_input.setText(text)
            w.editor.add_item()
        w.editor.checks.setCurrentRow(2)
        w.editor.move_item(-1)
        w.editor.checks.item(1).setCheckState(q("CheckState","Checked"))
        with patch("mosayq_pad.app.confirm",return_value=True):
            w.editor.clear_completed()
        w.editor.checks.setCurrentRow(1)
        w.editor.remove_item()
        self.assertTrue(w.flush())
        items=self.store.get(w.current.id).items
        self.assertEqual([(i["text"],i["done"]) for i in items],[("One",False)])
        self.assertTrue(items[0]["id"])

    def test_pin_archive_trash_restore(self):
        w=self.window
        ident=self.create_note()
        w.toggle_pin()
        self.assertTrue(self.store.get(ident).pinned)
        w.archive()
        archived=self.store.get(ident)
        self.assertEqual(archived.state,"archived")
        w.show_note(archived)
        w.trash()
        trashed=self.store.get(ident)
        self.assertEqual(trashed.state,"trashed")
        w.show_note(trashed)
        self.assertTrue(w.editor.body.isReadOnly())
        w.trash()
        self.assertEqual(self.store.get(ident).state,"archived")

    def test_search_and_color(self):
        w=self.window
        a=self.create_note("Apples","Fruit")
        w.begin_edit()
        w.editor.color.setCurrentIndex(w.editor.color.findData("yellow"))
        w.editor.tags.setText("food, groceries")
        w.flush()
        self.create_note("Other")
        w.search.setText("groceries")
        w.refresh()
        self.assertEqual(w.notes.count(),1)
        self.assertEqual(w.notes.item(0).data(q("ItemDataRole","UserRole")).id,a)
        w.color_filter.setCurrentIndex(w.color_filter.findData("blue"))
        self.assertEqual(w.notes.count(),0)

    def test_view_mode_and_themes(self):
        self.create_note()
        w=self.window
        from native_palette_probe import platform_palette
        for mode in ("Dark","Light","System"):
            with platform_palette(self.app,mode) as palette:
                self.assertEqual(w.palette(),palette)
                self.assertFalse(self.settings.contains("theme"))
                self.assertFalse(hasattr(w,"apply_theme"))
                self.app.processEvents()
        w.set_view_mode(False)
        self.assertEqual(self.settings.value("view"),"list")
        w.set_view_mode(True)
        self.assertEqual(w.notes.count(),1)
        self.assertFalse(w.grab().isNull())

    def test_grid_has_two_columns_at_default_width(self):
        w=self.window
        self.create_note("A")
        self.create_note("B")
        w.resize(1250,760)
        self.app.processEvents()
        w.refresh()
        self.app.processEvents()
        first=w.notes.visualItemRect(w.notes.item(0))
        second=w.notes.visualItemRect(w.notes.item(1))
        self.assertGreater(second.x(),first.x())
        self.assertEqual(first.y(),second.y())

    def test_automatic_database_save_timer(self):
        ident=self.create_note()
        self.window.begin_edit()
        self.window.editor.body.setPlainText("Automatically recovered")
        loop=C.QEventLoop()
        C.QTimer.singleShot(650,loop.quit)
        (getattr(loop,"exec",None) or loop.exec_)()
        self.assertEqual(self.store.get(ident).body,"Automatically recovered")
        self.assertFalse(self.window.journal.path.exists())
        self.assertTrue(self.window.editing)
        self.assertTrue(self.window.flush())
        self.assertEqual(self.store.get(ident).body,"Automatically recovered")

    def test_imported_comma_tag_preserved_on_edit(self):
        from mosayq_pad.storage import Note
        w=self.window
        n=self.store.save(replace(Note.new(),title="Original",tags=["one,two","Café"]))
        w.show_note(n)
        w.begin_edit()
        w.editor.title.setText("Renamed")
        self.assertTrue(w.flush())
        self.assertEqual(self.store.get(n.id).tags,["one,two","Café"])
        w.editor.tags.setText('"tag, with comma", second')
        self.assertTrue(w.flush())
        self.assertEqual(self.store.get(n.id).tags,["tag, with comma","second"])

    def test_filter_deselects_note_and_disables_actions(self):
        w=self.window
        self.create_note("Visible")
        w.search.setText("no-match")
        w.filter_changed()
        self.assertEqual(w.notes.count(),0)
        self.assertIsNone(w.current)
        self.assertFalse(w.note_actions["trash"].isEnabled())

    def test_explicit_save_outside_filter_retains_editor_with_notice(self):
        w=self.window
        ident=self.create_note("Before")
        w.search.setText("Before")
        w.filter_changed()
        w.begin_edit()
        w.editor.title.setText("After")
        self.assertTrue(w.flush())
        self.assertEqual(w.current.id,ident)
        self.assertTrue(w.editor.outside.isVisible())

    def test_corrupt_row_refresh_is_guarded(self):
        ident=self.create_note()
        self.store.db.execute("UPDATE notes SET payload=? WHERE id=?",("bad",ident))
        self.store.db.commit()
        self.window.refresh()
        self.assertIn("Cannot read notes",self.window.statusBar().currentMessage())

    def test_malformed_settings_are_ignored(self):
        root=Path(self.tmp.name)
        bad=C.QSettings(str(root/"malformed.ini"),enum(C.QSettings,"Format","IniFormat"))
        bad.setValue("geometry","bad")
        bad.setValue("splitter","bad")
        other=MainWindow(self.store,bad)
        other.close()
        other.deleteLater()

    def test_reminder_unacknowledged_remains_due(self):
        ident=self.create_note()
        w=self.window
        w.update_current(reminder="2000-01-01T00:00:00+00:00",reminded=False)
        with patch("mosayq_pad.app.confirm",return_value=False) as ask:
            w.check_reminders()
            w.check_reminders()
            self.assertEqual(ask.call_count,0)
            self.assertFalse(w.due_button.isHidden())
        self.assertFalse(self.store.get(ident).reminded)
        self.assertEqual(len(self.store.due()),1)

    def test_pending_checklist_auto_finalise(self):
        w=self.window
        w.create("checklist")
        ident=w.current.id
        w.editor.item_input.setText("Pending\nMultiline")
        with patch("mosayq_pad.app.execute",side_effect=AssertionError("Unexpected prompt")):
            self.assertTrue(w.prepare_leave())
        self.assertEqual(self.store.get(ident).items[0]["text"],"Pending\nMultiline")
        self.assertEqual(len(self.store.get(ident).items),1)
        self.assertEqual(w.editor.item_input.text(),"")

    def test_duplicate(self):
        first=self.create_note()
        with patch.object(self.window,"duplicate_options",return_value=(True,False)):
            self.window.duplicate()
        self.assertNotEqual(self.window.current.id,first)
        self.assertEqual(len(self.store.all()),2)

    def test_pending_edit_saved_on_close(self):
        ident=self.create_note()
        self.window.begin_edit()
        self.window.editor.body.setPlainText("Latest")
        with patch("mosayq_pad.app.execute",side_effect=AssertionError("Unexpected prompt")):
            self.window.close()
        self.assertEqual(self.store.get(ident).body,"Latest")

    def test_due_reminder_preserves_pending_edit(self):
        ident=self.create_note()
        w=self.window
        w.update_current(reminder="2000-01-01T00:00:00+00:00",reminded=False)
        w.begin_edit()
        w.editor.body.setPlainText("Pending")
        with patch("mosayq_pad.app.confirm",return_value=True):
            w.check_reminders()
        n=self.store.get(ident)
        self.assertFalse(n.reminded)
        self.assertEqual(n.body,"Text")
        self.assertTrue(w.flush())
        self.assertFalse(self.store.get(ident).reminded)
        w.reminder_action("ack")
        self.assertTrue(self.store.get(ident).reminded)
        self.assertEqual(self.store.get(ident).body,"Pending")

    def test_permanent_delete_only_from_trash(self):
        ident=self.create_note()
        w=self.window
        w.delete_permanent()
        self.assertIsNotNone(self.store.get(ident))
        w.trash()
        w.show_note(self.store.get(ident))
        with patch("mosayq_pad.app.confirm",return_value=True):
            w.delete_permanent()
        self.assertIsNone(self.store.get(ident))
