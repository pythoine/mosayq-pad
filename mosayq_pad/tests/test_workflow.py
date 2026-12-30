"""Note workflow contract and regression gates for 0.0.5."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import json
import sqlite3
import tempfile
import unittest
from dataclasses import asdict, replace
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from mosayq_pad.storage import APP_ID, BACKUP_FORMAT, SCHEMA, Note, Store, new_item, now, readable_note
from mosayq_pad.drafts import DraftJournal

def legacy(note):
    record=asdict(note);record.pop("due_repeat");record.pop("folder_id");record.pop("important");record.pop("due_date");record.pop("my_day_date")
    record.pop("link_bindings"); record.pop("calendar_date"); [record.pop(k) for k in ("calendar_repeat","reminder_rule","reminder_snoozed_until","reminder_generation")]
    record.pop("completed"); record.pop("completed_at")
    for item in record["items"]: item.pop("id")
    return record

def legacy_db(path, records):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE notes (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        db.execute("PRAGMA user_version=1")
        db.execute(f"PRAGMA application_id={APP_ID}")
        db.executemany("INSERT INTO notes VALUES (?,?)",[(r["id"],json.dumps(r,ensure_ascii=False)) for r in records])

class WorkflowStorage(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.store=Store(self.root/"notes.sqlite3")
    def tearDown(self):
        self.store.close(); self.temp.cleanup()
    def checklist(self,**kwargs):
        return self.store.save(replace(Note.new("checklist"),title="Repeated",items=[new_item("same\nCafé 😀"),new_item("same\nCafé 😀",True)],**kwargs))
    def test_293_schema1_migration_snapshot_and_idempotence(self):
        records=[]
        for i in range(293):
            note=replace(Note.new("checklist" if i%2 else "text"),title=f"same {i%11}",state=("active","archived","trashed")[i%3],color=("red","blue","neutral")[i%3],tags=["tag"],pinned=bool(i%2),reminder=now() if i%5 else None)
            if note.kind=="checklist": note.items=[new_item("same\r\n😀",True),new_item("same\r\n😀")]
            else: note.body="long\r\n[[]] Café"
            records.append(legacy(note))
        path=self.root/"legacy.db"; legacy_db(path,records)
        with closing(sqlite3.connect(path)) as db, db: before=db.execute("SELECT * FROM notes ORDER BY id").fetchall()
        s=Store(path)
        try:
            after={n.id:n for n in s.all()}; self.assertEqual(len(after),293)
            for record in records:
                n=after[record["id"]]; self.assertEqual(legacy(n),record)
                self.assertFalse(n.completed); self.assertIsNone(n.completed_at)
                self.assertEqual(len({i["id"] for i in n.items}),len(n.items))
            snapshot=s.migration_snapshot; self.assertTrue(snapshot.is_file())
            self.assertEqual(snapshot.stat().st_mode&0o777,0o600)
            with closing(sqlite3.connect(snapshot)) as db, db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],1)
                self.assertEqual(db.execute("SELECT * FROM notes ORDER BY id").fetchall(),before)
            self.assertEqual(s.db.execute("PRAGMA user_version").fetchone()[0],SCHEMA)
        finally: s.close()
        s=Store(path)
        try:
            self.assertIsNone(s.migration_snapshot); self.assertEqual({n.id:n for n in s.all()},after)
        finally: s.close()
    def test_migration_fault_rolls_back(self):
        path=self.root/"fault.db"; records=[legacy(Note.new()),legacy(Note.new())]; legacy_db(path,records)
        original=Store._put
        count=[0]
        def fail_second(store,note):
            count[0]+=1
            if count[0]==2: raise OSError("injected")
            original(store,note)
        with patch.object(Store,"_put",fail_second), self.assertRaises(OSError): Store(path)
        with closing(sqlite3.connect(path)) as db, db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],1)
            self.assertEqual({r[0]:json.loads(r[1]) for r in db.execute("SELECT * FROM notes")},{r["id"]:r for r in records})
        self.assertEqual(len(list(self.root.glob("before-schema11-*.sqlite3"))),1)
    def test_v1_backup_ids_match_migration(self):
        n=self.checklist(); r=legacy(n); doc={"format":BACKUP_FORMAT,"schema":1,"notes":[r]}
        upgraded=Store.validate_document(doc)[0]; self.assertEqual(legacy(upgraded),r)
        self.assertEqual(Store.validate_document(doc),[upgraded])
        self.store.import_notes([upgraded],restore=True)
        self.assertEqual(self.store.get(n.id),upgraded)
    def test_v2_validation_rejects_broken_fields(self):
        n=self.checklist()
        for mutate in (lambda d:d.pop("completed"),lambda d:d.update(completed=1),lambda d:d.update(completed=True,completed_at=None),lambda d:d.update(completed_at=now()),lambda d:d["items"][0].pop("id"),lambda d:d["items"][1].update(id=d["items"][0]["id"])):
            with self.subTest(mutate=mutate):
                d=asdict(n); mutate(d)
                with self.assertRaises(ValueError): Note.from_dict(d)
    def test_completion_independent_and_noop(self):
        n=self.checklist(pinned=True,reminder=now(),reminded=True)
        self.assertEqual(self.store.batch([n.id],"complete"),1)
        saved=self.store.get(n.id)
        self.assertTrue(saved.completed); self.assertIsNotNone(saved.completed_at)
        for field in ("items","pinned","reminder","reminded","created","state"):
            self.assertEqual(getattr(n,field),getattr(saved,field))
        self.assertEqual(self.store.batch([n.id],"complete"),0); self.assertEqual(self.store.get(n.id),saved)
        self.assertEqual(self.store.query("completed"),[saved])
        self.store.batch([n.id],"archive"); self.assertFalse(self.store.query("completed"))
        self.store.batch([n.id],"unarchive")
        self.store.batch([n.id],"trash"); self.assertFalse(self.store.query("completed"))
        self.store.batch([n.id],"restore"); self.assertTrue(self.store.get(n.id).completed)
        self.store.batch([n.id],"uncomplete"); self.assertIsNone(self.store.get(n.id).completed_at)
    def test_completion_batch_rollback(self):
        a=self.checklist(); b=self.store.save(Note.new())
        original=self.store._put; count=[0]
        def fail(n):
            count[0]+=1
            if count[0]==2: raise OSError("injected")
            original(n)
        with patch.object(self.store,"_put",side_effect=fail),self.assertRaises(OSError):self.store.batch([a.id,b.id],"complete")
        self.assertEqual(self.store.get(a.id),a); self.assertEqual(self.store.get(b.id),b)
        b=self.store.save(replace(b,state="trashed"))
        with self.assertRaises(ValueError):self.store.batch([a.id,b.id],"complete")
        self.assertEqual(self.store.get(a.id),a)
    def test_duplicate_independent_and_copy(self):
        a=self.checklist(color="red",tags=["work"],completed=True,completed_at=now(),pinned=True,reminder=now())
        b=self.store.duplicate(a,False,False); c=self.store.duplicate(a,True,True)
        self.assertFalse(b.completed); self.assertEqual(b.progress,(0,2)); self.assertEqual(c.progress,a.progress)
        self.assertTrue(c.completed); self.assertNotEqual(c.completed_at,a.completed_at)
        self.assertFalse({i["id"] for i in a.items}&{i["id"] for i in c.items})
        self.assertFalse(c.pinned); self.assertIsNone(c.reminder)
        item=a.items[0]; copied=self.store.copy_item_to_note(a.id,item["id"],"New")
        self.assertEqual((copied.body,copied.tags,copied.color),(item["text"],a.tags,a.color))
        self.assertEqual(self.store.get(a.id),a)
        with self.assertRaises(ValueError):self.store.copy_item_to_note(a.id,"absent","New")
    def test_v2_backup_and_readable(self):
        a=self.checklist(completed=True,completed_at=now())
        p=self.root/"backup.json"; self.store.export(p)
        self.assertEqual(Store.read_document(p),[a]); self.assertEqual(json.loads(p.read_text())["schema"],SCHEMA)
        self.assertIn("Completion: Completed",readable_note(a))
        self.assertIn("Café 😀",readable_note(a,"md"))
        self.store.import_notes(Store.read_document(p),restore=True); self.assertEqual(self.store.get(a.id),a)
    def test_draft_conflict_and_independent_metadata(self):
        n=self.checklist(reminder=now())
        self.store.save(replace(n,reminded=True))
        changed=self.store.commit_draft(n,replace(n,title="Changed")); self.assertTrue(changed.reminded)
        with self.assertRaises(ValueError):self.store.commit_draft(n,replace(n,title="Conflict"))
        self.assertEqual(self.store.get(n.id),changed)
        self.assertEqual(self.store.commit_draft(changed,changed),changed)
        new=Note.new(); self.store.commit_draft(None,new)
        with self.assertRaises(ValueError):self.store.commit_draft(None,new)
    def test_journal_private_classification_and_failure(self):
        a=self.checklist(); draft=replace(a,title="Draft")
        j=DraftJournal(self.root); j.write(a,draft,"pending","tags")
        self.assertEqual(j.path.stat().st_mode&0o777,0o600)
        self.assertEqual(j.read(),(a,draft,"pending","tags"))
        self.assertEqual(j.classify(self.store,a,draft,"pending"),"resume")
        previous=j.path.read_bytes()
        with patch("mosayq_pad.drafts.atomic_text",side_effect=OSError("injected")),self.assertRaises(OSError):j.write(a,a)
        self.assertEqual(j.path.read_bytes(),previous)
        self.store.commit_draft(a,draft)
        self.assertEqual(j.classify(self.store,a,draft),"committed")
        self.store.save(replace(draft,title="conflict"))
        self.assertEqual(j.classify(self.store,a,draft),"conflict")
        self.assertEqual(j.retain().read_bytes(),previous); self.assertFalse(j.path.exists())
    def test_journal_reject_symlink_and_export(self):
        j=DraftJournal(self.root); target=self.root/"other"; target.write_text("untouched")
        j.path.symlink_to(target)
        with self.assertRaises(ValueError):j.write(None,Note.new())
        self.assertEqual(target.read_text(),"untouched")
        j.path.unlink(); j.write(None,Note.new())
        with self.assertRaises(ValueError):self.store.export(j.path)
    def test_corrupt_v2_does_not_upgrade(self):
        path=self.root/"bad.db"; bad=Store(path); n=bad.save(Note.new())
        d=asdict(n);d.pop("completed")
        with bad.db: bad.db.execute("UPDATE notes SET payload=?",(json.dumps(d),))
        bad.close()
        with self.assertRaises(ValueError):Store(path)

try:
    from mosayq_pad.qt import QtCore as C, QtWidgets as W, QtGui as G, q, enum
    from mosayq_pad.app import MainWindow, ROLE, CHECKED, literal_matches
    from mosayq_pad.qt import QT_MAJOR
    if QT_MAJOR==6: from PyQt6.QtTest import QTest
    else: from PyQt5.QtTest import QTest
    HAS_QT=True
except ImportError:
    HAS_QT=False

@unittest.skipUnless(HAS_QT,"No Qt binding")
class WorkflowGUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=W.QApplication.instance() or W.QApplication([])

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.root=Path(self.temp.name)
        self.store=Store(self.root/"notes.sqlite3")
        self.settings=C.QSettings(str(self.root/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
        self.settings.setValue("open_existing_notes","reader")
        self.w=MainWindow(self.store,self.settings);self.w.resize(1250,950);self.w.show();self.app.processEvents()
    def tearDown(self):
        with patch("mosayq_pad.app.execute",side_effect=AssertionError("Unexpected prompt")):
            self.w.close()
        self.w.deleteLater(); self.app.processEvents(); self.store.close();self.temp.cleanup()
    def show(self,n):
        n=self.store.save(n);self.w.refresh();self.w.show_note(n);self.app.processEvents();return n
    def check(self):
        return self.show(replace(Note.new("checklist"),title="Example",items=[new_item("Zulu"),new_item("alpha\nStraße 😀",True),new_item("Zulu")]))
    def test_new_draft_and_reader_automatic_save(self):
        w=self.w; w.create("text"); w.editor.title.setText("New"); w.editor.body.setPlainText("Draft"); ident=w.current.id
        self.assertIsNone(self.store.get(ident)); self.assertEqual(w.notes.count(),0)
        self.assertTrue(w.checkpoint()); self.assertTrue(w.journal.path.exists())
        self.assertTrue(w.flush());self.assertTrue(w.editing);self.assertFalse(w.journal.path.exists())
        w.editor.body.setPlainText("Next edit");w.finish_edit()
        self.assertFalse(w.editing);self.assertTrue(w.editor.body.isReadOnly());self.assertTrue(w.editor.title.isReadOnly())
        self.assertEqual(self.store.get(ident).body,"Next edit")
        w.create("text"); second=w.current.id; w.finish_edit();self.assertIsNone(self.store.get(second))
    def test_navigation_failure_retains_edit_then_retry(self):
        w=self.w;n=self.show(replace(Note.new(),body="old"));w.begin_edit();w.editor.body.setPlainText("new")
        with patch.object(self.store,"commit_draft",side_effect=OSError("injected")),patch("mosayq_pad.app.execute",side_effect=AssertionError("Unexpected prompt")):
            w.select_view("trash")
            self.assertFalse(w.flush())
        self.assertTrue(w.editing);self.assertEqual(w.current.id,n.id);self.assertEqual(w.view,"all")
        self.assertEqual(self.store.get(n.id),n);self.assertTrue(w.journal.path.exists())
        with patch("mosayq_pad.app.execute",side_effect=AssertionError("Unexpected prompt")):
            w.select_view("trash")
        self.assertEqual(w.view,"trash");self.assertEqual(self.store.get(n.id).body,"new")
    def test_checkpoint_failure_does_not_change_saved_note(self):
        n=self.show(Note.new());w=self.w;w.begin_edit();w.editor.title.setText("changed")
        with patch.object(w.journal,"write",side_effect=OSError("injected")):
            self.assertFalse(w.checkpoint())
        self.assertEqual(self.store.get(n.id),n);self.assertTrue(w.dirty)
    def test_recover_resume_explicit(self):
        w=self.w;n=self.show(Note.new());draft=replace(n,title="Recovered")
        w.journal.write(n,draft)
        def choose(box):
            next(b for b in box.buttons() if b.text()=="Resume").click()
        with patch("mosayq_pad.app.execute",side_effect=choose):w.recover_draft()
        self.assertTrue(w.editing);self.assertEqual(w.editor.title.text(),"Recovered");self.assertEqual(self.store.get(n.id),n)
        w.finish_edit();self.assertEqual(self.store.get(n.id).title,"Recovered")
    def test_corrupt_recovery_retained(self):
        w=self.w;w.journal.path.write_text("not json")
        with patch.object(w,"error") as err:w.recover_draft()
        self.assertTrue(err.called);self.assertFalse(w.journal.path.exists())
        self.assertEqual(next(self.root.glob("retained-draft-*.json")).read_text(),"not json")
    def test_native_checkbox_and_undo_shortcut(self):
        n=self.check();w=self.w;e=w.editor
        row=e.checks.item(0);r=e.checks.visualItemRect(row)
        QTest.mouseClick(e.checks.viewport(),q("MouseButton","LeftButton"),pos=C.QPoint(r.left()+10,r.top()+r.height()//2))
        self.app.processEvents();self.assertTrue(self.store.get(n.id).items[0]["done"])
        e.checks.setFocus();self.app.processEvents()
        QTest.keyClick(e.checks,q("Key","Key_Z"),q("KeyboardModifier","ControlModifier"))
        self.app.processEvents();self.assertFalse(self.store.get(n.id).items[0]["done"])
    def test_reader_edit_save_buttons(self):
        n=self.show(Note.new());w=self.w;e=w.editor
        e.edit.click();self.assertTrue(w.editing)
        e.title.setText("via controls");e.done.click()
        self.assertFalse(w.editing);self.assertEqual(self.store.get(n.id).title,"via controls")
    def test_reader_checkbox_undo_and_completion_independent(self):
        n=self.check();w=self.w;e=w.editor
        self.assertFalse(w.editing)
        e.check_all(True);self.app.processEvents()
        self.assertEqual(self.store.get(n.id).progress,(3,3));self.assertFalse(self.store.get(n.id).completed)
        e.undo();self.app.processEvents();self.assertEqual(self.store.get(n.id).items,n.items)
        e.redo();self.app.processEvents();self.assertEqual(self.store.get(n.id).progress,(3,3))
        w.toggle_complete();self.assertTrue(self.store.get(n.id).completed);self.assertEqual(e.complete.text(),"Mark Incomplete")
        w.toggle_complete();self.assertFalse(self.store.get(n.id).completed);self.assertEqual(self.store.get(n.id).progress,(3,3))
    def test_reader_failed_undo_keeps_history(self):
        n=self.check();w=self.w;e=w.editor;e.check_all(True)
        saved=self.store.get(n.id);pos=e.history_pos
        with patch.object(self.store,"commit_draft",side_effect=OSError("injected")),patch.object(w,"error"):
            e.undo()
        self.assertEqual(self.store.get(n.id),saved);self.assertEqual(e.history_pos,pos);self.assertEqual(e.items,saved.items)
    def test_checklist_identity_multiline_reorder_undo(self):
        n=self.check();w=self.w;e=w.editor;w.begin_edit()
        e.checks.setCurrentRow(2);e.move_item(-1)
        self.assertEqual([i["id"] for i in e.items],[n.items[i]["id"] for i in (0,2,1)])
        e.item_input.setText("  line 1\n[[link]] 😀\nline 3  ");e.add_item()
        self.assertEqual(e.items[-1]["text"],"  line 1\n[[link]] 😀\nline 3  ")
        ident=e.items[-1]["id"];e.undo();e.redo();self.assertEqual(e.items[-1]["id"],ident)
        self.assertEqual(self.store.get(n.id),n);w.finish_edit();self.assertEqual(self.store.get(n.id).items[-1]["id"],ident)
    def test_presentation_sort_hide_and_remove(self):
        n=self.check();w=self.w;e=w.editor
        e.item_order.setCurrentIndex(e.item_order.findData("title"));self.assertEqual(e.checks.item(0).data(ROLE),n.items[1]["id"])
        e.hide_done.setChecked(True);self.assertEqual(e.checks.count(),2);self.assertIn("1 hidden",e.check_progress.text())
        self.assertEqual(self.store.get(n.id),n)
        w.begin_edit();self.assertFalse(e.up.isEnabled());self.assertFalse(e.down.isEnabled())
        with patch("mosayq_pad.app.confirm",return_value=False):e.clear_completed()
        self.assertEqual(e.items,n.items)
        with patch("mosayq_pad.app.confirm",return_value=True):e.clear_completed()
        self.assertEqual(len(e.items),2);e.undo();self.assertEqual(e.items,n.items)
    def test_find_unicode_title_body_wrap(self):
        n=self.show(replace(Note.new(),title="Straße",body="😀 STRASSE\nstrasse"));w=self.w;e=w.editor
        e.open_find();e.find_input.setText("strasse")
        self.assertEqual(len(e.find_hits),3);e.find_next(-1);self.assertIn("wrapped",e.find_count.text())
        e.find_case.setChecked(True);self.assertEqual(len(e.find_hits),1)
        e.close_find();self.assertTrue(e.find_bar.isHidden());self.assertEqual(self.store.get(n.id),n)
        self.assertEqual(literal_matches("😀 Straße","STRASSE",False),[(2,8)])
    def test_find_reveals_hidden_without_write(self):
        n=self.check();w=self.w;e=w.editor;e.hide_done.setChecked(True)
        e.open_find();e.find_input.setText("STRASSE");self.assertEqual(e.checks.count(),3)
        self.assertEqual(e.current_item_id(),n.items[1]["id"])
        e.close_find();self.assertEqual(e.checks.count(),2);self.assertEqual(self.store.get(n.id),n)
    def test_trash_read_only_find(self):
        n=self.show(replace(Note.new("checklist"),state="trashed",items=[new_item("hello")]))
        w=self.w;w.begin_edit();self.assertFalse(w.editing);w.toggle_complete();w.editor.check_all(True)
        self.assertEqual(self.store.get(n.id),n)
    def test_top_aligned_empty_intermediate_views(self):
        w=self.w;w.resize(1024,1150)
        for view in ("all","pinned","checklists","reminders","completed","archive","trash"):
            w.select_view(view);self.app.processEvents()
            top=w.splitter.mapToGlobal(C.QPoint(0,0)).y()
            self.assertLess(w.view_title.mapToGlobal(C.QPoint(0,0)).y()-top,30)
            self.assertLess(w.blank_list.mapToGlobal(C.QPoint(0,0)).y()-top,85)
            label=w.editor_pages.currentWidget().layout().itemAt(0).widget()
            self.assertLess(label.mapToGlobal(C.QPoint(0,0)).y()-top,30)
        self.assertTrue(w.empty_trash_btn.isHidden())
    def test_top_aligned_multi_selection_and_completion_actions(self):
        w=self.w;a=self.show(Note.new());b=self.show(replace(Note.new(),completed=True,completed_at=now()))
        w.selected_ids={a.id,b.id};w.restore_selection();w.sync_editor();self.app.processEvents()
        self.assertEqual(w.editor_pages.currentIndex(),2)
        self.assertLess(w.multi_label.mapToGlobal(C.QPoint(0,0)).y()-w.splitter.mapToGlobal(C.QPoint(0,0)).y(),30)
        self.assertTrue(w.batch_actions["complete"].isEnabled());self.assertTrue(w.batch_actions["uncomplete"].isEnabled())
        self.assertFalse(w.note_actions["find"].isEnabled())
