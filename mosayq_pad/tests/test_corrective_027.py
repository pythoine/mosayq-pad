"""0.2.7 regressions: real widget geometry, checklist rendering, and safe startup."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import os
import sqlite3
import subprocess
import sys
import unittest

from mosayq_pad import APP_NAME, DESKTOP_ID
from mosayq_pad import app as a
from mosayq_pad.storage import Note, Store, new_item
from mosayq_pad.tests.test_category_024 import WindowFixture, QTest, W, C, G, q, enum

ROOT=Path(__file__).resolve().parents[2]


class Corrective(unittest.TestCase):
    def test_sidebar_startup_resize_reorder_and_restart(self):
        app=W.QApplication.instance() or W.QApplication([])
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=Store(root/"notes.sqlite3")
            settings=C.QSettings(str(root/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
            try:
                for layout in ("side-by-side","stacked"):
                    for side in ("left","right"):
                        settings.setValue("pane_layout",layout)
                        settings.setValue("sidebar_position",side)
                        settings.setValue("sidebar_visible",True)
                        settings.setValue("sidebar_width",210)
                        w=a.MainWindow(store,settings)
                        w.resize(960,700);w.show();app.processEvents()
                        try:
                            def geometry(expected_side):
                                sizes=w.splitter.sizes()
                                side_index=w.splitter.indexOf(w.sidebar)
                                content_index=w.splitter.indexOf(w.content_splitter)
                                self.assertEqual(side_index,0 if expected_side=="left" else 1)
                                self.assertLessEqual(sizes[side_index],282)
                                self.assertLessEqual(abs(w.sidebar.width()-w.nav.width()),7)
                                self.assertLessEqual(abs(sizes[side_index]-210),12)
                                return sizes[content_index]
                            narrow=geometry(side)
                            w.resize(1920,1000);app.processEvents();QTest.qWait(10)
                            wide=geometry(side)
                            self.assertGreater(wide-narrow,800)
                            w.toggle_sidebar_position();app.processEvents()
                            other="right" if side=="left" else "left"
                            geometry(other)
                            w.toggle_sidebar();app.processEvents()
                            self.assertFalse(w.sidebar.isVisible())
                            w.toggle_sidebar();app.processEvents()
                            geometry(other)
                            w.resize(960,700);app.processEvents()
                            geometry(other)
                        finally:
                            w.close();w.deleteLater();app.processEvents()
                        restarted=a.MainWindow(store,settings)
                        restarted.show();app.processEvents()
                        try:
                            self.assertEqual(restarted.sidebar_position,other)
                            self.assertEqual(restarted.pane_layout,layout)
                            self.assertLessEqual(restarted.sidebar.width(),282)
                            self.assertLessEqual(abs(restarted.sidebar.width()-210),12)
                        finally:
                            restarted.close();restarted.deleteLater();app.processEvents()
            finally:store.close()

    def test_native_minimise_and_legacy_preference_retired(self):
        app=W.QApplication.instance() or W.QApplication([])
        with TemporaryDirectory() as tmp:
            path=Path(tmp)
            store=Store(path/"notes.sqlite3")
            settings=C.QSettings(str(path/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
            settings.setValue("minimise_to_tray",True)
            n=store.save(replace(Note.new(),body="Before"))
            with patch.object(W.QSystemTrayIcon,"isSystemTrayAvailable",return_value=True):
                w=a.MainWindow(store,settings);w.show();app.processEvents()
                try:
                    self.assertFalse(settings.contains("minimise_to_tray"))
                    self.assertIsNotNone(w.tray)
                    self.assertIsNone(w.tray.contextMenu())
                    self.assertFalse(hasattr(w,"tray_watch"))
                    w.show_note(n);w.begin_edit();w.editor.body.setPlainText("Autosave while minimised")
                    w.showMinimized();app.processEvents();QTest.qWait(650)
                    self.assertTrue(w.isMinimized())
                    self.assertTrue(w.isVisible())
                    self.assertTrue(w.remind_timer.isActive())
                    self.assertFalse(w.backups.closed)
                    self.assertEqual(store.get(n.id).body,"Autosave while minimised")
                    due=store.save(replace(Note.new(),title="Reminder",body="Due",
                                           reminder="2020-01-01T00:00:00Z"))
                    with patch.object(W.QSystemTrayIcon,"supportsMessages",return_value=True), patch.object(w.tray,"showMessage") as shown:
                        w.check_reminders()
                        shown.assert_called_once()
                        self.assertIn("due reminder",shown.call_args.args[1])
                        self.assertTrue(w.isMinimized())
                        self.assertTrue(w.isVisible())
                    w.tray_click(enum(W.QSystemTrayIcon,"ActivationReason","Trigger"));app.processEvents()
                    self.assertFalse(w.isMinimized())
                    def inspect(dialog):
                        self.assertFalse(any("tray" in x.text().lower() for x in dialog.findChildren(W.QCheckBox)))
                        self.assertTrue(any(x.text()=="Manage colours and default…" for x in dialog.findChildren(W.QPushButton)))
                        dialog.findChild(W.QDialogButtonBox).button(enum(W.QDialogButtonBox,"StandardButton","Apply")).click()
                        return 0
                    with patch("mosayq_pad.app.execute",side_effect=inspect):w.settings_dialog()
                    self.assertFalse(settings.contains("minimise_to_tray"))
                finally:w.close();w.deleteLater();app.processEvents()
            store.close()
        with patch.object(W.QSystemTrayIcon,"isSystemTrayAvailable",return_value=False):
            with WindowFixture() as f:
                w=f.window;self.assertIsNone(w.tray)
                w.showMinimized();f.app.processEvents()
                self.assertTrue(w.isMinimized());self.assertTrue(w.isVisible())
                w.showNormal()

    def test_checked_item_plain_text_strike_links_search_read_and_edit(self):
        with WindowFixture() as f:
            w=f.window
            done=new_item("Done [[Example]]\nsecond line");done["done"]=True
            pending=new_item("Pending [[Example]]")
            n=f.store.save(replace(f.check,items=[done,pending]))
            w.refresh();f.edit(n)
            e=w.editor
            def inspect():
                delegate=e.checks.itemDelegate()
                for row in range(e.checks.count()):
                    item=e.checks.item(row)
                    expected=item.checkState()==a.CHECKED
                    ident=item.data(a.ROLE)
                    delegate.matches={ident:[(0,4)]}
                    delegate.global_match=(ident,0,4)
                    opt=W.QStyleOptionViewItem();opt.initFrom(e.checks)
                    opt.state|=enum(W.QStyle,"StateFlag","State_Selected")
                    index=e.checks.model().index(row,0)
                    doc=delegate.document(opt,index,280)
                    self.assertEqual(doc.toPlainText(),item.text())
                    saw_link=False
                    block=doc.begin()
                    while block.isValid():
                        it=block.begin()
                        while not it.atEnd():
                            fragment=it.fragment()
                            fmt=fragment.charFormat()
                            if fragment.text():
                                self.assertEqual(fmt.fontStrikeOut(),expected,fragment.text())
                                saw_link|=fmt.fontUnderline()
                            it+=1
                        block=block.next()
                    self.assertTrue(saw_link)
                delegate.matches={};delegate.global_match=None
            inspect()
            e.checks.item(0).setCheckState(a.UNCHECKED)
            self.assertTrue(w.flush());self.assertFalse(f.store.get(n.id).items[0]["done"])
            inspect()
            w.finish_edit();w.show_note(f.store.get(n.id),opening=False)
            self.assertFalse(w.editing)
            e.checks.item(0).setCheckState(a.CHECKED)
            self.assertTrue(f.store.get(n.id).items[0]["done"])
            inspect()
            self.assertEqual(f.store.get(n.id).items[0]["text"],done["text"])
            w.show_note(f.store.get(n.id),opening=False);inspect()

    def test_identity_matches_stable_manifest(self):
        app=W.QApplication.instance() or W.QApplication([])
        meta=json.loads((ROOT/"suite-pythoine-component.json").read_text())
        a.configure_application_identity(app)
        self.assertEqual(app.applicationName(),APP_NAME)
        self.assertEqual(app.applicationDisplayName(),APP_NAME)
        if sys.platform.startswith("linux"):
            self.assertEqual(app.desktopFileName(),meta["desktop_id"])
        self.assertEqual(meta["desktop_id"],DESKTOP_ID)
        self.assertEqual(meta["appstream_id"],"io.github.brunonlinespace.mosayq-pad")
        self.assertNotEqual(meta["desktop_id"],meta["appstream_id"])


class SafeStartup(unittest.TestCase):
    def schema6(self,root):
        store=Store(root/"notes.sqlite3");store.save(Note.new());store.close()
        with sqlite3.connect(root/"notes.sqlite3") as db:
            db.execute("PRAGMA user_version=6")
        return root/"notes.sqlite3"

    def test_refuse_nonempty_related_and_alias_destinations(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);old=root/"old";old.mkdir()
            nested=old/"nested";nested.mkdir()
            other=root/"other";other.mkdir()
            busy=root/"busy";busy.mkdir();(busy/"keep").write_text("keep")
            for path in (old,nested,root,busy,root/"missing"):
                with self.assertRaises((OSError,ValueError)):a.fresh_profile_directory(path,[old])
            self.assertEqual(a.fresh_profile_directory(other,[old]),other.resolve())
            if os.name=="posix":
                alias=root/"alias";alias.symlink_to(other,target_is_directory=True)
                with self.assertRaises(ValueError):a.fresh_profile_directory(alias,[old])

    def test_real_schema6_return_and_safe_fresh_start(self):
        with TemporaryDirectory(prefix="Mosayq Café ") as tmp:
            root=Path(tmp);old=root/"old";path=self.schema6(old)
            (old/"settings.ini").write_text("[General]\ncustom=legacy\n")
            fresh=root/"New profile";fresh.mkdir()
            before={p.name:p.read_bytes() for p in old.iterdir()}
            # Real app creation and Qt dialog flows in a separate process.
            driver=r"""
