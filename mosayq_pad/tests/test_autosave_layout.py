"""0.0.6 desktop editing, autosave, recovery and presentation contracts."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from mosayq_pad.storage import Note, Store, new_item
try:
    from mosayq_pad.qt import QtCore as C, QtGui as G, QtWidgets as W, QT_MAJOR, enum, q
    from mosayq_pad.app import MainWindow, ROLE, PANE_LAYOUTS, BROWSE_MODES
    if QT_MAJOR==5: from PyQt5.QtTest import QTest
    else: from PyQt6.QtTest import QTest
    HAS_QT=True
except ImportError:
    HAS_QT=False

@unittest.skipUnless(HAS_QT,"No Qt binding")
class AutoSaveLayout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=W.QApplication.instance() or W.QApplication([])


    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.store=Store(self.root/"notes.sqlite3")
        self.settings=C.QSettings(str(self.root/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
        self.open_window()
        self.prompt=patch("mosayq_pad.app.execute",side_effect=AssertionError("Unexpected modal dialog"))
        self.prompt.start()
        self.addCleanup(self.prompt.stop)

    def open_window(self):
        self.w=MainWindow(self.store,self.settings)
        self.w.resize(1280,850); self.w.show(); self.app.processEvents()

    def tearDown(self):
        self.w.close(); self.w.deleteLater(); self.app.processEvents()
        self.store.close(); self.temp.cleanup()

    def restart(self):
        self.assertTrue(self.w.close())
        self.w.deleteLater(); self.app.processEvents()
        self.settings=C.QSettings(str(self.root/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
        self.open_window()

    def save(self,kind="text",**fields):
        n=self.store.save(replace(Note.new(kind),**fields))
        self.w.refresh()
        return n

    def select(self,n):
        for i in range(self.w.notes.count()):
            item=self.w.notes.item(i)
            if item.data(ROLE).id==n.id:
                self.w.notes.setCurrentItem(item,enum(C.QItemSelectionModel,"SelectionFlag","ClearAndSelect"))
                self.app.processEvents()
                self.assertEqual(self.w.current.id,n.id)
                return
        self.fail("Note absent from current view")

    def test_existing_default_edit_and_preference_reader(self):
        a=self.save(title="a"); b=self.save(title="b")
        self.assertEqual(self.w.open_mode,"edit")
        self.select(a); self.assertTrue(self.w.editing); self.assertFalse(self.w.editor.body.isReadOnly())
        self.w.editor.done.click(); self.assertFalse(self.w.editing)
        self.select(b); self.assertTrue(self.w.editing)
        self.w.set_open_mode("reader"); self.assertTrue(self.w.editing)
        self.select(a); self.assertFalse(self.w.editing)
        self.w.editor.edit.click(); self.assertTrue(self.w.editing)
        self.assertEqual(self.store.get(a.id),a); self.assertEqual(self.store.get(b.id),b)
        self.restart(); self.assertEqual(self.w.open_mode,"reader")
        self.select(b); self.assertFalse(self.w.editing)

    def test_archive_trash_and_new(self):
        a=self.save(title="archive",state="archived")
        t=self.save(title="trash",state="trashed")
        self.w.select_view("archive"); self.select(a); self.assertTrue(self.w.editing)
        self.w.select_view("trash"); self.select(t); self.assertFalse(self.w.editing)
        self.assertTrue(self.w.editor.body.isReadOnly())
        self.w.set_open_mode("reader"); self.w.create("checklist")
        self.assertTrue(self.w.editing); self.assertEqual(self.w.current.kind,"checklist")
        self.assertEqual(self.store.all().__len__(),2)

    def test_debounce_db_and_timestamp(self):
        n=self.save(title="a",body="original")
        self.select(n); e=self.w.editor
        e.body.setPlainText("edited"); self.assertEqual(self.store.get(n.id),n)
        QTest.qWait(750); self.assertEqual(self.store.get(n.id).body,"edited")
        self.assertTrue(self.w.editing); self.assertFalse(self.w.dirty)
        saved=self.store.get(n.id); QTest.qWait(600)
        self.assertEqual(self.store.get(n.id),saved)

    def test_continuous_typing_periodic_flush(self):
        n=self.save(title="a"); self.select(n)
        for i in range(16):
            self.w.editor.body.insertPlainText("x"); QTest.qWait(145)
        self.assertGreater(len(self.store.get(n.id).body),0)
        self.assertTrue(self.w.flush()); self.assertEqual(self.store.get(n.id).body,"x"*16)

    def test_last_keystroke_navigation_and_close(self):
        a=self.save(title="a"); b=self.save(title="b")
        self.select(a); self.w.editor.body.setPlainText("last keystroke")
        self.select(b); self.assertEqual(self.store.get(a.id).body,"last keystroke")
        self.w.editor.title.setText("b updated"); self.restart()
        self.assertEqual(self.store.get(b.id).title,"b updated")

    def test_filter_retains_editor_history_and_find_when_visible(self):
        n=self.save(title="keep",body="original")
        self.select(n); e=self.w.editor
        e.body.moveCursor(enum(G.QTextCursor,"MoveOperation","End"))
        QTest.keyClicks(e.body," suffix")
        self.assertTrue(e.body.document().isUndoAvailable())
        e.open_find(); e.find_input.setText("original")
        self.w.search.setText("keep"); self.w.filter_changed()
        self.assertTrue(self.w.editing); self.assertEqual(self.w.editor,e)
        self.assertFalse(e.find_bar.isHidden()); self.assertTrue(e.body.document().isUndoAvailable())
        self.assertEqual(self.store.get(n.id).body,"original suffix")
        e.body.undo(); self.w.flush(); self.assertEqual(self.store.get(n.id).body,"original")
        self.w.search.setText("no match"); self.w.filter_changed()
        self.assertIsNone(self.w.current); self.assertFalse(self.w.editing)

    def test_blank_and_first_meaningful_then_clear(self):
        w=self.w; w.create("text"); ident=w.current.id
        w.editor.title.setText("   "); w.editor.tags.setText("tag"); w.autosave()
        self.assertIsNone(self.store.get(ident)); w.finish_edit()
        self.assertFalse(self.store.all())
        w.create("text"); ident=w.current.id; w.editor.title.setText("title only")
        self.assertTrue(w.autosave()); self.assertEqual(self.store.get(ident).title,"title only")
        w.editor.title.clear(); w.autosave()
        self.assertEqual(self.store.get(ident).title,""); self.assertEqual(len(self.store.all()),1)

    def test_pending_composer_not_submitted_by_timer(self):
        w=self.w; w.create("checklist"); ident=w.current.id
        pending="  multiline\nCafé 😀  "
        w.editor.item_input.setText(pending)
        self.assertTrue(w.autosave()); self.assertIsNone(self.store.get(ident))
        self.assertEqual(w.journal.read()[2],pending)
        w.set_layout("stacked"); self.assertEqual(w.editor.item_input.text(),pending)
        self.assertIsNone(self.store.get(ident))
        w.finish_edit(); saved=self.store.get(ident)
        self.assertEqual([i["text"] for i in saved.items],[pending])
        self.assertFalse(w.journal.path.exists())

    def test_pending_rebase_then_transaction_failure_and_retry(self):
        n=self.save("checklist",title="old",items=[new_item("same")]); self.select(n)
        w=self.w; w.editor.title.setText("new"); w.editor.item_input.setText("same\nsecond")
        self.assertTrue(w.autosave()); saved=self.store.get(n.id)
        self.assertEqual(saved.title,"new"); self.assertEqual(saved.items,n.items)
        self.assertEqual(w.journal.read()[0],saved)
        with patch.object(self.store,"commit_draft",side_effect=OSError("database full")):
            self.assertFalse(w.flush()); self.assertEqual(self.store.get(n.id),saved)
            self.assertTrue(w.editing); self.assertTrue(w.retry_save_button.isVisible())
            self.assertEqual(len(w.editor.items),2)
        ident=w.editor.items[-1]["id"]
        self.assertTrue(w.flush()); self.assertEqual(len(self.store.get(n.id).items),2)
        self.assertEqual(self.store.get(n.id).items[-1]["id"],ident)
        self.assertFalse(w.retry_save_button.isVisible())

    def test_checkpoint_failure_commit_truthful(self):
        n=self.save(title="old"); self.select(n); w=self.w
        w.editor.title.setText("new")
        with patch.object(w.journal,"write",side_effect=OSError("checkpoint denied")):
            self.assertTrue(w.autosave())
        self.assertEqual(self.store.get(n.id).title,"new")
        self.assertIn("Saved locally",w.statusBar().currentMessage())
        self.assertIn("checkpoint failed",w.statusBar().currentMessage())

    def test_clear_failure_retains_commit_and_retry(self):
        n=self.save(title="old"); self.select(n); w=self.w
        w.editor.title.setText("first")
        with patch.object(w.journal,"clear",side_effect=OSError("injected")):
            self.assertTrue(w.autosave()); self.assertEqual(self.store.get(n.id).title,"first")
            w.editor.title.setText("second"); self.assertFalse(w.flush())
            self.assertTrue(w.journal.path.exists())
        self.assertTrue(w.flush()); self.assertEqual(self.store.get(n.id).title,"second")
        self.assertFalse(w.journal.path.exists())

    def test_precommit_journal_recovery_with_pending(self):
        n=self.save("checklist",title="old",items=[new_item("first")])
        draft=replace(n,title="committed")
        w=self.w; w.journal.write(n,draft,"pending\nitem")
        saved=self.store.commit_draft(n,draft)
        self.assertEqual(w.journal.classify(self.store,n,draft,"pending\nitem"),"resume")
        def resume(box):
            next(b for b in box.buttons() if b.text()=="Resume").click()
        with patch("mosayq_pad.app.execute",side_effect=resume): w.recover_draft()
        self.assertEqual(w.edit_base,saved); self.assertEqual(w.editor.item_input.text(),"pending\nitem")
        w.finish_edit(); self.assertEqual([i["text"] for i in self.store.get(n.id).items],["first","pending\nitem"])

    def test_undo_across_autosave_checklist(self):
        n=self.save("checklist",title="old",items=[new_item("one"),new_item("two")]); self.select(n)
        w=self.w; e=w.editor
        e.check_all(True); w.autosave(); self.assertEqual(self.store.get(n.id).progress,(2,2))
        e.undo(); w.autosave(); self.assertEqual(self.store.get(n.id).items,n.items)
        e.redo(); w.autosave(); self.assertEqual(self.store.get(n.id).progress,(2,2))
        self.assertEqual([i["id"] for i in self.store.get(n.id).items],[i["id"] for i in n.items])

    def test_layout_preserves_live_editor_and_no_writes(self):
        n=self.save("checklist",title="old",items=[new_item("one")]); self.select(n)
        w=self.w; e=w.editor; e.title.setText("draft")
        e.item_input.setText("pending"); e.open_find(); e.find_input.setText("one")
        for mode in ("stacked","side-by-side")*3:
            w.set_layout(mode); self.app.processEvents()
            self.assertIs(w.editor,e); self.assertTrue(w.editing)
            self.assertEqual(w.current.id,n.id); self.assertEqual(e.title.text(),"draft")
            self.assertEqual(e.item_input.text(),"pending"); self.assertFalse(e.find_bar.isHidden())
        # Layout switching itself never commits or submits the pending item.
        self.assertEqual(self.store.get(n.id),n)

    def test_layout_matrix_empty_alignment_and_reachable_editor(self):
        n=self.save("checklist",title="check",items=[new_item("multiple\nlines")])
        w=self.w
        from native_palette_probe import platform_palette
        for mode in PANE_LAYOUTS:
            w.set_layout(mode)
            for theme in ("System","Light","Dark"):
                with platform_palette(self.app,theme):
                    for browse in BROWSE_MODES:
                        with self.subTest(mode=mode,theme=theme,browse=browse):
                            w.set_view_mode(browse)
                            w.select_view("trash"); self.app.processEvents()
                            origin=w.content_splitter.widget(0).mapToGlobal(C.QPoint()).y()
                            self.assertLess(w.view_title.mapToGlobal(C.QPoint()).y()-origin,35)
                            self.assertLess(w.blank_list.mapToGlobal(C.QPoint()).y()-origin,85)
                            editor_origin=w.editor_pages.mapToGlobal(C.QPoint()).y()
                            label=w.editor_pages.currentWidget().layout().itemAt(0).widget()
                            self.assertLess(label.mapToGlobal(C.QPoint()).y()-editor_origin,35)
                            w.select_view("all"); self.select(n)
                            self.assertFalse(w.grab().isNull())
                            self.assertTrue(w.editor_scroll.widgetResizable())
        self.assertEqual(self.store.get(n.id),n)

    def test_layout_geometry_persistence_and_invalid_values(self):
        w=self.w; w.set_layout("side-by-side"); w.content_splitter.setSizes([350,650])
        self.app.processEvents(); a=w.content_splitter.sizes()
        w.set_layout("stacked"); w.content_splitter.setSizes([420,280])
        self.app.processEvents(); b=w.content_splitter.sizes()
        self.restart(); w=self.w; self.assertEqual(w.pane_layout,"stacked")
        self.assertAlmostEqual(w.content_splitter.sizes()[0]/sum(w.content_splitter.sizes()),b[0]/sum(b),delta=.07)
        w.set_layout("side-by-side")
        self.assertAlmostEqual(w.content_splitter.sizes()[0]/sum(w.content_splitter.sizes()),a[0]/sum(a),delta=.07)
        w.settings.setValue("open_existing_notes","invalid")
        self.restart(); self.assertEqual(self.w.open_mode,"edit")

    def test_settings_apply_cancel_native_controls(self):
        w=self.w
        def operate(dialog,apply):
            combos={c.accessibleName():c for c in dialog.findChildren(W.QComboBox)}
            for name,value in (("Layout","stacked"),("Open existing notes in","reader"),("Browser mode","details")):
                c=combos[name]; c.setCurrentIndex(c.findData(value))
            buttons=dialog.findChild(W.QDialogButtonBox)
            if apply: buttons.button(enum(W.QDialogButtonBox,"StandardButton","Apply")).click()
            buttons.button(enum(W.QDialogButtonBox,"StandardButton","Cancel")).click()
        with patch("mosayq_pad.app.execute",side_effect=lambda d:operate(d,False)): w.settings_dialog()
        self.assertEqual(w.pane_layout,"side-by-side"); self.assertEqual(w.open_mode,"edit")
        with patch("mosayq_pad.app.execute",side_effect=lambda d:operate(d,True)): w.settings_dialog()
        self.assertEqual(w.pane_layout,"stacked"); self.assertEqual(w.open_mode,"reader")
        self.assertEqual(w.mode,"details"); self.assertTrue(w.open_mode_actions["reader"].isChecked())
        self.restart(); self.assertEqual(self.w.open_mode,"reader"); self.assertEqual(self.w.pane_layout,"stacked")
