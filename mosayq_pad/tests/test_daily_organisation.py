"""Schema 11, folder presentation and completion-driven task recurrence."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from pathlib import Path
from tempfile import TemporaryDirectory
from dataclasses import replace,asdict
from datetime import date,timedelta
from unittest import TestCase
from unittest.mock import patch
import json,sqlite3
from mosayq_pad.storage import Store,Note,new_item,local_day,now,next_task_date,SCHEMA,historical_record10
from mosayq_pad.recurrence import make_rule,with_exclusion
from mosayq_pad.backups import Repository,default_destination,choose_destination,profile_id,verify_bundle,recover_notes,fingerprint,BackupError
from mosayq_pad.app import MainWindow,DueDateDialog,ROLE
from mosayq_pad.qt import QtWidgets as W,QtCore as C,enum
from mosayq_pad.drafts import DraftJournal

class Planning11(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.root=Path(self.tmp.name);self.s=Store(self.root/"live"/"notes.sqlite3")
        self.anchor=date(2024,1,31)
    def tearDown(self): self.s.close();self.tmp.cleanup()
    def task(self,kind="checklist",**kw):
        n=replace(Note.new(kind),title="Repeat",items=[new_item("Done",True),new_item("Remain")] if kind=="checklist" else [],due_date=self.anchor.isoformat(),**kw)
        n=self.s.save(n)
        return self.s.set_task_schedule(n,n.due_date,{"anchor":n.due_date,"recurrence":make_rule("monthly",self.anchor)})
    def complete(self,n,day,stop=False):
        with patch("mosayq_pad.storage.local_day",return_value=day):
            return self.s.complete_task(n,day,stop)
    def test_atomic_completion_and_independence(self):
        f=self.s.create_folder("Work")
        n=self.task(folder_id=f,pinned=True,important=True,my_day_date="2024-01-31",calendar_date="2024-01-31")
        old,new=self.complete(n,"2024-01-30")
        self.assertEqual(old.id,n.id);self.assertTrue(old.completed);self.assertIsNone(old.due_repeat)
        self.assertEqual(old.items,n.items);self.assertEqual(new.due_date,"2024-02-29")
        self.assertEqual(new.due_repeat,n.due_repeat);self.assertEqual(new.folder_id,f);self.assertTrue(new.important)
        self.assertFalse(new.pinned);self.assertIsNone(new.calendar_date);self.assertIsNone(new.my_day_date)
        self.assertFalse(any(i["done"] for i in new.items));self.assertNotEqual([i["id"] for i in new.items],[i["id"] for i in n.items])
        with self.assertRaises(ValueError):self.complete(n,"2024-01-30")
        self.assertEqual(len(self.s.all()),2)
    def test_repeat_late_finite_and_stop(self):
        n=self.task("text")
        self.assertEqual(next_task_date(n,"2024-03-01"),"2024-03-31")
        r=make_rule("monthly",self.anchor,end={"kind":"count","value":2})
        r=with_exclusion(self.anchor,r,date(2024,2,29))
        n=self.s.set_task_schedule(n,n.due_date,{"anchor":n.due_date,"recurrence":r})
        old,new=self.complete(n,"2024-01-31");self.assertTrue(old.completed);self.assertIsNone(new)
        n=self.task("text");self.assertIsNone(self.complete(n,"2024-01-31",True)[1])
    def test_rollback_second_write_and_batch_guard(self):
        n=self.task()
        original=self.s._put
        def fail(v):
            if v.id!=n.id:raise OSError("injected failure")
            original(v)
        with patch.object(self.s,"_put",side_effect=fail),self.assertRaises(OSError):self.complete(n,"2024-01-31")
        self.assertEqual(self.s.all(),[n])
        with self.assertRaises(ValueError):self.s.batch([n.id],"complete")
        with self.assertRaises(ValueError):self.s.set_planning([n.id],"due_date","2025-01-01",expected=[n])
        self.assertIsNone(self.s.duplicate(n).due_repeat)
    def test_archive_and_no_replay(self):
        n=self.task(state="archived")
        with self.assertRaises(ValueError):self.complete(n,"2024-01-31")
        old,new=self.complete(n,"2024-01-31",True);self.assertIsNone(new);self.assertTrue(old.completed)
        self.s.batch([old.id],"uncomplete");self.assertIsNone(self.s.get(old.id).due_repeat)
    def test_group_removal_snapshot_and_stale(self):
        g=self.s.change_group("new",name="Group");f=self.s.create_folder("Work",g)
        n=self.s.save(replace(Note.new(),folder_id=f,body="Keep"))
        expected=self.s.folder_details;self.s.change_folder_details(f,icon="star",expected=expected)
        with self.assertRaises(ValueError):self.s.change_group("remove",g,expected=expected)
        self.s.change_group("remove",g,expected=self.s.folder_details)
        self.assertEqual(self.s.get(n.id),n);self.assertEqual(self.s.folder_details[1][f],{"group_id":None,"icon":"star"})
        self.assertIn(g,verify_bundle(self.s.last_safety_point)[1].groups)
    def test_group_export_and_collision(self):
        g=self.s.change_group("new",name="G");f=self.s.create_folder("Work",g)
        other=self.s.change_group("new",name="Empty")
        n=self.task(folder_id=f)
        doc=self.s.document([n]);self.assertEqual([x["id"] for x in doc["folder_groups"]],[g])
        data=Store.validate_document(self.s.document())
        self.s.import_notes(data)
        self.assertEqual(len(self.s.folder_details[0]),4)
        copies=[x for x in self.s.all() if x.id!=n.id]
        self.assertEqual(len(copies),1);self.assertNotEqual(copies[0].folder_id,f)
        self.assertIsNotNone(copies[0].due_repeat)
        self.s.import_notes(data,restore=True);self.assertEqual(self.s.folder_details,(data.groups,data.attributes))
    def test_invalid_groups_and_rule(self):
        g=self.s.change_group("new",name="G");f=self.s.create_folder("Work",g);n=self.task(folder_id=f)
        for mut in (lambda d:d["folders"][0].update(group_id="unknown"),lambda d:d["folders"][0].update(icon="invalid"),
                    lambda d:d["notes"][0].update(due_date="2024-02-01"),lambda d:d["notes"][0].pop("due_repeat")):
            doc=self.s.document();mut(doc)
            with self.assertRaises(ValueError):Store.validate_document(doc)
    def test_both_destinations_and_empty_group(self):
        g=self.s.change_group("new",name="Empty")
        owner=profile_id(self.s.path.parent);custom=self.root/"custom";custom.mkdir()
        for i,dest in enumerate((default_destination(self.s.path.parent),choose_destination(custom))):
            repo=Repository(dest,owner);p=repo.run(self.s.path,manual=True)
            m,notes,_=verify_bundle(p.path);self.assertEqual(m["schema"],11)
            self.assertEqual(notes.groups,{g:"Empty"})
            target=self.root/f"recover-{i}";recover_notes(notes,target,current=self.s.path.parent)
            r=Store(target/"notes.sqlite3");self.assertEqual(r.folder_details,self.s.folder_details);r.close()
    def test_schema10_projection_and_draft(self):
        n=self.s.save(replace(Note.new(),calendar_date="2024-01-31",calendar_repeat=make_rule("monthly",self.anchor)))
        self.s.create_folder("Empty")
        doc=self.s.document();doc["schema"]=10;doc.pop("folder_groups");doc["folders"]=[{"id":f["id"],"name":f["name"]} for f in doc["folders"]];doc["notes"]=[historical_record10(n)]
        ns=Store.validate_document(doc);self.assertEqual(ns,[n]);self.assertEqual(fingerprint(ns,10),fingerprint(Store.validate_document(doc),10))
        journal=DraftJournal(self.s.path.parent)
        journal.path.write_text(json.dumps({"schema":10,"baseline":historical_record10(n),"draft":historical_record10(replace(n,body="draft")),"pending":"","raw_tags":None}))
        base,draft,*_=journal.read();self.assertEqual(journal.classify(self.s,base,draft),"resume")
    def test_planning_union_visibility_and_sort(self):
        d=local_day()
        a=self.s.save(replace(Note.new(),title="A",due_date=d,my_day_date=d))
        b=self.s.save(replace(Note.new(),title="B",due_date=d,important=True))
        c=self.s.save(replace(Note.new(),title="C",completed=True,completed_at=now(),due_date=d))
        self.assertEqual(self.s.query("my_day",day=d),[a])
        self.assertEqual({n.id for n in self.s.query("my_day",day=d,include_due=True)},{a.id,b.id})
        self.assertEqual(self.s.query("all",hide_completed=True,sort="importance")[0],b)
        self.assertEqual(self.s.query("completed",hide_completed=True),[c])
        self.assertEqual(self.s.query("all",sort="title",reverse=True),[c,b,a])
    def test_recurrence_does_not_advance_on_time_or_reminder(self):
        n=self.task("text")
        self.s.query("overdue",day="2025-01-01");self.assertEqual(self.s.all(),[n])
        self.assertEqual(self.s.document()["notes"][0]["due_repeat"],n.due_repeat)

class Gui11(TestCase):
    @classmethod
    def setUpClass(cls):cls.app=W.QApplication.instance() or W.QApplication([])
    def setUp(self):
        self.tmp=TemporaryDirectory();p=Path(self.tmp.name)
        self.s=Store(p/"notes.sqlite3");settings=C.QSettings(str(p/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
        settings.setValue("backups/frequency","off");self.w=MainWindow(self.s,settings);self.w.resize(1200,850);self.w.show();self.app.processEvents()
    def tearDown(self):
        self.w.close();self.w.deleteLater();self.app.processEvents();self.s.close();self.tmp.cleanup()
    def test_group_headers_excluded_selection_and_grid(self):
        d=local_day();a=self.s.save(replace(Note.new(),title="A",due_date=d))
        b=self.s.save(replace(Note.new(),title="B",pinned=True))
        w=self.w;w.set_view_mode("details");w.group_choice.setCurrentIndex(w.group_choice.findData("due"));self.app.processEvents()
        self.assertEqual(w.notes.count(),4);w.notes.selectAll();self.app.processEvents()
        self.assertEqual({n.id for n in w.selected_notes()},{a.id,b.id})
        self.assertIn("2 of 2",w.count.text());w.set_view_mode("grid");self.assertEqual(w.notes.count(),2)
    def test_hidden_menu_reachable_and_due_union(self):
        w=self.w;w.hide_empty=True;w.refresh()
        self.assertNotIn(("my_day",None),dict(w.category_entries()));self.assertIn(("my_day",None),w.category_actions)
        w.choose_category(("my_day",None));self.assertEqual(w.view,"my_day")
        a=self.s.save(replace(Note.new(),title="A",due_date=local_day()))
        w.include_due=True;w.refresh();self.assertEqual(w.notes.count(),1)
        self.assertEqual(w.notes.item(0).data(ROLE).id,a.id)
    def test_due_dialog_roundtrip_and_completion(self):
        d=local_day();n=self.s.save(replace(Note.new(),title="A",due_date=d))
        w=self.w;dialog=DueDateDialog(w,d,task=n)
        dialog.recurrence.preset.setCurrentIndex(dialog.recurrence.preset.findData("daily"));dialog.accept_date()
        self.assertIsNotNone(dialog.result_rule)
        n=self.s.set_task_schedule(n,dialog.result_date,dialog.result_rule)
        w.refresh();w.show_note(n)
        with patch("mosayq_pad.app.confirm",return_value=True):w.toggle_complete()
        self.assertTrue(self.s.get(n.id).completed);self.assertEqual(len(self.s.all()),2)
        self.assertTrue(w.next_task_action.isVisible())
    def test_group_sidebar_icon_and_navigation(self):
        g=self.s.change_group("new",name="Projects");f=self.s.create_folder("App",g)
        self.s.change_folder_details(f,icon="home",expected=self.s.folder_details)
        w=self.w;w.refresh();keys=dict(w.category_entries())
        self.assertIn(("folder",f),keys);self.assertNotIn(("group",g),keys)
        self.assertIn("Projects / App",w.category_actions[("folder",f)].text())