import sys
from pathlib import Path
from unittest.mock import patch
from mosayq_pad import app as a
from mosayq_pad.qt import QtWidgets as W, QtCore as C, QtGui as G
old,fresh=map(Path,sys.argv[1:3]);mode=sys.argv[3]
real=a.execute
def execute(obj):
    if isinstance(obj,W.QDialog) and obj.windowTitle()=="Legacy Mosayq Pad data":
        assert old.resolve()==Path(obj.findChild(W.QLineEdit).text())
        assert not (old/"mosayq-pad.lock").exists()
        assert not (old/"mosaic-pad.lock").exists()
        def respond():
            buttons={b.text():b for b in obj.findChildren(W.QPushButton)}
            if mode=="cancel":
                obj.reject();return
            buttons["Open data location"].click()
            assert obj.isVisible()
            buttons["Start with a new, separate profile"].click()
        C.QTimer.singleShot(0,respond)
    elif isinstance(obj,W.QApplication):
        def check():
            window=next(w for w in obj.topLevelWidgets() if isinstance(w,a.MainWindow))
            assert window.store.path.parent==fresh.resolve()
            assert window.store.all()==[]
            assert window.close()
        C.QTimer.singleShot(10,check)
        C.QTimer.singleShot(8000,lambda:obj.exit(97))
    return real(obj)
