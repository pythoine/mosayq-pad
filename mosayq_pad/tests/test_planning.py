"""Schema-8 deadline and importance contracts, independently of reminders/calendar."""
from copy import deepcopy
from dataclasses import asdict,replace
from datetime import datetime,timezone,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json,uuid
from mosayq_pad.storage import Store,Note,BackupNotes,new_item,validate_due_date,SCHEMA
from mosayq_pad.backups import Repository,default_destination,profile_id,verify_bundle,encode,digest,bundle_name,recover_notes
from mosayq_pad.drafts import DraftJournal
from mosayq_pad.app import MainWindow,DueDateDialog,BROWSE_MODES,deadline_label
from mosayq_pad.qt import QtWidgets as W,QtCore as C,enum
DAY="2026-12-28"
T=datetime(2026,12,28,12,tzinfo=timezone.utc)

class PlanningStore(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.root=Path(self.tmp.name)
        self.s=Store(self.root/"profile"/"notes.sqlite3")
    def tearDown(self):self.s.close();self.tmp.cleanup()
    def note(self,**kw):return self.s.save(replace(Note.new("checklist" if "items" in kw else "text"),**kw))
    def change(self,field,value,*notes):
        return self.s.set_planning([n.id for n in notes],field,value,expected=notes)
    def ids(self,view,**kw):return {n.id for n in self.s.query(view,day=DAY,**kw)}
    def test_strict_defaults_and_dates(self):
        self.assertEqual(SCHEMA,11)
        n=self.note();self.assertFalse(n.important);self.assertIsNone(n.due_date)
        for value in ("0001-01-01","9999-12-31","2028-02-29",None):
            self.assertEqual(validate_due_date(value),value)
        for value in ("2027-02-29","2026-2-01","2026-12-28T00:00:00","0000-01-01","10000-01-01","",True,0,[],{}):
            with self.assertRaises(ValueError):self.change("due_date",value,n)
        for value in (1,0,None,"false",[]):
            with self.assertRaises(ValueError):self.change("important",value,n)
        doc=self.s.document()
        for mutate in (lambda d:d["notes"][0].pop("important"),lambda d:d["notes"][0].pop("due_date"),
                       lambda d:d["notes"][0].update(important=1),lambda d:d["notes"][0].update(due_date="2026-02-29"),
                       lambda d:d.update(schema=7)):
            broken=deepcopy(doc);mutate(broken)
            with self.assertRaises(ValueError):Store.validate_document(broken)
    def test_scopes_overlap_and_filters(self):
        a=self.note(title="Meeting",important=True,due_date=DAY)
        b=self.note(title="Meeting",due_date="2026-12-27",color="blue")
        c=self.note(due_date="2026-12-29",items=[new_item("Checked",True)])
        d=self.note(important=True,pinned=False)
        e=self.note(pinned=True)
        done=self.note(important=True,due_date=DAY,completed=True,completed_at=Note.new().created)
        for state in ("archived","trashed"):self.note(state=state,important=True,due_date=DAY)
        self.assertEqual(self.ids("important"),{a.id,d.id})
        self.assertEqual(self.ids("due_today"),{a.id})
        self.assertEqual(self.ids("planned"),{a.id,b.id,c.id})
        self.assertEqual(self.ids("overdue"),{b.id})
        self.assertEqual(self.ids("planned",search="meeting",color="blue"),{b.id})
        self.assertEqual(self.ids("pinned"),{e.id})
        self.assertIn(done.id,self.ids("all"))
        self.assertEqual(deadline_label(done,"2027-01-01"),"Due: "+DAY)
        self.assertEqual(deadline_label(a,"2027-01-01"),"Overdue: "+DAY)
    def test_independent_metadata_and_draft_merge(self):
        f=self.s.create_folder("Work")
        n=self.note(body="original",folder_id=f,pinned=True,calendar_date="2026-12-25")
        self.assertEqual(self.change("important",True,n),1)
        self.assertEqual(self.change("due_date",DAY,n),1)
        latest=self.s.get(n.id)
        self.assertEqual(replace(latest,modified=n.modified,important=False,due_date=None),n)
        saved=self.s.commit_draft(n,replace(n,body="edited"))
        self.assertEqual(saved.body,"edited");self.assertTrue(saved.important);self.assertEqual(saved.due_date,DAY)
        self.assertEqual(self.change("due_date",DAY,saved),0);self.assertEqual(self.s.get(n.id),saved)
        with self.assertRaises(ValueError):self.change("important",False,n)
    def test_multi_atomic_failure_and_stale_expected(self):
        a=self.note();b=self.note(important=True,state="archived");c=self.note(state="trashed")
        before=self.s.all()
        with self.assertRaises(ValueError):self.change("important",True,a,c)
        self.assertEqual(self.s.all(),before)
        original=self.s._put;calls=[]
        def fail(n,*args,**kwargs):
            original(n,*args,**kwargs);calls.append(n.id)
            if len(calls)==1:raise OSError("injected")
        with patch.object(self.s,"_put",side_effect=fail),self.assertRaises(OSError):self.change("due_date",DAY,a,b)
        self.assertEqual(len(calls),1);self.assertEqual(self.s.all(),before)
        self.assertEqual(self.change("important",True,a,b),1);self.assertEqual(self.s.get(b.id),b)
        current=self.s.get(a.id)
        with self.assertRaises(ValueError):self.change("important",False,a,b)
        self.assertEqual(self.s.get(a.id),current)
        self.assertEqual(self.change("due_date",DAY,current,b),2)
        self.assertEqual(self.change("due_date",None,*self.s.selected([a.id,b.id])),2)
    def test_sort_order_and_ties(self):
        a,b,c,d,e=[replace(Note.new(),body=str(i)) for i in range(5)]
        notes=[replace(a,due_date=DAY),replace(b,due_date=DAY,modified=a.modified),
               replace(c,due_date="2026-12-27"),replace(d,pinned=True),e]
        self.s.import_notes(BackupNotes(notes,self.s.palette,{}))
        self.assertEqual([n.id for n in self.s.query(sort="due_date",day=DAY)],
                         [d.id,c.id,*sorted([a.id,b.id]),e.id])
    def test_lifecycle_and_the_two_schedules(self):
        n=self.note(important=True,due_date=DAY,calendar_date="2026-12-29",
                    calendar_repeat="weekly",reminder="2026-12-30T10:00:00+00:00")
        for action,visible in (("complete",False),("uncomplete",True),("archive",False),
                               ("unarchive",True),("trash",False),("restore",True)):
            self.s.batch([n.id],action)
            self.assertEqual(n.id in self.ids("planned"),visible)
            x=self.s.get(n.id)
            self.assertTrue(x.important);self.assertEqual(x.due_date,DAY)
            self.assertEqual((x.calendar_date,x.calendar_repeat,x.reminder),(n.calendar_date,n.calendar_repeat,n.reminder))
        self.assertEqual(self.change("due_date",None,self.s.get(n.id)),1)
        x=self.s.get(n.id);self.assertEqual((x.calendar_date,x.reminder),(n.calendar_date,n.reminder))
    def test_duplication_and_new_targets(self):
        n=self.note(body="[[Target]]",important=True,due_date=DAY)
        d=self.s.duplicate(n);self.assertTrue(d.important);self.assertEqual(d.due_date,DAY)
        _,target=self.s.bind_link(n,"target",new_kind="text",title="Target",color="yellow")
        self.assertFalse(target.important);self.assertIsNone(target.due_date)
        task=self.note(items=[new_item("Task")],important=True,due_date=DAY)
        copied=self.s.copy_item_to_note(task.id,task.items[0]["id"],"Task")
        self.assertFalse(copied.important);self.assertIsNone(copied.due_date)
    def test_historical_schema7_and_managed_restore(self):
        folder=self.s.create_folder("Empty")
        n=self.note(body="old")
        row=asdict(n);row["calendar_repeat"]="none";row.pop("important");row.pop("due_date");row.pop("my_day_date");row.pop("due_repeat")
        doc=self.s.document();doc.update(schema=7,notes=[row]);doc.pop("folder_groups");doc["folders"]=[{"id":f["id"],"name":f["name"]} for f in doc["folders"]]
        original=Store.validate_document(doc)
        self.assertEqual(original,[n]);self.assertEqual(original.folders,{folder:"Empty"})
        payload=encode(doc)
        repo=Repository(default_destination(self.s.path.parent),profile_id(self.s.path.parent))
        meta={"format":"mosayq-pad-recovery","version":1,"id":str(uuid.uuid4()),"profile":repo.owner,
              "origin":"automatic","created":doc["exported"],"app_version":"0.1.5","schema":7,"count":1,
              "length":len(payload),"sha256":digest(payload),"fingerprint":digest(encode({"schema":7,"palette":doc["palette"],"folders":doc["folders"],"notes":[row]}))}
        point=repo.destination.path/bundle_name(meta);point.mkdir()
        (point/"manifest.json").write_bytes(encode(meta));(point/"notes.json").write_bytes(payload)
        entry=repo.catalogue()[0];self.assertEqual(entry.meta,meta)
        _,restored,_=repo.verify(entry);self.assertEqual(restored,original);self.assertEqual(restored.folders,original.folders)
        with self.assertRaises(ValueError):repo.delete(entry)
        self.change("important",True,n)
        self.s.import_notes(restored,restore=True);self.assertEqual(self.s.all(),[n])
        self.assertTrue(point.exists())
    def test_metadata_only_backup_and_recovery(self):
        f=self.s.create_folder("Work");n=self.note(folder_id=f)
        repo=Repository(default_destination(self.s.path.parent),profile_id(self.s.path.parent))
        a=repo.run(self.s.path,moment=T)
        self.change("important",True,n);b=repo.run(self.s.path,moment=T+timedelta(days=1))
        self.change("due_date",DAY,self.s.get(n.id));c=repo.run(self.s.path,moment=T+timedelta(days=2))
        self.assertEqual([x.status for x in (a,b,c)],["created"]*3)
        self.assertEqual(len({x.latest["fingerprint"] for x in (a,b,c)}),3)
        _,notes,_=verify_bundle(c.path)
        self.assertEqual(notes,self.s.all());self.assertEqual(notes.folders,self.s.folders)
        p=self.root/"recovered";self.assertEqual(recover_notes(notes,p),1)
        r=Store(p/"notes.sqlite3")
        try:self.assertEqual(r.all(),self.s.all());self.assertEqual(r.folders,self.s.folders)
        finally:r.close()
    def test_old_draft_and_new_creation_identity(self):
        n=self.note(body="original")
        journal=DraftJournal(self.s.path.parent)
        journal.write(n,replace(n,body="edited"))
        d=json.loads(journal.path.read_text());d["schema"]=7
        for key in ("baseline","draft"):
            d[key]["calendar_repeat"]="none";d[key].pop("important");d[key].pop("due_date");d[key].pop("my_day_date");d[key].pop("due_repeat")
        journal.path.write_text(json.dumps(d))
        self.change("due_date",DAY,n);self.change("important",True,n)
        base,draft,*_=journal.read()
        self.assertEqual(journal.classify(self.s,base,draft),"resume")
        merged=self.s.commit_draft(base,draft);self.assertEqual(merged.due_date,DAY);self.assertTrue(merged.important)
        self.assertEqual(journal.classify(self.s,None,replace(merged,important=False)),"conflict")

class PlanningGUI(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=W.QApplication.instance() or W.QApplication([])

    def setUp(self):
        self.tmp=TemporaryDirectory();self.root=Path(self.tmp.name);self.s=Store(self.root/"notes.sqlite3")
        pref=C.QSettings(str(self.root/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
        pref.setValue("backups/frequency","off");pref.setValue("open_existing_notes","reader")
        self.w=MainWindow(self.s,pref);self.w.show();self.app.processEvents()
    def tearDown(self):
        self.w.close();self.w.deleteLater();self.app.processEvents();self.s.close();self.tmp.cleanup()
    def test_reader_actions_and_cancel(self):
        w=self.w;n=self.s.save(replace(Note.new(),body="Text"))
        w.select_view("all");w.show_note(n,opening=False)
        w.toggle_importance();self.assertTrue(self.s.get(n.id).important)
        self.assertEqual(w.note_actions["importance"].text(),"Remove Importance")
        with patch("mosayq_pad.app.execute",return_value=0):w.due_date_dialog()
        self.assertIsNone(self.s.get(n.id).due_date)
        def chosen(d):d.picker.setDate(C.QDate(2026,12,28));d.accept_date();return 1
        with patch("mosayq_pad.app.execute",side_effect=chosen):w.due_date_dialog()
        self.assertEqual(self.s.get(n.id).due_date,DAY)
        self.assertIn(DAY,w.editor.deadline_button.text())
        w.planning_action("due_date",None);self.assertIsNone(self.s.get(n.id).due_date)
    def test_picker_boundaries(self):
        for value in ("0001-01-01","9999-12-31","2028-02-29"):
            d=DueDateDialog(self.w,value);d.accept_date();self.assertEqual(d.result_date,value)
        d=DueDateDialog(self.w,DAY);d.none.setChecked(True);d.accept_date();self.assertIsNone(d.result_date)
        with patch("mosayq_pad.app.local_day",return_value=DAY):
            d=DueDateDialog(self.w);d.shortcut(1);d.accept_date();self.assertEqual(d.result_date,"2026-12-29")
    def test_batch_and_all_layouts(self):
        w=self.w;notes=[self.s.save(replace(Note.new(),body=str(i),due_date=DAY)) for i in range(3)]
        w.select_view("planned")
        for layout in ("side-by-side","stacked"):
            w.set_layout(layout)
            for mode in BROWSE_MODES:w.set_view_mode(mode);self.assertEqual(w.notes.count(),3)
        w.notes.selectAll();self.app.processEvents()
        self.assertEqual(w.selected_ids,{n.id for n in notes})
        self.assertTrue(w.planning_action("important",True))
        self.assertTrue(all(n.important for n in self.s.all()))
        self.assertTrue(w.planning_action("due_date",None))
        self.assertEqual(w.notes.count(),0)
        w.select_view("important");self.assertEqual(w.notes.count(),3)
    def test_smart_creation_and_blank(self):
        w=self.w;w.select_view("important");w.create("text")
        self.assertEqual(w.view,"all");self.assertFalse(w.current.important)
        w.planning_action("important",True)
        self.assertEqual(self.s.all(),[])
        w.editor.body.setPlainText("Body");self.assertTrue(w.flush())
        self.assertTrue(self.s.get(w.current.id).important)
        w.select_view("planned");w.create("text");self.assertIsNone(w.current.due_date)
    def test_day_rollover_preserves_dirty_editor(self):
        w=self.w;n=self.s.save(replace(Note.new(),body="Original",due_date=DAY))
        with patch("mosayq_pad.app.local_day",return_value=DAY):
            w.select_view("due_today");w.show_note(n,opening=False);w.begin_edit()
            w.editor.body.setPlainText("Pending");before=self.s.get(n.id)
            w.check_planning_day(day="2026-12-29")
            self.assertEqual(w.notes.count(),0);self.assertEqual(w.current.id,n.id)
            self.assertEqual(w.editor.body.toPlainText(),"Pending");self.assertEqual(self.s.get(n.id),before)
            self.assertTrue(w.flush());self.assertEqual(self.s.get(n.id).body,"Pending")
    def test_activation_and_stale_history(self):
        w=self.w;f=self.s.create_folder("Work")
        a=self.s.save(replace(Note.new(),title="Source",body="[[Target]]",due_date=DAY,folder_id=f))
        b=self.s.save(replace(Note.new(),title="Target"))
        with patch("mosayq_pad.app.local_day",return_value=DAY),patch("mosayq_pad.storage.local_day",return_value=DAY):
            w.select_view("due_today");w.show_note(a,opening=False)
            w.follow_link("target");self.assertEqual(w.current.id,b.id)
        with patch("mosayq_pad.app.local_day",return_value="2026-12-29"),patch("mosayq_pad.storage.local_day",return_value="2026-12-29"):
            w.planning_activation(enum(C.Qt,"ApplicationState","ApplicationActive"))
            w.navigate_history(False)
            self.assertEqual((w.view,w.tag,w.current.id),("folder",f,a.id))
    def test_save_failure_blocks_metadata(self):
        w=self.w;w.create("text");w.editor.body.setPlainText("Pending")
        with patch.object(self.s,"commit_draft",side_effect=OSError("disk")),patch.object(w,"error"):
            self.assertFalse(w.planning_action("important",True))
        self.assertEqual(self.s.all(),[]);self.assertTrue(w.dirty);self.assertTrue(w.flush())
        self.assertFalse(self.s.get(w.current.id).important)
