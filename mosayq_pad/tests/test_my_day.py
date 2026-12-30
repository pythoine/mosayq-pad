"""Independent My Day metadata, native appearance and schema-9 contracts."""
from copy import deepcopy
from dataclasses import asdict,replace
from datetime import datetime,timezone,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json,uuid
from mosayq_pad.storage import Store,Note,BackupNotes,new_item,validate_my_day,SCHEMA
from mosayq_pad.backups import Repository,default_destination,profile_id,verify_bundle,encode,digest,bundle_name,recover_notes
from mosayq_pad.drafts import DraftJournal
from mosayq_pad.app import MainWindow,BROWSE_MODES,link_ink,find_format,ROLE
from mosayq_pad.qt import QtWidgets as W,QtGui as G,QtCore as C,enum
from native_palette_probe import platform_palette
DAY="2026-12-28"
NEXT="2026-12-29"
T=datetime(2026,12,28,12,tzinfo=timezone.utc)

class MyDayStore(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.root=Path(self.tmp.name)
        self.s=Store(self.root/"profile"/"notes.sqlite3")
    def tearDown(self):self.s.close();self.tmp.cleanup()
    def note(self,**kw):return self.s.save(replace(Note.new("checklist" if "items" in kw else "text"),**kw))
    def change(self,add,*notes,day=DAY):
        with patch("mosayq_pad.storage.local_day",return_value=day):
            return self.s.set_planning([n.id for n in notes],"my_day_date",day if add else None,expected=notes,day=day)
    def ids(self,view="my_day",day=DAY,**kw):return {n.id for n in self.s.query(view,day=day,**kw)}
    def test_validation_and_defaults(self):
        self.assertEqual(SCHEMA,11)
        n=self.note();self.assertIsNone(n.my_day_date)
        for v in ("0001-01-01","9999-12-31","2028-02-29",None):self.assertEqual(validate_my_day(v),v)
        for v in ("2027-02-29","2026-1-01","2026-12-28T00:00:00","0000-01-01","",1,True,[],{}):
            with self.assertRaises(ValueError):validate_my_day(v)
        doc=self.s.document()
        for mutate in (lambda d:d["notes"][0].pop("my_day_date"),lambda d:d["notes"][0].update(my_day_date=1),
                       lambda d:d["notes"][0].update(my_day_date="2026-02-29"),lambda d:d.update(schema=8)):
            bad=deepcopy(doc);mutate(bad)
            with self.assertRaises(ValueError):Store.validate_document(bad)
        old=deepcopy(doc);old["schema"]=8;old.pop("folder_groups");old["folders"]=[{"id":f["id"],"name":f["name"]} for f in old["folders"]];old["notes"][0].pop("due_repeat");old["notes"][0]["calendar_repeat"]="none";old["notes"][0].pop("my_day_date")
        self.assertEqual(Store.validate_document(old),[n])
        with patch("mosayq_pad.storage.local_day",return_value=DAY):
            for value,day in ((DAY,None),(NEXT,DAY),(None,None)):
                with self.assertRaises(ValueError):self.s.set_planning([n.id],"my_day_date",value,day=day,expected=[n])
    def test_membership_counts_filter_and_clock_correction(self):
        a=self.note(title="Meeting",color="yellow",my_day_date=DAY)
        b=self.note(title="Meeting",color="blue",my_day_date=DAY,items=[new_item("Checked",True)])
        c=self.note(title="Future",my_day_date=NEXT)
        d=self.note(title="Due",due_date=DAY,important=True,pinned=True)
        for state in ("archived","trashed"):self.note(state=state,my_day_date=DAY)
        self.note(completed=True,completed_at=Note.new().created,my_day_date=DAY)
        before=self.s.all()
        self.assertEqual(self.ids(),{a.id,b.id});self.assertEqual(self.ids(day=NEXT),{c.id})
        self.assertEqual(self.ids(search="meeting",color="blue"),{b.id})
        self.assertEqual(self.ids("due_today"),{d.id});self.assertEqual(self.ids("important"),{d.id})
        self.assertEqual(self.ids(day=DAY),{a.id,b.id});self.assertEqual(self.s.all(),before)
    def test_independence_and_noop_expired_remove(self):
        f=self.s.create_folder("Work")
        n=self.note(folder_id=f,body="Original",pinned=True,important=True,calendar_date=NEXT,
                    calendar_repeat="weekly",due_date=NEXT,reminder="2026-12-30T10:00:00+00:00")
        self.assertEqual(self.change(True,n),1)
        current=self.s.get(n.id)
        self.assertEqual(replace(current,modified=n.modified,my_day_date=None),n)
        self.assertEqual(self.change(True,current),0);self.assertEqual(self.s.get(n.id),current)
        self.assertEqual(self.change(False,current,day=NEXT),0);self.assertEqual(self.s.get(n.id),current)
        self.assertEqual(self.change(True,current,day=NEXT),1)
        x=self.s.get(n.id);self.assertEqual(x.my_day_date,NEXT)
        self.assertEqual(self.change(False,x,day=NEXT),1)
        self.assertIsNone(self.s.get(n.id).my_day_date)
    def test_stale_and_atomic_failure(self):
        a=self.note();b=self.note();c=self.note(completed=True,completed_at=Note.new().created)
        before=self.s.all()
        with self.assertRaises(ValueError):self.change(True,a,c)
        self.assertEqual(self.s.all(),before)
        original=self.s._put
        def fail(n):original(n);raise OSError("injected")
        with patch.object(self.s,"_put",side_effect=fail),self.assertRaises(OSError):self.change(True,a,b)
        self.assertEqual(self.s.all(),before)
        with patch("mosayq_pad.storage.local_day",side_effect=[DAY,NEXT]),self.assertRaises(ValueError):
            self.s.set_planning([a.id,b.id],"my_day_date",DAY,expected=[a,b],day=DAY)
        self.assertEqual(self.s.all(),before)
        self.change(True,a)
        with self.assertRaises(ValueError):self.change(False,a,b)
        self.assertEqual(self.s.get(a.id).my_day_date,DAY)
        self.s.batch([b.id],"complete")
        with self.assertRaises(ValueError):self.change(True,b)
    def test_lifecycle_and_inheritance(self):
        n=self.note(body="[[Target]]",my_day_date=DAY,important=True,due_date=NEXT)
        for action,visible in (("complete",False),("uncomplete",True),("archive",False),("unarchive",True),("trash",False),("restore",True)):
            self.s.batch([n.id],action)
            self.assertEqual(n.id in self.ids(),visible)
            self.assertEqual(self.s.get(n.id).my_day_date,DAY)
        n=self.s.get(n.id);dup=self.s.duplicate(n)
        self.assertIsNone(dup.my_day_date);self.assertTrue(dup.important);self.assertEqual(dup.due_date,NEXT)
        _,target=self.s.bind_link(n,"target",new_kind="text",title="Target",color="yellow")
        self.assertIsNone(target.my_day_date)
        task=self.note(items=[new_item("Task",True)],my_day_date=DAY)
        self.assertIn(task.id,self.ids())
        self.assertIsNone(self.s.copy_item_to_note(task.id,task.items[0]["id"],"Task").my_day_date)
        path=self.root/"text.txt";path.write_text("text")
        self.s.import_text([path]);self.assertTrue(any(n.body=="text" and n.my_day_date is None for n in self.s.all()))
    def test_draft_merge_and_creation_identity(self):
        n=self.note(body="Initial")
        j=DraftJournal(self.s.path.parent);j.write(n,replace(n,body="Edited"))
        old=json.loads(j.path.read_text());old["schema"]=8
        for key in ("baseline","draft"):old[key]["calendar_repeat"]="none";old[key].pop("my_day_date");old[key].pop("due_repeat")
        j.path.write_text(json.dumps(old))
        self.change(True,n)
        base,draft,*_=j.read()
        self.assertEqual(j.classify(self.s,base,draft),"resume")
        merged=self.s.commit_draft(base,draft)
        self.assertEqual((merged.body,merged.my_day_date),("Edited",DAY))
        self.assertEqual(j.classify(self.s,None,replace(merged,my_day_date=None)),"conflict")
        new=replace(Note.new(),body="New",my_day_date=DAY)
        j.write(None,new);_,uncommitted,*_=j.read()
        self.assertEqual(uncommitted.my_day_date,DAY)
        self.assertEqual(self.s.commit_draft(None,uncommitted).my_day_date,DAY)
    def test_historical_schema8_point(self):
        f=self.s.create_folder("Empty")
        n=self.note(due_date=NEXT,important=True)
        row=asdict(n);row["calendar_repeat"]="none";row.pop("my_day_date");row.pop("due_repeat")
        doc=self.s.document();doc.update(schema=8,notes=[row]);doc.pop("folder_groups");doc["folders"]=[{"id":f["id"],"name":f["name"]} for f in doc["folders"]]
        payload=encode(doc);repo=Repository(default_destination(self.s.path.parent),profile_id(self.s.path.parent))
        meta={"format":"mosayq-pad-recovery","version":1,"id":str(uuid.uuid4()),"profile":repo.owner,
              "origin":"automatic","created":doc["exported"],"app_version":"0.1.6","schema":8,"count":1,
              "length":len(payload),"sha256":digest(payload),"fingerprint":digest(encode({"schema":8,"palette":doc["palette"],"folders":doc["folders"],"notes":[row]}))}
        point=repo.destination.path/bundle_name(meta);point.mkdir()
        (point/"manifest.json").write_bytes(encode(meta));(point/"notes.json").write_bytes(payload)
        entry=repo.catalogue()[0];self.assertEqual(entry.meta,meta)
        _,restored,_=repo.verify(entry);self.assertEqual(restored,[n]);self.assertEqual(restored.folders,{f:"Empty"})
        self.change(True,n);self.s.import_notes(restored,restore=True)
        self.assertEqual(self.s.all(),[n]);self.assertTrue(point.exists())
        with self.assertRaises(ValueError):repo.delete(entry)
    def test_metadata_only_backup_and_portable_roundtrip(self):
        f=self.s.create_folder("Work");n=self.note(folder_id=f)
        repo=Repository(default_destination(self.s.path.parent),profile_id(self.s.path.parent))
        a=repo.run(self.s.path,moment=T)
        self.change(True,n)
        b=repo.run(self.s.path,moment=T+timedelta(days=1))
        self.assertEqual([a.status,b.status],["created","created"])
        self.assertNotEqual(a.latest["fingerprint"],b.latest["fingerprint"])
        orig=self.s.get(n.id)
        # Day comparison alone is read-only and does not change fingerprints.
        self.assertEqual(self.ids(day=NEXT),set())
        c=repo.run(self.s.path,moment=T+timedelta(days=2));self.assertNotEqual(c.status,"created")
        _,notes,_=verify_bundle(b.path);self.assertEqual(notes,[orig])
        p=self.root/"recovered";self.assertEqual(recover_notes(notes,p),1)
        r=Store(p/"notes.sqlite3")
        try:self.assertEqual(r.all(),[orig]);self.assertEqual(r.folders,self.s.folders)
        finally:r.close()
        doc=self.s.document([orig]);self.s.import_notes(Store.validate_document(doc))
        self.assertEqual(len(self.s.all()),2);self.assertTrue(all(n.my_day_date==DAY for n in self.s.all()))

class MyDayGUI(TestCase):
    @classmethod
    def setUpClass(cls):cls.app=W.QApplication.instance() or W.QApplication([])
    def setUp(self):
        self.tmp=TemporaryDirectory();self.root=Path(self.tmp.name);self.s=Store(self.root/"notes.sqlite3")
        self.pref=C.QSettings(str(self.root/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
        self.pref.setValue("backups/frequency","off");self.pref.setValue("open_existing_notes","reader")
        self.clock=patch("mosayq_pad.app.local_day",return_value=DAY);self.clock.start()
        self.storeclock=patch("mosayq_pad.storage.local_day",return_value=DAY);self.storeclock.start()
        self.w=MainWindow(self.s,self.pref);self.w.show();self.app.processEvents()
    def tearDown(self):
        self.w.close();self.w.deleteLater();self.app.processEvents();self.s.close();self.tmp.cleanup()
        self.clock.stop();self.storeclock.stop()
    def test_actions_reader_and_batch(self):
        w=self.w;notes=[self.s.save(replace(Note.new(),body=str(i))) for i in range(3)]
        w.select_view("all");w.show_note(notes[0],opening=False)
        self.assertEqual(w.note_actions["my_day"].text(),"Add to My Day")
        w.editor.my_day_button.click()
        self.assertEqual(self.s.get(notes[0].id).my_day_date,DAY)
        self.assertEqual(w.note_actions["my_day"].text(),"Remove from My Day")
        w.notes.selectAll();self.app.processEvents()
        self.assertTrue(w.batch_actions["add_my_day"].isEnabled())
        self.assertTrue(w.set_my_day(True));w.select_view("my_day")
        for layout in ("side-by-side","stacked"):
            w.set_layout(layout)
            for mode in BROWSE_MODES:w.set_view_mode(mode);self.assertEqual(w.notes.count(),3)
        w.search.setText("0");w.filter_changed();self.assertEqual(w.notes.count(),1)
        self.assertIn("My Day (3)",[w.nav.item(i).text() for i in range(w.nav.count())])
        w.search.clear();w.filter_changed();w.notes.selectAll();self.app.processEvents()
        self.assertTrue(w.set_my_day(False));self.assertEqual(w.notes.count(),0)
    def test_creation_blank_and_rollover(self):
        w=self.w;w.select_view("my_day");w.create("text")
        self.assertEqual(w.view,"my_day");self.assertTrue(w.editor.body.hasFocus())
        self.assertEqual(w.current.my_day_date,DAY);self.assertIsNone(w.current.due_date)
        self.assertTrue(w.flush());self.assertEqual(self.s.all(),[])
        w.select_view("my_day");w.create("checklist")
        w.editor.item_input.setText("Item");w.pending_item()
        self.assertTrue(w.flush());self.assertEqual(w.notes.count(),1)
        saved=self.s.all()[0];self.assertEqual(saved.my_day_date,DAY)
        self.assertIsNone(saved.folder_id);self.assertIsNone(saved.calendar_date);self.assertFalse(saved.important)
        w.create("text");w.editor.body.setPlainText("New draft")
        with patch("mosayq_pad.app.local_day",return_value=NEXT),patch("mosayq_pad.storage.local_day",return_value=NEXT):
            w.check_planning_day(day=NEXT);self.assertEqual(w.notes.count(),0)
            self.assertEqual(w.editor.body.toPlainText(),"New draft");self.assertTrue(w.editor.outside.isVisible())
            self.assertTrue(w.flush());self.assertEqual(self.s.get(w.current.id).my_day_date,DAY)
        w.select_view("all");w.create("text");self.assertIsNone(w.current.my_day_date)
    def test_rollover_and_history(self):
        w=self.w;a=self.s.save(replace(Note.new(),body="[[Target]]",my_day_date=DAY))
        b=self.s.save(replace(Note.new(),title="Target"))
        w.select_view("my_day");w.show_note(a,opening=False);w.follow_link("target");self.assertEqual(w.current.id,b.id)
        with patch("mosayq_pad.app.local_day",return_value=NEXT),patch("mosayq_pad.storage.local_day",return_value=NEXT):
            w.planning_activation(enum(C.Qt,"ApplicationState","ApplicationActive"));w.navigate_history(False)
            self.assertEqual((w.view,w.current.id),("all",a.id))
        w.select_view("my_day");w.show_note(self.s.get(a.id),opening=False);w.begin_edit()
        w.editor.body.setPlainText("Dirty");before=self.s.get(a.id)
        with patch.object(w.backups,"changed") as backup:
            w.check_planning_day(day=NEXT);backup.assert_not_called()
        self.assertEqual(w.editor.body.toPlainText(),"Dirty");self.assertEqual(self.s.get(a.id),before)
    def test_stale_and_save_gate(self):
        w=self.w;w.create("text");w.editor.body.setPlainText("Pending")
        with patch.object(self.s,"commit_draft",side_effect=OSError("disk")),patch.object(w,"error"):
            self.assertFalse(w.set_my_day(True))
        self.assertTrue(w.dirty);self.assertEqual(self.s.all(),[])
        self.assertTrue(w.flush());n=self.s.get(w.current.id)
        with patch("mosayq_pad.app.local_day",return_value=NEXT),patch.object(w,"error"):
            self.assertFalse(w.set_my_day(True))
        self.assertEqual(self.s.get(n.id),n)
    def test_native_palette_and_find_without_state_changes(self):
        w=self.w;n=self.s.save(replace(Note.new(),body="[[link]] one one",color="orange"))
        w.select_view("all");w.show_note(n,opening=False);w.begin_edit()
        w.editor.body.setPlainText("[[link]] one one pending")
        w.editor.open_find();w.editor.find_input.setText("one");w.editor.find_next(1)
        w.stop_save_timers()
        e=w.editor;focus=self.app.focusWidget();cursor=e.body.textCursor().position()
        hit=e.find_index;before=self.s.get(n.id);colors=self.s.palette
        with patch.object(w.backups,"changed") as backup:
            for mode in ("Dark","Light","System"):
                with platform_palette(self.app,mode) as pal:
                    self.assertEqual(w.palette(),pal);self.assertEqual(e.find_index,hit)
                    for sel in e.find_selections:
                        self.assertEqual(sel.format.background().color(),pal.color(enum(G.QPalette,"ColorRole","Highlight")))
                    self.assertEqual(e.find_selections[1].format.underlineStyle(),enum(G.QTextCharFormat,"UnderlineStyle","WaveUnderline"))
                    self.assertEqual(e.body.textCursor().position(),cursor);self.assertIs(self.app.focusWidget(),focus)
                    self.assertFalse(w.grab().isNull())
            backup.assert_not_called()
        self.assertEqual(self.s.palette,colors);self.assertEqual(self.s.get(n.id),before);self.assertTrue(w.dirty)
    def test_native_style_switch_and_high_contrast(self):
        w=self.w;n=self.s.save(replace(Note.new("checklist"),items=[new_item("one [[link]]"),new_item("one",True)],color="yellow"))
        w.select_view("all");w.show_note(n,opening=False)
        w.editor.open_find();w.editor.find_input.setText("one")
        original=G.QPalette(self.app.palette());style=self.app.style().objectName()
        other=next((k for k in W.QStyleFactory.keys() if k.lower()!=style.lower()),None)
        # Exercise a real Qt style-switch event, if the test platform offers one.
        try:
            if other:
                self.app.setStyle(other);self.app.processEvents()
                self.assertEqual(self.app.style().objectName().lower(),other.lower())
                self.assertFalse(w.grab().isNull())
            high=G.QPalette(self.app.palette())
            for role,value in (("Base","#000000"),("Text","#ffffff"),("Link","#000000"),("Highlight","#ffffff"),("HighlightedText","#000000")):
                high.setColor(enum(G.QPalette,"ColorRole",role),G.QColor(value))
            self.app.setPalette(high);self.app.processEvents()
            self.assertEqual(link_ink(high),high.color(enum(G.QPalette,"ColorRole","Text")))
            self.assertEqual(find_format(G.QTextCharFormat(),high,True).foreground().color(),high.color(enum(G.QPalette,"ColorRole","HighlightedText")))
            self.assertEqual(self.app.palette(),high)
            self.assertFalse(w.grab().isNull());self.assertEqual(self.s.get(n.id),n)
            self.assertEqual(w.editor.find_index,0);self.assertEqual(len(w.editor.find_hits),3)
        finally:
            if other:self.app.setStyle(style)
            self.app.setPalette(original);self.app.processEvents()
    def test_completion_gates_single_and_mixed_selection(self):
        w=self.w;n=self.s.save(replace(Note.new(),body="Pending",my_day_date=DAY))
        done=self.s.save(replace(Note.new(),body="Done",completed=True,completed_at=Note.new().created))
        w.select_view("all");w.show_note(n,opening=False);w.begin_edit()
        w.toggle_complete()
        self.assertFalse(w.note_actions["my_day"].isEnabled())
        self.assertTrue(w.flush())
        w.select_view("all");w.notes.selectAll();self.app.processEvents()
        self.assertFalse(w.batch_actions["add_my_day"].isEnabled());self.assertFalse(w.batch_actions["remove_my_day"].isEnabled())
        before=self.s.all()
        with patch.object(w,"error"):self.assertFalse(w.set_my_day(True))
        self.assertEqual(self.s.all(),before)
    def test_retire_legacy_theme_settings_and_native_controls(self):
        self.w.close();self.w.deleteLater();self.app.processEvents()
        style=self.app.style().objectName();pal=G.QPalette(self.app.palette())
        for value in ("Dark","Light","System","nonsense"):
            self.pref.setValue("theme",value);self.pref.setValue("open_existing_notes","reader")
            with patch.object(self.app,"setStyle",side_effect=AssertionError("App style override")),patch.object(self.app,"setPalette",side_effect=AssertionError("App palette override")):
                self.w=MainWindow(self.s,self.pref);self.w.show();self.app.processEvents()
                self.assertFalse(self.pref.contains("theme"));self.assertEqual(self.pref.value("open_existing_notes"),"reader")
                self.assertEqual(self.app.style().objectName(),style);self.assertEqual(self.app.palette(),pal)
                self.assertFalse(hasattr(self.w,"theme_actions"))
                self.assertFalse(any(a.text()=="Theme" for a in self.w.findChildren(G.QAction if hasattr(G,"QAction") else W.QAction)))
                def inspect(dialog):
                    self.assertFalse(any(c.accessibleName()=="Theme" for c in dialog.findChildren(W.QComboBox)))
                    return 0
                with patch("mosayq_pad.app.execute",side_effect=inspect):self.w.settings_dialog()
            if value!="nonsense":self.w.close();self.w.deleteLater();self.app.processEvents()
