"""Schema-3, internal references, catalogue and desktop navigation acceptance."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import json
import sqlite3
import tempfile
import unittest
import uuid
from dataclasses import asdict,replace
from pathlib import Path
from unittest.mock import patch
from mosayq_pad.storage import Note,Store,COLORS,SCHEMA,APP_ID,BACKUP_FORMAT,new_item
from mosayq_pad.knowledge import links,note_links,normalized,palette_document,history_values
from mosayq_pad.drafts import DraftJournal

def identifier():return str(uuid.uuid4())

def legacy_v2(note):
    result=asdict(note);result.pop("due_repeat");result.pop("folder_id");result.pop("important");result.pop("due_date");result.pop("my_day_date");result.pop("link_bindings");result.pop("calendar_date"); [result.pop(k) for k in ("calendar_repeat","reminder_rule","reminder_snoozed_until","reminder_generation")];return result

def schema2(path,notes):
    db=sqlite3.connect(path)
    with db:
        db.execute("CREATE TABLE notes (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        db.execute("PRAGMA user_version=2");db.execute(f"PRAGMA application_id={APP_ID}")
        db.executemany("INSERT INTO notes VALUES (?,?)",[(n.id,json.dumps(legacy_v2(n),ensure_ascii=False)) for n in notes])
    db.close()

class KnowledgeStore(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.store=Store(self.root/"notes.sqlite3")
    def tearDown(self):
        self.store.close();self.temp.cleanup()
    def note(self,title="",body="",**kw):return self.store.save(replace(Note.new(),title=title,body=body,**kw))
    def test_parser_unicode_and_literal_edge_cases(self):
        text="[[ Café ]] [[CAFE\u0301]] [[bad [[nested]]]] \\[[escaped]] [[ ]] [[broken\nline]] [[ok]] [[unfinished"
        values=list(links(text))
        self.assertEqual([v[3] for v in values],["café","café","ok"])
        self.assertEqual(len(list(links("[[a]][[b]]"))),2)
        self.assertEqual([v[3] for v in links("[[unfinished\n[[valid]]")],["valid"])
        self.assertEqual(note_links(replace(Note.new("checklist"),items=[new_item("line\n[[A]]"),new_item("[[a]]")])) ,{"a":"A"})
    def test_resolution_id_rename_archive_trash_restore_delete(self):
        a=self.note("Source","[[Café]]")
        b=self.note("CAFE\u0301")
        self.assertEqual(self.store.link_state(a,"café"),("unique",[b]))
        before=a.modified;a,target=self.store.bind_link(a,"café",b.id)
        self.assertEqual(a.modified,before);self.assertEqual(target,b)
        b=self.store.save(replace(b,title="Renamed",state="archived"))
        self.note("Café")
        self.assertEqual(self.store.link_state(a,"café"),("bound",[b]))
        self.store.batch([b.id],"trash");self.assertEqual(self.store.link_state(a,"café")[0],"unavailable")
        self.store.batch([b.id],"restore");self.assertEqual(self.store.link_state(a,"café")[0],"bound")
        self.store.batch([b.id],"trash");self.store.delete(b.id)
        self.assertEqual(self.store.link_state(a,"café")[0],"unavailable")
        self.assertEqual(self.store.get(a.id).link_bindings["café"],b.id)
    def test_duplicate_matches_and_new_atomic(self):
        a=self.note("Source","[[Target]]")
        b=self.note("Target");c=self.note("target",state="archived")
        state,matches=self.store.link_state(a,"target");self.assertEqual(state,"ambiguous")
        self.assertEqual({n.id for n in matches},{b.id,c.id})
        old=self.store.all();original=self.store._put
        def fail(n):
            if n.id==a.id:raise OSError("injected")
            original(n)
        with patch.object(self.store,"_put",side_effect=fail),self.assertRaises(OSError):
            self.store.bind_link(a,"target",new_kind="checklist",title="Target")
        self.assertEqual(self.store.all(),old)
        bound,target=self.store.bind_link(a,"target",new_kind="checklist",title="Target")
        self.assertEqual(bound.link_bindings["target"],target.id);self.assertEqual(target.kind,"checklist")
    def test_revalidate_candidate_set_and_source(self):
        a=self.note("s","[[x]]");b=self.note("x")
        self.note("X")
        with self.assertRaises(ValueError):
            self.store.bind_link(a,"x",b.id,expected=("unique",(b.id,),(b.id,)))
        changed=self.store.save(replace(a,body="removed"))
        with self.assertRaises(ValueError):self.store.bind_link(a,"x",b.id)
        self.assertEqual(self.store.get(a.id),changed)
    def test_commit_reconciles_and_never_overwrites_independent_binding(self):
        n=self.note("a","[[b]] and [[B]]");b=self.note("b")
        bound,_=self.store.bind_link(n,"b",b.id)
        changed=self.store.commit_draft(n,replace(n,body="short [[B]]"))
        self.assertEqual(changed.link_bindings,bound.link_bindings)
        removed=self.store.commit_draft(changed,replace(changed,body="none"))
        self.assertEqual(removed.link_bindings,{})
        restored=self.store.commit_draft(removed,replace(removed,body="[[b]]"))
        self.assertEqual(restored.link_bindings,{})
    def test_duplicate_self_and_copy_item_associations(self):
        n=self.note("Self","[[Self]]")
        n,_=self.store.bind_link(n,"self",n.id)
        copy=self.store.duplicate(n);self.assertEqual(copy.link_bindings,{"self":copy.id})
        check=self.store.save(replace(Note.new("checklist"),title="c",items=[new_item("[[Self]]"),new_item("[[Other]]")]))
        check,_=self.store.bind_link(check,"self",n.id)
        other=self.note("Other");check,_=self.store.bind_link(check,"other",other.id)
        copied=self.store.copy_item_to_note(check.id,check.items[0]["id"],"copy item")
        self.assertEqual(copied.link_bindings,{"self":n.id})
    def test_palette_recolour_rename_reorder_delete_all_states(self):
        self.assertEqual(self.store.palette,COLORS)
        k=identifier();palette={**COLORS,k:("Work","#112233")}
        self.store.update_palette(COLORS,palette,{})
        notes=[self.note(s,color=k,state=s) for s in ("active","archived","trashed")]
        edited={k:("Renamed","#443322"),**COLORS}
        self.store.update_palette(palette,edited,{})
        self.assertEqual(self.store.color_counts(self.store.all())[k],3)
        self.assertEqual(self.store.get(notes[0].id),notes[0])
        self.store.update_palette(edited,COLORS,{k:"blue"})
        for n in notes:
            self.assertEqual(self.store.get(n.id),replace(n,color="blue"))
        self.assertEqual(self.store.palette,COLORS)
    def test_palette_validation_atomic_replacement(self):
        a=self.note("a",color="red");b=self.note("b",color="red",state="trashed")
        desired={k:v for k,v in COLORS.items() if k!="red"}
        with self.assertRaises(ValueError):self.store.update_palette(COLORS,desired,{})
        old=self.store.all()
        with patch.object(self.store,"_put",side_effect=OSError("write failure")),self.assertRaises(OSError):
            self.store.update_palette(COLORS,desired,{"red":"blue"})
        self.assertEqual(old,self.store.all());self.assertEqual(self.store.palette,COLORS)
        for bad in ({k:v for k,v in COLORS.items() if k!="neutral"},
                    {**COLORS,identifier():("NEUTRAL","#112233")},
                    {**COLORS,identifier():("bad","blue")}):
            with self.assertRaises(ValueError):self.store.update_palette(COLORS,bad,{})
    def test_backup_restore_selected_and_import_id_remap(self):
        a=self.note("a","[[b]]");b=self.note("b")
        bound,_=self.store.bind_link(a,"b",b.id)
        k=identifier();palette={**COLORS,k:("Custom","#c0ffee")}
        self.store.update_palette(COLORS,palette,{})
        bound=self.store.save(replace(bound,color=k))
        full=self.store.document();selected=self.store.document([bound])
        self.assertEqual(len(selected["notes"]),1)
        self.assertEqual(Store.validate_document(selected)[0].link_bindings,{"b":b.id})
        incoming=Store.validate_document(full);self.store.import_notes(incoming)
        added=[n for n in self.store.all() if n.id not in {a.id,b.id}]
        new_source=next(n for n in added if n.title=="a");new_target=next(n for n in added if n.title=="b")
        self.assertEqual(new_source.link_bindings,{"b":new_target.id})
        self.assertEqual(self.store.get(a.id),bound)
        self.store.import_notes(incoming,restore=True)
        self.assertEqual({n.id for n in self.store.all()},{a.id,b.id});self.assertEqual(self.store.palette,palette)
    def test_import_palette_conflict_without_altering_existing(self):
        k=identifier();one={**COLORS,k:("Group","#112233")}
        self.store.update_palette(COLORS,one,{})
        a=self.note("original",color=k)
        second={**COLORS,k:("Group","#998877")}
        from mosayq_pad.storage import BackupNotes
        incoming=replace(Note.new(),title="import",color=k)
        self.store.import_notes(BackupNotes([incoming],second))
        n=next(n for n in self.store.all() if n.title=="import")
        self.assertNotEqual(n.color,k);self.assertEqual(self.store.palette[n.color][1],"#998877")
        self.assertEqual(self.store.get(a.id),a);self.assertEqual(self.store.palette[k],one[k])
    def test_legacy_v2_snapshot_and_backup(self):
        n=replace(Note.new("checklist"),title="Legacy",items=[new_item("[[Target]]",True)],color="red")
        path=self.root/"legacy.db";schema2(path,[n])
        migrated=Store(path)
        try:
            self.assertEqual(migrated.get(n.id),n);self.assertEqual(migrated.palette,COLORS)
            self.assertEqual(migrated.db.execute("PRAGMA user_version").fetchone()[0],SCHEMA)
            self.assertEqual(migrated.migration_snapshot.stat().st_mode&0o777,0o600)
            db=sqlite3.connect(migrated.migration_snapshot)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],2)
            self.assertEqual(json.loads(db.execute("SELECT payload FROM notes").fetchone()[0]),legacy_v2(n));db.close()
            doc={"format":BACKUP_FORMAT,"schema":2,"notes":[legacy_v2(n)]}
            self.assertEqual(Store.validate_document(doc),[n])
        finally:migrated.close()
    def test_v2_migration_failure_retains_old_schema(self):
        n=replace(Note.new(),title="Legacy");path=self.root/"fault.db";schema2(path,[n])
        with patch.object(Store,"_put",side_effect=OSError("injected")),self.assertRaises(OSError):Store(path)
        db=sqlite3.connect(path)
        self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],2)
        self.assertEqual(db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(),[("notes",)])
        db.close()
    def test_legacy_journal_and_removed_colour(self):
        n=self.note("old",color="red");draft=replace(n,title="edited")
        journal=DraftJournal(self.root)
        journal.path.write_text(json.dumps({"schema":2,"baseline":legacy_v2(n),"draft":legacy_v2(draft),"pending":"","raw_tags":None}))
        a,b,p,_=journal.read();self.assertEqual((a,b),(n,draft))
        self.assertEqual(journal.classify(self.store,a,b,p),"resume")
        desired={k:v for k,v in COLORS.items() if k!="red"}
        self.store.update_palette(COLORS,desired,{"red":"blue"})
        self.assertEqual(journal.classify(self.store,a,b,p),"conflict")
    def test_backup_invalid_bindings_and_palette(self):
        n=self.note("s","[[a]]")
        doc=self.store.document();doc["notes"][0]["link_bindings"]={"absent":"target"}
        with self.assertRaises(ValueError):Store.validate_document(doc)
        doc=self.store.document();doc["palette"]=doc["palette"][1:]
        with self.assertRaises(ValueError):Store.validate_document(doc)
    def test_history_bounded_normalized(self):
        values=history_values([" Café ","CAFE\u0301","",None]+[str(i) for i in range(30)])
        self.assertEqual(values[0],"Café");self.assertEqual(len(values),20)

try:
    from mosayq_pad.qt import QtCore as C,QtGui as G,QtWidgets as W,QT_MAJOR,enum,q
    from mosayq_pad.app import MainWindow,ROLE
    from mosayq_pad.knowledge_ui import PaletteDialog
    if QT_MAJOR==5:from PyQt5.QtTest import QTest
    else:from PyQt6.QtTest import QTest
    HAS_QT=True
except ImportError:HAS_QT=False

@unittest.skipUnless(HAS_QT,"No Qt binding")
class KnowledgeGUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=W.QApplication.instance() or W.QApplication([])

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.store=Store(self.root/"notes.sqlite3")
        self.settings=C.QSettings(str(self.root/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
        self.window()
    def window(self):
        self.w=MainWindow(self.store,self.settings);self.w.resize(1280,850);self.w.show();self.app.processEvents()
    def tearDown(self):
        self.w.close();self.w.deleteLater();self.app.processEvents();self.store.close();self.temp.cleanup()
    def note(self,title,body="",**metadata):
        n=self.store.save(replace(Note.new(),title=title,body=body,**metadata));self.w.refresh();return n
    def show(self,n):
        self.w.show_note(n);self.w.refresh();self.app.processEvents()
    def test_follow_and_back_forward_filters_and_autosave(self):
        a=self.note("Source","[[Target]]");b=self.note("Target")
        self.w.search.setText("Source");self.w.filter_changed();self.show(a)
        self.w.editor.body.setPlainText("[[Target]] last keystroke")
        self.w.follow_link("target")
        self.assertEqual(self.w.current.id,b.id);self.assertEqual(self.store.get(a.id).body,"[[Target]] last keystroke")
        self.assertEqual(self.store.get(a.id).link_bindings,{"target":b.id})
        self.w.navigate_history(False);self.assertEqual(self.w.current.id,a.id);self.assertEqual(self.w.search.text(),"Source")
        self.w.navigate_history(True);self.assertEqual(self.w.current.id,b.id)
    def test_reader_and_edit_click_behaviour(self):
        a=self.note("source","[[target]]");b=self.note("target")
        self.show(a);e=self.w.editor
        cursor=e.body.textCursor();cursor.setPosition(3);point=e.body.cursorRect(cursor).center()
        QTest.mouseClick(e.body.viewport(),q("MouseButton","LeftButton"),pos=point)
        self.assertEqual(self.w.current.id,a.id)
        QTest.mouseClick(e.body.viewport(),q("MouseButton","LeftButton"),q("KeyboardModifier","ControlModifier"),point)
        self.app.processEvents()
        self.assertEqual(self.w.current.id,b.id)
        self.w.set_open_mode("reader");self.show(a);e=self.w.editor
        cursor=e.body.textCursor();cursor.setPosition(3);point=e.body.cursorRect(cursor).center()
        QTest.mouseClick(e.body.viewport(),q("MouseButton","LeftButton"),pos=point)
        self.app.processEvents()
        self.assertEqual(self.w.current.id,b.id);self.assertFalse(self.w.editing)
    def test_checklist_hit_does_not_toggle(self):
        a=self.store.save(replace(Note.new("checklist"),title="Source",items=[new_item("[[target]]")]))
        b=self.note("target")
        self.w.set_open_mode("reader");self.show(a)
        e=self.w.editor;rect=e.checks.visualItemRect(e.checks.item(0))
        hits=[C.QPoint(x,rect.center().y()) for x in range(rect.left()+20,min(rect.right(),rect.left()+160)) if e.link_hit(e.checks.viewport(),C.QPoint(x,rect.center().y()))]
        self.assertTrue(hits)
        QTest.mouseClick(e.checks.viewport(),q("MouseButton","LeftButton"),pos=hits[len(hits)//2])
        self.app.processEvents()
        self.assertEqual(self.w.current.id,b.id);self.assertFalse(self.store.get(a.id).items[0]["done"])
    def test_cancel_missing_creation_and_create_checklist(self):
        a=self.note("Source","[[Missing]]");self.show(a)
        with patch("mosayq_pad.app.execute",side_effect=lambda dialog:dialog.reject()):
            self.w.follow_link("missing")
        self.assertEqual(len(self.store.all()),1);self.assertEqual(self.w.current.id,a.id)
        with patch("mosayq_pad.app.execute",side_effect=lambda d:d.choose_new("checklist")),patch.object(W.QInputDialog,"getText",return_value=("Missing",True)):
            self.w.follow_link("missing")
        self.assertEqual(len(self.store.all()),2);self.assertEqual(self.w.current.kind,"checklist")
        self.assertEqual(self.store.get(a.id).link_bindings["missing"],self.w.current.id)
    def test_ambiguous_resolver_explicit_selection(self):
        a=self.note("Source","[[Target]]");b=self.note("Target");c=self.note("Target",state="archived");self.show(a)
        def choose(dialog):
            self.assertEqual(dialog.targets.count(),2)
            for i in range(dialog.targets.count()):
                if dialog.targets.item(i).data(ROLE)==c.id:dialog.targets.setCurrentRow(i)
            dialog.choose_existing()
        with patch("mosayq_pad.app.execute",side_effect=choose):self.w.follow_link("target")
        self.assertEqual(self.w.current.id,c.id);self.assertEqual(self.w.view,"archive")
    def test_save_failure_prevents_follow_and_binding(self):
        a=self.note("s","[[t]]");b=self.note("t");self.show(a)
        self.w.editor.body.setPlainText("[[t]] dirty")
        with patch.object(self.store,"commit_draft",side_effect=OSError("disk full")):
            self.w.follow_link("t")
        self.assertEqual(self.w.current.id,a.id);self.assertEqual(self.store.get(a.id),a)
        self.assertTrue(self.w.journal.path.exists())
        self.assertTrue(self.w.flush())
    def test_palette_dialog_apply_and_cancel_preserves_editor(self):
        n=self.note("source");self.show(n);w=self.w;e=w.editor
        e.body.insertPlainText("draft")
        d=PaletteDialog(w);k=identifier()
        self.assertTrue(d.candidate(k,"Work","#123456"));d.default=k
        d.reject();self.assertNotIn(k,self.store.palette)
        d=PaletteDialog(w);d.candidate(k,"Work","#123456");d.default=k
        self.assertTrue(d.apply())
        self.assertEqual(w.default_color,k);self.assertIs(w.editor,e);self.assertTrue(w.editing)
        self.assertEqual(self.store.get(n.id).body,"draft")
        self.assertGreaterEqual(w.color_filter.findData(k),0);self.assertGreaterEqual(e.color.findData(k),0)
        w.create("checklist");self.assertEqual(w.current.color,k)
        w.editor.title.setText("new");w.flush();self.assertEqual(self.store.get(w.current.id).color,k)
    def test_history_explicit_only_and_private_restart(self):
        self.w.search.setText("partial");self.w.filter_changed()
        self.assertFalse(self.w.search_history)
        self.w.search.setText(" Café ");self.w.submit_search()
        self.w.search.setText("CAFE\u0301");self.w.submit_search()
        self.assertEqual(self.w.search_history,["CAFE\u0301"])
        self.assertNotIn("search_history",self.store.document())
        self.w.close();self.w.deleteLater();self.app.processEvents();self.window()
        self.assertEqual(self.w.search_history,["CAFE\u0301"])
        self.w.set_history_enabled(False);self.assertFalse(self.w.search_history)
        self.assertFalse(self.settings.contains("search_history"))
        self.w.search.setText("new");self.w.submit_search();self.assertFalse(self.w.search_history)
    def test_find_and_layout_leave_raw_link_unchanged(self):
        n=self.note("source","[[target]] and target");self.note("target");self.show(n)
        self.w.editor.open_find();self.w.editor.find_input.setText("target")
        self.assertEqual(len(self.w.editor.find_hits),2)
        self.assertEqual(len(self.w.editor.body.extraSelections()),3)
        for layout in ("stacked","side-by-side"):
            self.w.set_layout(layout);self.assertEqual(self.w.current.id,n.id)
            self.assertEqual(self.w.editor.body.toPlainText(),n.body)
        self.assertEqual(self.store.get(n.id),n)
