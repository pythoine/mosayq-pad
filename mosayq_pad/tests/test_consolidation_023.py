"""0.2.3 audit regressions; literal plain text, safe input and native controls."""
from dataclasses import replace
from datetime import date
import json
import os
import sqlite3
from pathlib import Path
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from mosayq_pad.qt import QtCore as C, QtWidgets as W, enum, q, QT_MAJOR
from mosayq_pad.app import MainWindow, NoteEditor
from mosayq_pad.storage import Store, Note, new_item
from mosayq_pad.calendar_ui import CalendarPane, DATE_ROLE
from mosayq_pad.recurrence_ui import RecurrenceEditor
from mosayq_pad.recurrence import make_rule
from mosayq_pad.knowledge import strict_json
if QT_MAJOR == 6:
    from PyQt6.QtTest import QTest
else:
    from PyQt5.QtTest import QTest

CTRL = q("KeyboardModifier","ControlModifier")
class LiteralPlainText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = W.QApplication.instance() or W.QApplication([])
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.store = Store(root/"notes.sqlite3")
        self.settings = C.QSettings(str(root/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
        self.settings.setValue("backups/frequency","off")
        self.w = MainWindow(self.store,self.settings)
        self.w.resize(1050,780)
        self.w.show();self.w.activateWindow();self.app.processEvents()
    def tearDown(self):
        self.w.close();self.w.deleteLater();self.app.processEvents()
        self.store.close();self.temp.cleanup()
    def test_paste_nbsp_only_change_real_key_event(self):
        w=self.w
        w.create("text")
        w.editor.body.setPlainText("Alpha beta")
        self.assertTrue(w.flush())
        ident=w.current.id
        w.editor.body.setFocus()
        self.app.clipboard().setText("Alpha\u00a0beta")
        QTest.keyClick(w.editor.body,q("Key","Key_A"),CTRL)
        QTest.keyClick(w.editor.body,q("Key","Key_V"),CTRL)
        self.app.processEvents()
        self.assertTrue(w.flush())
        self.assertEqual(self.store.get(ident).body,"Alpha\u00a0beta")
    def test_soft_line_separator_and_link_literal(self):
        w=self.w
        w.create("text")
        w.editor.body.setPlainText("😀 before\u2028[[Alpha\u00a0beta]]")
        self.assertTrue(w.flush())
        ident=w.current.id
        self.assertEqual(self.store.get(ident).body,"😀 before\u2028[[Alpha\u00a0beta]]")
        self.assertIn("alpha\u00a0beta",w.editor.live_links())
        self.assertNotIn("alpha beta",w.editor.live_links())
        w.finish_edit()
        self.assertEqual(self.store.get(ident).body,"😀 before\u2028[[Alpha\u00a0beta]]")
    def test_checklist_composer_preserves_unicode_on_real_submit(self):
        w=self.w;w.create("checklist")
        text="Step\u00a0one\u2028Step two"
        w.editor.item_input.setFocus();self.app.clipboard().setText(text)
        QTest.keyClick(w.editor.item_input,q("Key","Key_V"),CTRL)
        QTest.keyClick(w.editor.item_input,q("Key","Key_Return"),CTRL)
        self.assertTrue(w.flush())
        self.assertEqual(self.store.get(w.current.id).items[0]["text"],text)

    def test_checklist_edit_native_dialog_noop_and_unicode_change(self):
        raw="One\u00a0two\u2028three\r\nfour"
        item=new_item(raw)
        n=self.store.save(replace(Note.new("checklist"),items=[item]))
        w=self.w;w.refresh();w.show_note(n);w.begin_edit()
        def finish(new=None):
            dialog=self.app.activeModalWidget()
            if new is not None:dialog.findChild(W.QPlainTextEdit).setPlainText(new)
            dialog.accept()
        C.QTimer.singleShot(0,finish)
        w.editor.edit_item(item["id"])
        self.assertTrue(w.flush())
        self.assertEqual(self.store.get(n.id).items,[item])
        changed="Next\u00a0step\u2028rest"
        C.QTimer.singleShot(0,lambda:finish(changed))
        w.editor.edit_item(item["id"])
        self.assertTrue(w.flush())
        self.assertEqual(self.store.get(n.id).items,[dict(item,text=changed)])

    def test_metadata_only_keeps_imported_original_separators(self):
        original="One\r\nTwo\rThree\u2029Four\u00a0Five"
        n=self.store.save(replace(Note.new(),body=original))
        w=self.w;w.refresh();w.show_note(n);w.begin_edit()
        w.editor.title.setText("New title")
        self.assertTrue(w.flush())
        self.assertEqual(self.store.get(n.id).body,original)
    def test_custom_colour_is_literal_in_reader_and_calendar(self):
        name="<b>A&B</b>"
        # Real valid custom colour, without changing note contents.
        colors=dict(self.store.palette);colors["neutral"]=(name,colors["neutral"][1])
        note=replace(Note.new(),body="Test",calendar_date="2026-12-30")
        editor=NoteEditor(self.settings,colors)
        editor.set_note(note)
        self.assertEqual(editor.read_color.textFormat(),q("TextFormat","PlainText"))
        self.assertEqual(editor.read_color.text(),name)
        self.assertIn("&lt;b&gt;",editor.read_color.toolTip())
        pane=CalendarPane();pane.render(note.calendar_date,[note],colors,False)
        day=next(pane.table.item(i//7,i%7) for i in range(42)
                 if pane.table.item(i//7,i%7).data(DATE_ROLE)==note.calendar_date)
        self.assertIn("&lt;b&gt;",day.toolTip())
        self.assertIn(name,day.data(q("ItemDataRole","AccessibleTextRole")))
        pane.deleteLater();editor.deleteLater()
    def test_early_civil_date_defaults_preserved(self):
        a=date(1,1,1)
        e=RecurrenceEditor(lambda:a,make_rule("daily",a))
        self.assertEqual(e.end_date.date().toString("yyyy-MM-dd"),a.isoformat())
        self.assertEqual(e.skip_date.date().toString("yyyy-MM-dd"),a.isoformat())
        e.deleteLater()
    def test_invalid_unicode_escape_rejected_at_import_validation(self):
        path=Path(self.temp.name)/"bad.json"
        n=self.store.save(replace(Note.new(),body="Valid"))
        doc=self.store.document()
        doc["notes"][0]["body"]="Invalid "+chr(0xd800)
        path.write_text(json.dumps(doc,ensure_ascii=True),encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"Unicode"):
            self.store.read_document(path)
        self.assertEqual(self.store.all(),[n])

class StrictScalarAndProfile(unittest.TestCase):
    def test_valid_escaped_astral_scalar_and_utf16_input(self):
        self.assertEqual(strict_json(r'{"value":"\ud83d\ude00"}'),{"value":"😀"})
        self.assertEqual(strict_json(r'{"value":"\ud83d\ude00"}'.encode("utf-16")),{"value":"😀"})
        for payload in (r'{"\ud800":"bad"}',r'["\udfff"]'.encode("utf-16"),'["'+chr(0xd800)+'"]'):
            with self.subTest(payload=repr(payload)),self.assertRaisesRegex(ValueError,"Unicode"):
                strict_json(payload)

    def test_future_schema_refused_without_rewriting_database(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"notes.sqlite3"
            original=Store(path)
            original.save(replace(Note.new(),body="Future profile sample"))
            original.close()
            conn=sqlite3.connect(path)
            conn.execute("PRAGMA user_version=12")
            conn.close()
            before=path.read_bytes()
            with self.assertRaises(ValueError):
                Store(path)
            self.assertEqual(path.read_bytes(),before)
            conn=sqlite3.connect(path)
            try:self.assertEqual(conn.execute("PRAGMA user_version").fetchone(),(12,))
            finally:conn.close()

class RuntimeProcess(unittest.TestCase):
    def test_actual_startup_checkpoint_process_exit_and_resume(self):
        """Real Qt event loop, native dialog and process exit; no physical power-loss claim."""
        import subprocess
        import sys
        source=Path(__file__).resolve().parents[2]
        old="Synthetic prior content"
        new="New\u00a0plain\u2028content 😀"
        driver=r'''
import os,sys,traceback
from pathlib import Path
from mosayq_pad import app as a
from mosayq_pad.qt import QtCore as C,QtWidgets as W,QT_MAJOR,q
from mosayq_pad.storage import Store
if QT_MAJOR==6:
    from PyQt6.QtTest import QTest
else:
    from PyQt5.QtTest import QTest
profile=Path(sys.argv[1]);phase=sys.argv[2];new=sys.argv[3]
real_execute=a.execute
errors=[]
def operate():
    try:
        w=next(x for x in W.QApplication.topLevelWidgets() if isinstance(x,a.MainWindow))
        if phase=="interrupt":
            n=w.store.all()[0];w.show_note(n);w.begin_edit()
            w.editor.body.setFocus()
            W.QApplication.clipboard().setText(new)
            QTest.keyClick(w.editor.body,q("Key","Key_A"),q("KeyboardModifier","ControlModifier"))
            QTest.keyClick(w.editor.body,q("Key","Key_V"),q("KeyboardModifier","ControlModifier"))
            assert w.checkpoint()
            assert w.store.get(n.id)==n and w.journal.path.exists()
            os._exit(43)
        assert w.editing and w.editor.body_text()==new
        assert w.flush() and not w.journal.path.exists()
        starting=w.pane_layout
        w.editor.body.setFocus()
        QTest.keyClick(w.editor.body,q("Key","Key_L"),q("KeyboardModifier","ControlModifier"))
        W.QApplication.processEvents()
        assert w.pane_layout!=starting
        assert w.close()
    except BaseException:
        traceback.print_exc()
        W.QApplication.instance().exit(98)
def execute(obj):
    if isinstance(obj,W.QApplication):
        C.QTimer.singleShot(50,operate)
        C.QTimer.singleShot(12000,lambda:obj.exit(97))
    elif isinstance(obj,W.QMessageBox) and obj.windowTitle()=="Recover interrupted edit":
        resume=next(b for b in obj.buttons() if b.text()=="Resume")
        C.QTimer.singleShot(0,resume.click)
    return real_execute(obj)
a.execute=execute
a.plain_message=lambda parent,title,text,*args:errors.append((title,text))
code=a.run(profile)
assert not errors,errors
raise SystemExit(code)
'''
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);profile=root/"profile"
            s=Store(profile/"notes.sqlite3")
            n=s.save(replace(Note.new(),body=old,important=True,due_date="2026-12-30"))
            s.close()
            env={**os.environ,"QT_QPA_PLATFORM":"offscreen","PYTHONDONTWRITEBYTECODE":"1",
                 "PYTHONPATH":str(source)}
            for phase,expected in (("interrupt",43),("resume",0)):
                r=subprocess.run([sys.executable,"-c",driver,str(profile),phase,new],
                                 cwd=source,env=env,capture_output=True,text=True,timeout=24)
                self.assertEqual(r.returncode,expected,r.stdout+"\n"+r.stderr)
                if phase=="interrupt":
                    self.assertTrue((profile/"edit-draft.json").is_file())
            s=Store(profile/"notes.sqlite3")
            try:
                got=s.get(n.id)
                self.assertEqual(got.body,new)
                self.assertTrue(got.important)
                self.assertEqual(got.due_date,n.due_date)
                self.assertEqual(len(s.all()),1)
                self.assertFalse((profile/"edit-draft.json").exists())
                self.assertFalse((profile/"mosayq-pad.lock").exists())
                self.assertFalse((profile/"mosaic-pad.lock").exists())
            finally:s.close()
