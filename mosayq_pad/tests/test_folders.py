"""Schema-7 folders: independent storage, recovery and native desktop regressions."""
import json
import sqlite3
import uuid
import os
from copy import deepcopy
from dataclasses import asdict,replace
from datetime import datetime,timezone,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from mosayq_pad.storage import Store,Note,BackupNotes,SCHEMA,new_item,now
from mosayq_pad.backups import (Repository,default_destination,profile_id,verify_bundle,
    fingerprint,encode,digest,bundle_name,recover_notes)
from mosayq_pad.drafts import DraftJournal
from mosayq_pad.app import MainWindow,ROLE,BROWSE_MODES
from mosayq_pad.qt import QtCore as C,QtWidgets as W,enum

T=datetime(2026,12,28,12,tzinfo=timezone.utc)

class Folders(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.root=Path(self.tmp.name)
        self.store=Store(self.root/"profile"/"notes.sqlite3")
        self.a=self.store.create_folder("Work");self.b=self.store.create_folder("Home")
    def tearDown(self):
        self.store.close();self.tmp.cleanup()
    def note(self,kind="text",**kw):
        return self.store.save(replace(Note.new(kind),**kw))
    def move(self,notes,dest):
        return self.store.move_to_folder([n.id for n in notes],dest,expected=notes,expected_name=self.store.folders.get(dest))
    def test_names_and_rename_identity(self):
        f=self.store.create_folder(" Café ")
        n=self.note(folder_id=f)
        for name in ("", " "*2,"UNFILED","unfiled ","work","CAFE\u0301","a\n","\x00","x"*201):
            with self.subTest(name=name),self.assertRaises(ValueError):self.store.create_folder(name)
        self.assertTrue(self.store.rename_folder(f,"CAFÉ","Café"))
        self.assertFalse(self.store.rename_folder(f,"CAFÉ","CAFÉ"))
        with self.assertRaises(ValueError):self.store.rename_folder(f,"Home","CAFÉ")
        with self.assertRaises(ValueError):self.store.rename_folder(f,"Other","Café")
        self.assertEqual(self.store.get(n.id),n)
        self.assertEqual(self.store.folders[f],"CAFÉ")
    def test_queries_all_states_and_independent_metadata(self):
        n=self.note(folder_id=self.a,title="Needle",color="blue",tags=["Work"],pinned=True,calendar_date="2026-12-28")
        b=self.note("checklist",folder_id=self.a,items=[new_item("Needle")],completed=True,completed_at=now())
        ar=self.note(folder_id=self.a,state="archived");tr=self.note(folder_id=self.a,state="trashed")
        u=self.note(title="Other")
        s=self.store
        self.assertEqual({x.id for x in s.query("folder",tag=self.a)},{n.id,b.id})
        self.assertEqual(s.query("folder","needle",self.a,color="blue"),[n])
        self.assertEqual(s.query("unfiled"),[u])
        for view,tag in (("pinned",None),("tag","work"),("calendar",None)):
            self.assertEqual(s.query(view,tag=tag),[n])
        self.assertEqual(s.query("completed"),[b]);self.assertEqual(s.query("checklists"),[b])
        self.assertEqual(s.query("archive"),[ar]);self.assertEqual(s.query("trash"),[tr])
        s.batch([n.id],"archive");s.batch([n.id],"trash");s.batch([n.id],"restore");s.batch([n.id],"unarchive")
        self.assertEqual(s.get(n.id).folder_id,self.a)
        self.assertEqual(len(s.query()),3)
    def test_batch_move_atomic_noop_and_stale(self):
        a=self.note(folder_id=self.a);b=self.note(state="archived");c=self.note(state="trashed")
        before=self.store.all()
        with self.assertRaises(ValueError):self.move([a,c],self.b)
        self.assertEqual(self.store.all(),before)
        with patch.object(self.store,"_put",side_effect=[None,OSError("disk")]),self.assertRaises(OSError):self.move([a,b],self.b)
        self.assertEqual(self.store.all(),before)
        self.assertEqual(self.move([a,b],self.b),2)
        moved=self.store.selected([a.id,b.id])
        self.assertEqual([n.folder_id for n in moved],[self.b,self.b])
        self.assertEqual(self.move(moved,self.b),0);self.assertEqual(self.store.selected([a.id,b.id]),moved)
        with self.assertRaises(ValueError):self.move([a,b],None)
        with self.assertRaises(ValueError):self.store.move_to_folder([a.id],self.a,expected=[moved[0]],expected_name="stale")
        self.assertEqual(self.move(moved,None),2)
        for old,n in zip((a,b),self.store.selected([a.id,b.id])):
            self.assertEqual(replace(n,modified=old.modified,folder_id=old.folder_id),old)
    def test_removal_verified_and_fault_safe(self):
        members=[self.note(folder_id=self.a,state=x) for x in ("active","archived","trashed")]
        keep=self.note(folder_id=self.b)
        saved=self.store.all();folders=self.store.folders
        with patch.object(self.store,"_recovery_point",side_effect=OSError("disk")),self.assertRaises(OSError):
            self.store.remove_folder(self.a,expected_name="Work",expected_members=members)
        self.assertEqual(self.store.all(),saved);self.assertEqual(self.store.folders,folders)
        with self.assertRaises(ValueError):self.store.remove_folder(self.a,expected_name="Work",expected_members=members[:-1])
        self.assertEqual(self.store.remove_folder(self.a,expected_name="Work",expected_members=members),3)
        _,snap,_=verify_bundle(self.store.last_safety_point)
        self.assertEqual(snap.folders,folders);self.assertEqual(set(n.id for n in snap),set(n.id for n in saved))
        self.assertEqual(self.store.get(keep.id),keep)
        for original in members:
            n=self.store.get(original.id);self.assertIsNone(n.folder_id)
            self.assertEqual(replace(n,folder_id=self.a,modified=original.modified),original)
        empty=self.store.create_folder("Empty")
        self.assertEqual(self.store.remove_folder(empty,expected_name="Empty",expected_members=[]),0)
        self.assertIn(empty,verify_bundle(self.store.last_safety_point)[1].folders)
    def test_inheritance_drafts_and_import_text(self):
        n=self.note(folder_id=self.a,body="[[Missing]]")
        dup=self.store.duplicate(n);self.assertEqual(dup.folder_id,self.a)
        source,target=self.store.bind_link(n,"missing",new_kind="text",title="Missing",color="yellow")
        self.assertEqual(target.folder_id,self.a)
        task=self.note("checklist",folder_id=self.a,items=[new_item("Task")])
        copy=self.store.copy_item_to_note(task.id,task.items[0]["id"],"Task")
        self.assertEqual(copy.folder_id,self.a)
        draft=replace(n,body="Updated")
        self.move([source],self.b)
        self.assertEqual(self.store.commit_draft(source,draft).folder_id,self.b)
        empty=self.store.create_folder("Temp")
        pending=replace(Note.new(),body="Keep me",folder_id=empty)
        j=DraftJournal(self.store.path.parent);j.write(None,pending)
        self.store.remove_folder(empty,expected_name="Temp",expected_members=[])
        base,record,*_=j.read()
        self.assertEqual(j.classify(self.store,base,record),"missing_folder")
        with self.assertRaises(ValueError):self.store.commit_draft(None,record)
        text=self.root/"Imported.txt";text.write_text("Hello")
        self.store.import_text([text],folder_id=self.b)
        self.assertEqual(self.store.query("folder","Imported",self.b)[0].body,"Hello")
    def test_documents_and_collision_remapping(self):
        n=self.note(folder_id=self.a,body="[[Target]]")
        m=self.note(folder_id=self.a,title="Target")
        n,_=self.store.bind_link(n,"target",m.id)
        doc=self.store.document();selected=self.store.document([n])
        self.assertEqual(len(doc["folders"]),2);self.assertEqual(selected["folders"],[{"id":self.a,"name":"Work","group_id":None,"icon":"folder"}])
        notes=Store.validate_document(doc)
        self.assertEqual(notes.folders,self.store.folders)
        for mutate in (lambda d:d["folders"].pop(next(i for i,f in enumerate(d["folders"]) if f["id"]==self.a)),
                       lambda d:d["folders"].append(deepcopy(d["folders"][0])),
                       lambda d:d["folders"].append({"id":str(uuid.uuid4()),"name":"WORK"}),
                       lambda d:d["notes"][0].pop("folder_id"),
                       lambda d:d["folders"][0].update(name="Unfiled")):
            broken=deepcopy(doc);mutate(broken)
            with self.assertRaises(ValueError):Store.validate_document(broken)
        self.store.rename_folder(self.a,"Changed","Work")
        other=self.store.create_folder("Work")
        self.store.import_notes(notes)
        summary=self.store.last_import_summary
        self.assertEqual((summary["folders_reused"],summary["folders_remapped"],summary["folders_renamed"]),(1,1,1))
        copies=[x for x in self.store.all() if x.id not in (n.id,m.id)]
        self.assertEqual(len(copies),2)
        self.assertEqual(len({x.folder_id for x in copies}),1)
        self.assertEqual(self.store.folders[copies[0].folder_id],"Work (imported 1)")
        self.assertEqual(next(x for x in copies if x.body).link_bindings["target"],next(x for x in copies if x.title=="Target").id)
        self.store.import_notes(notes,restore=True)
        self.assertEqual(self.store.folders,notes.folders);self.assertEqual(sorted(self.store.all(),key=lambda x:x.id),sorted(notes,key=lambda x:x.id))
        self.assertIn(other,verify_bundle(self.store.last_safety_point)[1].folders)
    def test_folder_only_backup_and_exact_recovery(self):
        repo=Repository(default_destination(self.store.path.parent),profile_id(self.store.path.parent))
        a=repo.run(self.store.path,moment=T)
        self.assertEqual(a.status,"created");self.assertEqual(a.latest["count"],0)
        self.store.rename_folder(self.a,"Project","Work")
        b=repo.run(self.store.path,moment=T+timedelta(days=1))
        self.assertEqual(b.status,"created");self.assertNotEqual(a.latest["fingerprint"],b.latest["fingerprint"])
        meta,notes,_=verify_bundle(b.path)
        self.assertEqual(notes.folders,self.store.folders)
        self.assertEqual(meta["fingerprint"],fingerprint(notes))
        out=self.root/"recovered";self.assertEqual(recover_notes(notes,out),0)
        r=Store(out/"notes.sqlite3")
        try:self.assertEqual(r.folders,notes.folders)
        finally:r.close()
    def test_historical_managed_verification_restore_and_protection(self):
        old=self.note(title="Before folders")
        row=asdict(old);row["calendar_repeat"]="none";row.pop("due_repeat");row.pop("folder_id");row.pop("important");row.pop("due_date");row.pop("my_day_date")
        doc=self.store.document();doc.update(schema=5,notes=[row]);doc.pop("folders");doc.pop("folder_groups")
        payload=encode(doc)
        repo=Repository(default_destination(self.store.path.parent),profile_id(self.store.path.parent))
        meta={"format":"mosayq-pad-recovery","version":1,"id":str(uuid.uuid4()),"profile":repo.owner,
            "origin":"automatic","created":doc["exported"],"app_version":"0.1.4","schema":5,"count":1,
            "length":len(payload),"sha256":digest(payload),"fingerprint":digest(encode({"schema":5,"palette":doc["palette"],"notes":[row]}))}
        point=repo.destination.path/bundle_name(meta);point.mkdir()
        (point/"manifest.json").write_bytes(encode(meta));(point/"notes.json").write_bytes(payload)
        e=repo.catalogue()[0];self.assertEqual(e.meta,meta);_,notes,_=repo.verify(e)
        self.assertEqual(notes,[old]);self.assertEqual(notes.folders,{})
        with self.assertRaises(ValueError):repo.delete(e)
        self.store.import_notes(notes,restore=True)
        self.assertEqual(self.store.all(),[old]);self.assertEqual(self.store.folders,{})
        self.assertTrue(point.exists())
        self.assertEqual(verify_bundle(self.store.last_safety_point)[1].folders,{self.a:"Work",self.b:"Home"})
    def test_schema7_dangling_sqlite_rejected(self):
        n=self.note(folder_id=self.a)
        self.store.db.execute("DELETE FROM folders WHERE id=?",(self.a,));self.store.db.commit()
        with self.assertRaises(ValueError):self.store.all()
        with self.assertRaises(ValueError):Store._verify(self.store.db)

class FolderGUI(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=W.QApplication.instance() or W.QApplication([])

    def setUp(self):
        self.tmp=TemporaryDirectory();self.root=Path(self.tmp.name);self.store=Store(self.root/"notes.sqlite3")
        self.a=self.store.create_folder("Projects");self.b=self.store.create_folder("Personal")
        self.settings=C.QSettings(str(self.root/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
        self.settings.setValue("open_existing_notes","reader");self.settings.setValue("backups/frequency","off")
        self.w=MainWindow(self.store,self.settings);self.w.show();self.app.processEvents()
    def tearDown(self):
        self.w.close();self.w.deleteLater();self.app.processEvents();self.store.close();self.tmp.cleanup()
    def test_create_focus_counts_filters_and_move(self):
        w=self.w;s=self.store
        self.assertEqual(w.view,"all")
        w.select_view("folder",self.a);w.create("text")
        self.assertEqual(w.current.folder_id,self.a)
        self.assertEqual(w.editor.body.hasFocus(),True)
        w.editor.body.setPlainText("First line\nBody");self.assertTrue(w.flush())
        n=s.get(w.current.id);self.assertEqual(n.display_title,"First line")
        w.select_view("folder",self.a)
        self.assertEqual(w.notes.count(),1)
        for mode in BROWSE_MODES:w.set_view_mode(mode);self.assertEqual(w.notes.count(),1)
        w.search.setText("missing");w.filter_changed()
        self.assertEqual(w.notes.count(),0)
        self.assertIn("Projects (1)",[w.nav.item(i).text() for i in range(w.nav.count())])
        w.search.clear();w.filter_changed();w.show_note(n,opening=False)
        def choose(dialog):
            combo=dialog.findChild(W.QComboBox);combo.setCurrentIndex(combo.findData(self.b));return 1
        with patch("mosayq_pad.app.execute",return_value=0):w.move_folder_dialog()
        self.assertEqual(s.get(n.id).folder_id,self.a)
        with patch("mosayq_pad.app.execute",side_effect=choose):w.move_folder_dialog()
        self.assertEqual(s.get(n.id).folder_id,self.b);self.assertEqual(w.notes.count(),0)
        self.assertIsNone(w.current)
        w.select_view("folder",self.b);self.assertEqual(w.notes.count(),1)
    def test_navigation_link_history_and_removed_folder(self):
        s=self.store;w=self.w
        a=s.save(replace(Note.new(),title="Source",body="[[Target]]",folder_id=self.a))
        b=s.save(replace(Note.new(),title="Target",folder_id=self.b))
        w.select_view("folder",self.a);w.show_note(a,opening=False);w.search.setText("source");w.filter_changed()
        w.follow_link("target");self.assertEqual((w.view,w.tag,w.current.id),("folder",self.b,b.id))
        w.navigate_history(False);self.assertEqual((w.view,w.tag,w.current.id,w.search.text()),("folder",self.a,a.id,"source"))
        w.navigate_history(True)
        src=s.get(a.id);s.remove_folder(self.a,expected_name="Projects",expected_members=[src])
        w.navigate_history(False)
        self.assertEqual((w.view,w.current.id),("all",a.id));self.assertIn(a.id,w.selected_ids)
    def test_management_cancel_rename_remove(self):
        w=self.w;s=self.store
        with patch.object(W.QInputDialog,"getText",return_value=("Empty",False)):w.new_folder()
        self.assertEqual(len(s.folders),2)
        with patch.object(W.QInputDialog,"getText",return_value=("Empty",True)):w.new_folder()
        f=w.tag;self.assertEqual(s.folders[f],"Empty");self.assertEqual(w.view,"folder")
        with patch.object(W.QInputDialog,"getText",return_value=("Renamed",True)):w.rename_folder()
        self.assertEqual(w.view_title.text(),"Renamed")
        with patch("mosayq_pad.app.confirm",return_value=False):w.remove_folder()
        self.assertIn(f,s.folders)
        with patch("mosayq_pad.app.confirm",return_value=True):w.remove_folder()
        self.assertNotIn(f,s.folders);self.assertEqual(w.view,"all")

    def test_multiple_move_and_both_layouts(self):
        w=self.w;s=self.store
        records=[s.save(replace(Note.new(),body=f"Entry {i}",folder_id=self.a)) for i in range(3)]
        w.select_view("folder",self.a)
        for layout in ("side-by-side","stacked"):
            w.set_layout(layout);self.assertEqual(w.notes.count(),3)
        w.notes.selectAll();self.app.processEvents()
        self.assertEqual(w.selected_ids,{n.id for n in records})
        self.assertTrue(w.note_actions["move_folder"].isEnabled())
        def choose(dialog):
            combo=dialog.findChild(W.QComboBox);combo.setCurrentIndex(combo.findData(None));return 1
        with patch("mosayq_pad.app.execute",side_effect=choose):w.move_folder_dialog()
        self.assertEqual(w.notes.count(),0);self.assertFalse(w.selected_ids)
        w.select_view("unfiled");self.assertEqual(w.notes.count(),3)
        s.batch([n.id for n in records],"trash");w.select_view("trash")
        w.notes.selectAll();self.app.processEvents()
        self.assertFalse(w.note_actions["move_folder"].isEnabled())

    def test_recovery_missing_folder_requires_explicit_choice(self):
        w=self.w;s=self.store
        draft=replace(Note.new(),body="Interrupted",folder_id=self.a)
        w.journal.write(None,draft)
        s.remove_folder(self.a,expected_name="Projects",expected_members=[])
        def choose(box):
            next(b for b in box.buttons() if b.text()=="Resume in Unfiled").click()
        with patch("mosayq_pad.app.execute",side_effect=choose):w.recover_draft()
        self.assertTrue(w.editing);self.assertIsNone(w.editor.note.folder_id)
        self.assertEqual(s.all(),[])
        self.assertTrue(w.flush());self.assertIsNone(s.get(draft.id).folder_id)
        self.assertFalse(w.journal.path.exists())

    def test_failed_save_blocks_folder_switch_and_management(self):
        w=self.w;s=self.store
        w.select_view("folder",self.a);w.create("text");w.editor.body.setPlainText("Unsaved")
        with patch.object(s,"commit_draft",side_effect=OSError("disk")),patch.object(w,"error"):
            w.select_view("folder",self.b)
            self.assertEqual((w.view,w.tag),("folder",self.a))
            with patch.object(W.QInputDialog,"getText",side_effect=AssertionError("Must not prompt")):w.new_folder()
        self.assertTrue(w.dirty);self.assertTrue(w.flush())
        self.assertEqual(s.get(w.current.id).folder_id,self.a)