a.execute=execute
with patch.object(G.QDesktopServices,"openUrl",return_value=True) as opened, patch.object(W.QFileDialog,"getExistingDirectory",return_value=str(fresh)), patch.object(a,"plain_message") as notice:
    result=a.run(old)
    if mode=="fresh":
        assert opened.call_args.args[0].toLocalFile()==str(old.resolve())
        assert any(call.args[1]=="Separate profile" and "--data-dir" in call.args[2] for call in notice.call_args_list)
    else:assert not notice.called
raise SystemExit(result)
"""
            for mode,code in (("cancel",1),("fresh",0)):
                r=subprocess.run([sys.executable,"-X","faulthandler","-c",driver,str(old),str(fresh),mode],cwd=ROOT,
                                 env={**os.environ,"PYTHONPATH":str(ROOT),"QT_QPA_PLATFORM":"offscreen","PYTHONDONTWRITEBYTECODE":"1"},
                                 capture_output=True,text=True,timeout=15)
                self.assertEqual(r.returncode,code,r.stdout+r.stderr)
                self.assertEqual({p.name:p.read_bytes() for p in old.iterdir()},before)
                if mode=="cancel":self.assertEqual(list(fresh.iterdir()),[])
            with sqlite3.connect(fresh/"notes.sqlite3") as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],11)

    def test_migration_rejection_reports_actual_legacy_location(self):
        app=W.QApplication.instance() or W.QApplication([])
        with TemporaryDirectory() as tmp:
            root=Path(tmp);old=root/"mosaic-pad";path=self.schema6(old)
            new=root/"mosayq-pad"
            before=path.read_bytes()
            with patch.object(a,"legacy_data_dir",return_value=old):
                self.assertEqual(a.run_profile(app,new,True),old.resolve())
            self.assertEqual(path.read_bytes(),before)
            self.assertFalse((new/"notes.sqlite3").exists())
            self.assertFalse((new/"mosayq-pad.lock").exists())
            self.assertFalse((old/"mosaic-pad.lock").exists())
