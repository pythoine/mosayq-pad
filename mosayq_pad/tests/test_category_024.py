"""0.2.4: scoped keyboard routing, window-event delivery and existing logo."""
import os
import sqlite3
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from dataclasses import replace

from mosayq_pad import APP_NAME
from mosayq_pad.app import MainWindow, APP_ICON_PATH
from mosayq_pad.qt import QtCore as C, QtGui as G, QtWidgets as W, QT_MAJOR, enum, execute, q
from mosayq_pad.storage import Note, Store, new_item

if QT_MAJOR==6:
    from PyQt6.QtTest import QTest
else:
    from PyQt5.QtTest import QTest

ROOT=Path(__file__).resolve().parents[2]
CTRL=q("KeyboardModifier","ControlModifier")
SHIFT=q("KeyboardModifier","ShiftModifier")
NONE=q("KeyboardModifier","NoModifier")


class WindowFixture:
    def __enter__(self):
        self.app=W.QApplication.instance() or W.QApplication([])
        self.tmp=tempfile.TemporaryDirectory()
        path=Path(self.tmp.name)
        self.store=Store(path/"notes.sqlite3")
        self.text=self.store.save(replace(Note.new(),title="Example",body="Original"))
        self.check=self.store.save(replace(Note.new("checklist"),title="Checklist",items=[new_item("Item")]))
        settings=C.QSettings(str(path/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
        # Directly reject application-global filters while constructing the window.
        with patch.object(self.app,"installEventFilter",side_effect=AssertionError("Global event filter")):
            self.window=MainWindow(self.store,settings)
        self.window.resize(1280,850)
        self.window.show()
        self.window.activateWindow()
        self.app.processEvents()
        return self

    def __exit__(self,*exc):
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        self.store.close()
        self.tmp.cleanup()

    def edit(self,n):
        w=self.window
        w.choose_category(("all",None))
        w.show_note(self.store.get(n.id))
        if not w.editing:w.begin_edit()
        self.app.processEvents()


class CategoryScope(unittest.TestCase):
    def test_no_global_filter_and_bare_event_is_ignored(self):
        self.assertNotIn("eventFilter",MainWindow.__dict__)
        with WindowFixture() as f:
            w=f.window
            self.assertFalse(w.category_key_filter.eventFilter(
                w.search,C.QEvent(enum(C.QEvent,"Type","ShortcutOverride"))))
            self.assertEqual(w.view,"all")
            for action in (w.previous_category_action,w.next_category_action):
                self.assertEqual(action.shortcutContext(),q("ShortcutContext","WindowShortcut"))

    def test_header_uses_existing_icon_beside_name(self):
        with WindowFixture() as f:
            w=f.window
            icon=w.findChild(W.QLabel,"mosayqBrandIcon")
            self.assertIsNotNone(icon)
            self.assertTrue(icon.isVisible())
            pm=icon.pixmap()
            self.assertFalse(pm.isNull())
            self.assertEqual(icon.size(),C.QSize(24,24))
            dpr=w.devicePixelRatioF()
            pixels=round(24*dpr)
            self.assertEqual(pm.size(),C.QSize(pixels,pixels))
            self.assertAlmostEqual(pm.devicePixelRatioF(),dpr)
            expected=G.QPixmap(str(APP_ICON_PATH)).scaled(
                C.QSize(pixels,pixels),q("AspectRatioMode","KeepAspectRatio"),
                q("TransformationMode","SmoothTransformation"))
            expected.setDevicePixelRatio(dpr)
            self.assertEqual(pm.toImage(),expected.toImage())
            brand=next(x for x in icon.parentWidget().findChildren(W.QLabel) if x.text()==APP_NAME)
            self.assertLessEqual(icon.geometry().right(),brand.geometry().left())
            self.assertLess(brand.mapTo(w,C.QPoint()).x(),w.search.mapTo(w,C.QPoint()).x())

    def test_autosaved_commit_survives_abrupt_exit_in_dialog(self):
        with tempfile.TemporaryDirectory() as t:
            profile=Path(t)/"profile"
            store=Store(profile/"notes.sqlite3")
            editable=store.save(replace(Note.new(),title="Commit",body="Before",important=True))
            other=store.save(replace(Note.new("checklist"),title="Other",items=[new_item("Keep")]))
            store.close()
            result=subprocess.run([sys.executable,"-X","faulthandler","-m",
                                   "mosayq_pad.tests.test_category_024","--persist-probe",str(profile)],
                                  cwd=ROOT,env={**os.environ,"PYTHONPATH":str(ROOT),
                                                "PYTHONDONTWRITEBYTECODE":"1"},
                                  capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,43,result.stdout+"\n"+result.stderr)
            self.assertIn("COMMIT_BEFORE_EXIT",result.stdout)
            conn=sqlite3.connect(profile/"notes.sqlite3")
            try:self.assertEqual(conn.execute("PRAGMA integrity_check").fetchall(),[("ok",)])
            finally:conn.close()
            store=Store(profile/"notes.sqlite3")
            try:
                got=store.get(editable.id)
                self.assertEqual(got.body,"Autosaved 😀")
                self.assertEqual(got.title,editable.title)
                self.assertTrue(got.important)
                self.assertEqual(store.get(other.id),other)
                self.assertEqual(len(store.all()),2)
                self.assertFalse((profile/"edit-draft.json").exists())
            finally:store.close()

    def test_window_delivery_and_nested_dialogs_subprocess(self):
        # Any native abort, unhandled Python callback or hang fails this test.
        result=subprocess.run([sys.executable,"-X","faulthandler","-m",
                               "mosayq_pad.tests.test_category_024","--window-probe"],
                              cwd=ROOT,env={**os.environ,"PYTHONPATH":str(ROOT),
                                            "PYTHONDONTWRITEBYTECODE":"1"},
                              capture_output=True,text=True,timeout=35)
        self.assertEqual(result.returncode,0,result.stdout+"\n"+result.stderr)
        self.assertIn("WINDOW_PROBE_OK",result.stdout)


def window_probe():
    """Use QTest's QWindow overload, not QWidget-only synthetic delivery."""
    with WindowFixture() as f:
        w=f.window;app=f.app
        def key(window,key_name,mods=NONE):
            QTest.keyClick(window.windowHandle(),q("Key",key_name),mods)
            app.processEvents()
        def category_pair(field,n):
            f.edit(n)
            field.setFocus();app.processEvents()
            assert app.focusWidget() is field, (field,app.focusWidget())
            key(w,"Key_Tab",CTRL)
            assert w.view=="pinned",(field,w.view)
            key(w,"Key_Tab",CTRL|SHIFT)
            assert w.view=="all",(field,w.view)
        for field in (w.editor.body,w.editor.title,w.editor.tags,w.nav,w.notes,w.search):
            category_pair(field,f.text)
        for field in (w.editor.item_input,w.editor.checks):
            category_pair(field,f.check)
        f.edit(f.text)
        w.editor.open_find()
        category_pair(w.editor.find_input,f.text)
        w.editor.close_find()
        # An ordinary native action works without installing the local filter.
        w.sort_button.setFocus();app.processEvents()
        key(w,"Key_Tab",CTRL)
        assert w.view=="pinned",w.view
        key(w,"Key_Tab",CTRL|SHIFT)
        assert w.view=="all",w.view
        # Ordinary body typing, caret movement, Tab and Shift+Tab remain native.
        f.edit(f.text)
        w.editor.body.setFocus();app.processEvents()
        key(w,"Key_End");key(w,"Key_X")
        assert w.editor.body_text()=="Originalx",w.editor.body_text()
        key(w,"Key_Left");key(w,"Key_Backspace")
        assert w.editor.body_text()=="Originax",w.editor.body_text()
        assert w.flush()
        saved=f.store.get(f.text.id)
        assert saved.body=="Originax"
        w.search.setFocus();app.processEvents()
        key(w,"Key_Tab")
        assert w.view=="all" and app.focusWidget() is not w.search
        key(w,"Key_Backtab",SHIFT)
        assert w.view=="all" and app.focusWidget() is w.search

        # A button click within an executing dialog opens another executing dialog,
        # matching the two QDialog::exec frames in the supplied core stack.
        for _cycle in range(3):
            outer=W.QDialog(w)
            outer.setWindowTitle("Outer")
            layout=W.QVBoxLayout(outer)
            outer_edit=W.QLineEdit()
            launch=W.QPushButton("Open nested")
            layout.addWidget(outer_edit);layout.addWidget(launch)
            reached=[]
            def open_nested():
                inner=W.QDialog(outer)
                inner.setWindowTitle("Inner")
                row=W.QVBoxLayout(inner)
                inner_edit=W.QLineEdit()
                row.addWidget(inner_edit)
                def inner_keys():
                    assert W.QApplication.activeModalWidget() is inner
                    inner_edit.setFocus();app.processEvents()
                    key(inner,"Key_A");key(inner,"Key_B")
                    key(inner,"Key_Left");key(inner,"Key_Backspace")
                    assert inner_edit.text()=="b",inner_edit.text()
                    key(inner,"Key_Tab",CTRL)
                    key(inner,"Key_Tab",CTRL|SHIFT)
                    assert w.view=="all",w.view
                    assert inner.isVisible()
                    reached.append("inner")
                    key(inner,"Key_Escape")
                C.QTimer.singleShot(20,inner_keys)
                assert execute(inner)==enum(W.QDialog,"DialogCode","Rejected")
                assert reached==["inner"]
            launch.clicked.connect(open_nested)
            def outer_keys():
                assert W.QApplication.activeModalWidget() is outer
                outer_edit.setFocus();app.processEvents()
                key(outer,"Key_X")
                assert outer_edit.text()=="x"
                key(outer,"Key_Tab",CTRL)
                key(outer,"Key_Tab",CTRL|SHIFT)
                assert w.view=="all",w.view
                # Deliver the mouse event via the outer native window.
                point=launch.mapTo(outer,launch.rect().center())
                QTest.mouseClick(outer.windowHandle(),q("MouseButton","LeftButton"),pos=point)
                assert reached==["inner"],reached
                assert W.QApplication.activeModalWidget() is outer
                outer_edit.setFocus();app.processEvents()
                key(outer,"Key_Y")
                assert outer_edit.text()=="xy",outer_edit.text()
                key(outer,"Key_Escape")
            C.QTimer.singleShot(20,outer_keys)
            assert execute(outer)==enum(W.QDialog,"DialogCode","Rejected")
            assert reached==["inner"]
            outer.deleteLater()
            w.activateWindow();app.processEvents()
        # Real application dialogs: Settings -> Colour management -> New colour,
        # then Settings -> Backup Manager. Type in the actual QInputDialog.
        palette_before=dict(f.store.palette)
        actual=[]
        def settings_keys():
            settings=W.QApplication.activeModalWidget()
            assert settings.windowTitle()=="Settings"
            def colour_keys():
                palette=W.QApplication.activeModalWidget()
                assert palette.windowTitle()=="Colour management"
                def name_keys():
                    name=W.QApplication.activeModalWidget()
                    assert isinstance(name,W.QInputDialog),name
                    name.findChild(W.QLineEdit).setFocus();app.processEvents()
                    key(name,"Key_A");key(name,"Key_B")
                    assert name.textValue()=="ab",name.textValue()
                    key(name,"Key_Tab",CTRL)
                    key(name,"Key_Tab",CTRL|SHIFT)
                    assert w.view=="all"
                    actual.append("name");key(name,"Key_Escape")
                C.QTimer.singleShot(20,name_keys)
                palette.add_button.click()
                assert actual==["name"]
                palette.list.setFocus();app.processEvents()
                key(palette,"Key_Tab",CTRL)
                assert w.view=="all"
                actual.append("palette");key(palette,"Key_Escape")
            C.QTimer.singleShot(20,colour_keys)
            next(b for b in settings.findChildren(W.QPushButton)
                 if b.text()=="Manage colours and default…").click()
            assert actual==["name","palette"]
            def backup_keys():
                backup=W.QApplication.activeModalWidget()
                assert backup.windowTitle()=="Backup Manager"
                backup.location.setFocus();app.processEvents()
                key(backup,"Key_Tab",CTRL)
                key(backup,"Key_Tab",CTRL|SHIFT)
                assert backup.isVisible() and w.view=="all"
                actual.append("backup");key(backup,"Key_Escape")
            C.QTimer.singleShot(20,backup_keys)
            next(b for b in settings.findChildren(W.QPushButton)
                 if b.text()=="Backup Manager…").click()
            assert actual==["name","palette","backup"]
            key(settings,"Key_Escape")
        C.QTimer.singleShot(20,settings_keys)
        w.settings_dialog()
        assert actual==["name","palette","backup"],actual
        assert dict(f.store.palette)==palette_before
        w.activateWindow();app.processEvents()
        # Native menu popup ignores category cycling. Ordinary Escape dismisses it.
        popup=W.QMenu(w)
        popup.addAction("Test")
        popup.popup(w.mapToGlobal(C.QPoint(20,20)))
        app.processEvents()
        assert W.QApplication.activePopupWidget() is popup
        key(popup,"Key_Tab",CTRL)
        assert w.view=="all"
        key(popup,"Key_Escape")
        assert not popup.isVisible()
        w.activateWindow();app.processEvents()
        # Main-window routing resumes after all nested dialogs have gone.
        category_pair(w.editor.body,f.text)
        assert f.store.get(f.text.id)==saved
        w.search.setFocus();app.processEvents()
        layout=w.pane_layout
        key(w,"Key_L",CTRL)
        assert w.pane_layout!=layout
        hidden=w.sidebar_visible
        key(w,"Key_F9")
        assert w.sidebar_visible!=hidden
        pos=w.sidebar_position
        key(w,"Key_F9",SHIFT)
        assert w.sidebar_position!=pos
        print("WINDOW_PROBE_OK",flush=True)


def persist_probe(profile):
    """Real auto-save timer, then exit from the nested dialog without cleanup."""
    app=W.QApplication([])
    store=Store(profile/"notes.sqlite3")
    settings=C.QSettings(str(profile/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
    w=MainWindow(store,settings)
    w.show();w.activateWindow();app.processEvents()
    n=next(n for n in store.all() if n.title=="Commit")
    w.show_note(n)
    if not w.editing:w.begin_edit()
    w.editor.body.setFocus();app.processEvents()
    app.clipboard().setText("Autosaved 😀")
    QTest.keyClick(w.windowHandle(),q("Key","Key_A"),CTRL)
    QTest.keyClick(w.windowHandle(),q("Key","Key_V"),CTRL)
    assert w.editor.body_text()=="Autosaved 😀"
    # Wait for the real debounce timeout; do not call flush or checkpoint here.
    for _ in range(60):
        if store.get(n.id).body=="Autosaved 😀" and not w.journal.path.exists():break
        QTest.qWait(50)
    assert store.get(n.id).body=="Autosaved 😀"
    assert not w.journal.path.exists()
    outer=W.QDialog(w)
    def open_inner():
        inner=W.QDialog(outer)
        field=W.QLineEdit(inner)
        def exit_after_key():
            field.setFocus();app.processEvents()
            QTest.keyClick(inner.windowHandle(),q("Key","Key_Q"))
            assert field.text()=="q"
            QTest.keyClick(inner.windowHandle(),q("Key","Key_Tab"),CTRL)
            assert w.view=="all"
            print("COMMIT_BEFORE_EXIT",flush=True)
            os._exit(43)
        C.QTimer.singleShot(20,exit_after_key)
        execute(inner)
    C.QTimer.singleShot(20,open_inner)
    execute(outer)
    raise AssertionError("Probe unexpectedly returned")


if __name__=="__main__":
    if "--window-probe" in sys.argv:
        window_probe()
    elif "--persist-probe" in sys.argv:
        persist_probe(Path(sys.argv[-1]))
