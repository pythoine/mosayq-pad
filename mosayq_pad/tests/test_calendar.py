"""Calendar schema, date independence, native cursor and desktop integration."""
from contextlib import closing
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
from mosayq_pad.storage import Note,Store,SCHEMA,COLORS,APP_ID,validate_calendar_date,now,new_item,readable_note
from mosayq_pad.knowledge import palette_document
from mosayq_pad.drafts import DraftJournal

def prior3(n):
    r=asdict(n);r.pop("due_repeat");r.pop("folder_id");r.pop("important");r.pop("due_date");r.pop("my_day_date");r.pop("calendar_date"); [r.pop(k) for k in ("calendar_repeat","reminder_rule","reminder_snoozed_until","reminder_generation")];return r

def make_v3(path,notes,palette):
    db=sqlite3.connect(path)
    with db:
        db.execute("CREATE TABLE notes (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        db.execute("CREATE TABLE palette (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        db.execute("INSERT INTO palette VALUES (1,?)",(json.dumps(palette_document(palette)),))
        db.execute("PRAGMA user_version=3");db.execute(f"PRAGMA application_id={APP_ID}")
        db.executemany("INSERT INTO notes VALUES (?,?)",[(n.id,json.dumps(prior3(n))) for n in notes])
    db.close()

class CalendarStore(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.store=Store(self.root/"notes.sqlite3")
    def tearDown(self):
        self.store.close();self.temp.cleanup()
    def note(self,title="Note",**kw):
        return self.store.save(replace(Note.new(),title=title,**kw))
    def test_strict_date_validation(self):
        for v in (None,"0001-01-01","9999-12-31","2024-02-29","2026-12-27"):
            self.assertEqual(validate_calendar_date(v),v)
        for v in ("2026-02-29","2024-2-29","2026-12-27T00:00:00","2026-12-27Z"," 2026-12-27","２０２６-１２-２７","0000-01-01","2026-13-01","",True,1,{}):
            with self.subTest(v=v),self.assertRaises(ValueError):validate_calendar_date(v)
        raw=asdict(Note.new());raw.pop("calendar_date")
        with self.assertRaises(ValueError):Note.from_dict(raw)
        raw["calendar_date"]=None
        with self.assertRaises(ValueError):Note.from_dict(raw,3)
    def test_date_separate_from_reminder_completion_and_links(self):
        n=self.note(body="[[Target]]",calendar_date="2026-12-27",reminder=now(),reminded=True,
                    completed=True,completed_at=now(),link_bindings={"target":"missing"})
        after=self.store.set_calendar_date(n.id,n.state,n.calendar_date,"2027-01-01")
        self.assertNotEqual(after.modified,n.modified)
        self.assertEqual(replace(after,modified=n.modified,calendar_date=n.calendar_date),n)
        self.assertEqual(self.store.set_calendar_date(n.id,n.state,after.calendar_date,after.calendar_date),after)
        self.assertEqual(self.store.set_calendar_date(n.id,n.state,after.calendar_date,None).reminder,n.reminder)
    def test_date_cas_and_rollback(self):
        n=self.note(calendar_date="2026-12-27")
        other=self.store.save(replace(n,tags=["new"]))
        after=self.store.set_calendar_date(n.id,n.state,n.calendar_date,"2026-12-28")
        self.assertEqual(after.tags,other.tags)
        with self.assertRaises(ValueError):self.store.set_calendar_date(n.id,n.state,n.calendar_date,None)
        with patch.object(Store,"_put",side_effect=OSError("injected")),self.assertRaises(OSError):
            self.store.set_calendar_date(n.id,n.state,after.calendar_date,None)
        self.assertEqual(self.store.get(n.id),after)
    def test_date_and_stale_text_draft_merge(self):
        n=self.note(calendar_date="2026-12-27")
        newer=self.store.set_calendar_date(n.id,n.state,n.calendar_date,"2026-12-28")
        saved=self.store.commit_draft(n,replace(n,body="Text after date change"))
        self.assertEqual(saved.calendar_date,newer.calendar_date);self.assertEqual(saved.body,"Text after date change")
    def test_calendar_query_archive_trash_filters_and_ordinary_views(self):
        a=self.note("alpha",calendar_date="2026-12-27",color="red")
        b=self.note("beta",calendar_date="2026-12-27",state="archived")
        t=self.note("trash",calendar_date="2026-12-27",state="trashed")
        u=self.note("undated")
        self.assertEqual({n.id for n in self.store.query("calendar")},{a.id})
        self.assertEqual({n.id for n in self.store.query("calendar",include_archived=True)},{a.id,b.id})
        self.assertEqual(self.store.query("calendar","alpha",color="red",include_archived=True),[a])
        self.assertEqual(self.store.query("calendar","undated",include_archived=True),[])
        self.assertEqual({n.id for n in self.store.query("all")},{a.id,u.id})
        with self.assertRaises(ValueError):self.store.set_calendar_date(t.id,t.state,t.calendar_date,None)
        self.assertEqual(self.store.set_calendar_date(b.id,b.state,b.calendar_date,None).state,"archived")
    def test_duplicate_and_copy_item_preserve_contract(self):
        n=self.store.save(replace(Note.new("checklist"),calendar_date="2026-12-27",items=[new_item("item")],reminder=now()))
        duplicate=self.store.duplicate(n);self.assertEqual(duplicate.calendar_date,n.calendar_date);self.assertIsNone(duplicate.reminder)
        copy=self.store.copy_item_to_note(n.id,n.items[0]["id"],"copy")
        self.assertIsNone(copy.calendar_date)
        a=self.store.save(replace(n,state="trashed"));self.assertEqual(a.calendar_date,n.calendar_date)
        self.assertEqual(self.store.save(replace(a,state="active")).calendar_date,n.calendar_date)
    def test_backup_selected_additive_and_dates(self):
        b=self.note("Target",calendar_date="2027-01-01")
        a=self.note("Source",body="[[Target]]",link_bindings={"target":b.id},calendar_date="2026-12-27")
        doc=self.store.document([a]);self.assertEqual(doc["schema"],SCHEMA);self.assertEqual(len(doc["notes"]),1)
        self.assertEqual(Store.validate_document(doc),[a])
        backup=Store.validate_document(self.store.document())
        self.store.import_notes(backup)
        new=[n for n in self.store.all() if n.id not in {a.id,b.id}]
        source=next(n for n in new if n.title=="Source");target=next(n for n in new if n.title=="Target")
        self.assertEqual(source.calendar_date,a.calendar_date);self.assertEqual(target.calendar_date,b.calendar_date)
        self.assertEqual(source.link_bindings,{"target":target.id})
        self.store.import_notes(backup,restore=True)
        self.assertEqual({n.id:n for n in self.store.all()},{a.id:a,b.id:b})
        self.assertIn("Calendar date: 2026-12-27",readable_note(a))
        self.assertIn("**Calendar date:** 2026-12-27",readable_note(a,"md"))
        self.assertNotIn("Calendar date",readable_note(replace(a,calendar_date=None)))
        doc["notes"][0]["calendar_date"]="2026-02-30"
        with self.assertRaises(ValueError):Store.validate_document(doc)
    def test_v3_migration_palette_links_and_snapshot(self):
        key=str(uuid.uuid4());palette={key:("Special","#123abc"),**COLORS};palette["blue"]=("Edited","#010203")
        n=replace(Note.new(),title="Prior",color=key,body="[[X]]",link_bindings={"x":"dangling"})
        p=self.root/"v3.db";make_v3(p,[n],palette)
        with closing(sqlite3.connect(p)) as before: raw=before.execute("SELECT * FROM palette").fetchall()
        s=Store(p)
        try:
            self.assertEqual(s.get(n.id),n);self.assertEqual(list(s.palette.items()),list(palette.items()))
            self.assertEqual(s.migration_source_version,3)
            with closing(sqlite3.connect(s.migration_snapshot)) as snap:
                self.assertEqual(snap.execute("PRAGMA user_version").fetchone()[0],3)
                self.assertEqual(snap.execute("SELECT * FROM palette").fetchall(),raw)
                self.assertEqual(json.loads(snap.execute("SELECT payload FROM notes").fetchone()[0]),prior3(n))
            self.assertEqual(Store.validate_document({"format":"mosayq-pad-backup","schema":3,"palette":palette_document(palette),"notes":[prior3(n)]}),[n])
        finally:s.close()
        s=Store(p)
        try:self.assertIsNone(s.migration_snapshot)
        finally:s.close()
    def test_v3_migration_injected_failure_palette_untouched(self):
        key=str(uuid.uuid4());palette={**COLORS,key:("Added","#132435")};n=replace(Note.new(),color=key)
        p=self.root/"v3.db";make_v3(p,[n],palette)
        with patch.object(Store,"_put",side_effect=OSError("injected")),self.assertRaises(OSError):Store(p)
        with closing(sqlite3.connect(p)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],3)
            self.assertEqual(json.loads(db.execute("SELECT payload FROM notes").fetchone()[0]),prior3(n))
            self.assertEqual(json.loads(db.execute("SELECT payload FROM palette").fetchone()[0]),palette_document(palette))
        self.assertEqual(len(list(self.root.glob("before-schema11-*.sqlite3"))),1)
    def test_journal_v3_v4_and_new_date_conflict(self):
        n=self.note(calendar_date=None);d=replace(n,body="pending")
        j=DraftJournal(self.root)
        j.path.write_text(json.dumps({"schema":3,"baseline":prior3(n),"draft":prior3(d),"pending":"","raw_tags":None}))
        base,draft,pending,_=j.read();self.assertEqual(base,n);self.assertEqual(draft,d)
        self.store.set_calendar_date(n.id,n.state,None,"2026-12-27")
        self.assertEqual(j.classify(self.store,base,draft,pending),"resume")
        fresh=replace(Note.new("checklist"),calendar_date="2026-12-27")
        j.write(None,fresh,"pending item")
        base,draft,pending,_=j.read();self.assertIsNone(base);self.assertEqual(draft.calendar_date,fresh.calendar_date);self.assertEqual(pending,"pending item")
        self.store.save(replace(fresh,calendar_date="2026-12-28"))
        self.assertEqual(j.classify(self.store,None,draft,pending),"conflict")

try:
    from mosayq_pad.qt import QtCore as C,QtGui as G,QtWidgets as W,QT_MAJOR,q,enum
    from mosayq_pad.calendar_ui import days_for_month,step_month,DateDialog,DATE_ROLE,MARK_ROLE
    from mosayq_pad.app import MainWindow,ROLE
    if QT_MAJOR==5:from PyQt5.QtTest import QTest
    else:from PyQt6.QtTest import QTest
    HAS_QT=True
except ImportError:HAS_QT=False

@unittest.skipUnless(HAS_QT,"No Qt binding")
class CalendarGUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=W.QApplication.instance() or W.QApplication([])

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.store=Store(self.root/"notes.sqlite3")
        self.w=MainWindow(self.store,C.QSettings(str(self.root/"settings.ini"),enum(C.QSettings,"Format","IniFormat")))
        self.w.resize(1280,850);self.w.show();self.app.processEvents()
    def tearDown(self):
        self.w.close();self.w.deleteLater();self.app.processEvents();self.store.close();self.temp.cleanup()
    def note(self,title="Note",**kw):
        n=self.store.save(replace(Note.new(),title=title,**kw));self.w.refresh();return n
    def calendar(self,day="2026-12-27"):
        self.w.select_view("calendar");self.w.change_calendar_day(day);self.app.processEvents()
    def select(self,n):
        for i in range(self.w.notes.count()):
            if self.w.notes.item(i).data(ROLE).id==n.id:
                self.w.notes.setCurrentRow(i);self.app.processEvents();return
        self.fail("Note not in browser")
    def ids(self):return {self.w.notes.item(i).data(ROLE).id for i in range(self.w.notes.count())}
    def cell(self,day):
        t=self.w.calendar.table
        for row in range(t.rowCount()):
            for col in range(t.columnCount()):
                if t.item(row,col).data(DATE_ROLE)==day:return t.item(row,col)
        self.fail("Day absent")
    def show(self,n):self.w.show_note(n);self.w.refresh();self.app.processEvents()
    def test_month_leap_year_boundary_and_week_start(self):
        self.assertEqual(days_for_month("2026-12-27",0)[0],"2026-11-30")
        self.assertEqual(days_for_month("2026-12-27",6)[0],"2026-11-29")
        self.assertIn("2024-02-29",days_for_month("2024-02-01",0))
        self.assertEqual(step_month("2024-01-31",1),"2024-02-29")
        self.assertEqual(step_month("2026-12-31",1),"2027-01-31")
        self.assertEqual(step_month("0001-01-01",-1),"0001-01-01")
        self.assertEqual(step_month("9999-12-31",1),"9999-12-31")
        dialog=DateDialog(self.w,"0001-01-01");self.assertEqual(dialog.picker.date().toString("yyyy-MM-dd"),"0001-01-01")
        dialog.deleteLater()
    def test_calendar_day_counts_markers_archive_and_search_colour(self):
        a=self.note("Alpha",calendar_date="2026-12-27",color="red")
        b=self.note("Beta",calendar_date="2026-12-27",color="blue")
        c=self.note("Archived",calendar_date="2026-12-27",color="red",state="archived")
        self.note("Trash",calendar_date="2026-12-27",state="trashed")
        self.note("Tomorrow",calendar_date="2026-12-28")
        self.calendar()
        self.assertEqual(self.ids(),{a.id,b.id});self.assertEqual(sum(m[2] for m in self.cell("2026-12-27").data(MARK_ROLE)),2)
        self.w.calendar.archive_check.setChecked(True);self.assertEqual(self.ids(),{a.id,b.id,c.id})
        self.w.color_filter.setCurrentIndex(self.w.color_filter.findData("red"))
        self.assertEqual(self.ids(),{a.id,c.id});self.assertEqual(sum(m[2] for m in self.cell("2026-12-27").data(MARK_ROLE)),2)
        self.w.search.setText("Alpha");self.w.filter_changed()
        self.assertEqual(self.ids(),{a.id});self.assertEqual(sum(m[2] for m in self.cell("2026-12-27").data(MARK_ROLE)),1)
        self.assertIn("1 note",self.w.calendar.agenda.text());self.assertEqual(self.w.search_history,[])
    def test_date_change_dialog_cancel_and_metadata(self):
        n=self.note(reminder="2030-01-01T10:00:00+00:00");self.show(n)
        with patch("mosayq_pad.app.execute",side_effect=lambda d:d.reject()):self.w.calendar_date_dialog()
        self.assertEqual(self.store.get(n.id),n)
        def accept(d):d.picker.setDate(C.QDate(2026,12,27));d.done_date();return 1
        with patch("mosayq_pad.app.execute",side_effect=accept):self.w.calendar_date_dialog()
        self.assertEqual(self.store.get(n.id).calendar_date,"2026-12-27")
        self.assertTrue(self.w.editor.calendar_meta.isVisible())
        self.assertEqual(self.store.get(n.id).reminder,n.reminder)
        with patch("mosayq_pad.app.execute",side_effect=lambda d:(d.clear_date(),1)[1]):self.w.calendar_date_dialog()
        self.assertIsNone(self.store.get(n.id).calendar_date)
    def test_calendar_create_and_no_blank_date_only(self):
        self.calendar();self.w.create("text");ident=self.w.current.id
        self.assertEqual(self.w.current.calendar_date,"2026-12-27")
        self.w.flush();self.assertIsNone(self.store.get(ident))
        self.w.set_calendar_date("2026-12-28");self.assertIsNone(self.store.get(ident))
        self.w.change_calendar_day("2026-12-28");self.assertEqual(len(self.store.all()),0)
        self.w.create("checklist")
        self.w.editor.title.setText("Dated checklist");self.w.editor.item_input.setText("Task");self.w.flush()
        saved=self.store.get(self.w.current.id)
        self.assertEqual(saved.calendar_date,"2026-12-28");self.assertEqual(len(saved.items),1)
        self.assertEqual(self.ids(),{saved.id});self.assertEqual(self.w.view,"calendar")
        self.w.select_view("all");self.w.create("text");self.assertIsNone(self.w.current.calendar_date)
    def test_date_change_moves_agenda_not_editor(self):
        n=self.note(calendar_date="2026-12-27");self.calendar();self.select(n)
        self.w.editor.body.setPlainText("New text")
        self.assertTrue(self.w.set_calendar_date("2026-12-28"))
        self.assertEqual(self.w.calendar_day,"2026-12-27");self.assertEqual(self.ids(),set())
        self.assertEqual(self.w.current.id,n.id);self.assertTrue(self.w.editor.outside.isVisible())
        self.assertEqual(self.store.get(n.id).body,"New text")
        self.w.change_calendar_day("2026-12-28");self.assertEqual(self.ids(),{n.id})
    def test_calendar_day_change_commit_and_failure_reverts(self):
        n=self.note(calendar_date="2026-12-27");self.calendar();self.select(n)
        self.w.editor.body.setPlainText("Last keystroke")
        with patch.object(Store,"commit_draft",side_effect=OSError("injected")):
            self.w.change_calendar_day("2026-12-28")
        self.assertEqual(self.w.calendar_day,"2026-12-27");self.assertEqual(self.w.calendar.selected,"2026-12-27")
        self.assertEqual(self.w.current.id,n.id);self.assertEqual(self.w.editor.body.toPlainText(),"Last keystroke")
        self.w.change_calendar_day("2026-12-28")
        self.assertEqual(self.store.get(n.id).body,"Last keystroke");self.assertEqual(self.w.calendar_day,"2026-12-28")
    def test_month_keyboard_and_buttons(self):
        self.calendar("2026-12-31")
        self.w.calendar.table.setFocus()
        QTest.keyClick(self.w.calendar.table,q("Key","Key_Right"));self.assertEqual(self.w.calendar_day,"2027-01-01")
        QTest.keyClick(self.w.calendar.table,q("Key","Key_PageUp"));self.assertEqual(self.w.calendar_day,"2026-12-01")
        self.w.calendar.next.click();self.assertEqual(self.w.calendar_day,"2027-01-01")
        self.w.calendar.previous.click();self.assertEqual(self.w.calendar_day,"2026-12-01")
    def test_calendar_link_back_restores_context_and_forward(self):
        source=self.note("Source",body="[[Target]]",calendar_date="2026-12-27",color="red")
        target=self.note("Target")
        self.calendar();self.w.calendar.archive_check.setChecked(True)
        self.w.search.setText("Source");self.w.filter_changed();self.w.color_filter.setCurrentIndex(self.w.color_filter.findData("red"))
        self.select(source);self.w.editor.body.setPlainText("[[Target]] last")
        self.w.follow_link("target");self.assertEqual(self.w.view,"all");self.assertEqual(self.w.current.id,target.id)
        self.w.navigate_history(False)
        self.assertEqual(self.w.view,"calendar");self.assertEqual(self.w.calendar_day,"2026-12-27");self.assertTrue(self.w.calendar_archived)
        self.assertEqual(self.w.search.text(),"Source");self.assertEqual(self.w.color_filter.currentData(),"red");self.assertEqual(self.w.current.id,source.id)
        self.assertEqual(self.store.get(source.id).body,"[[Target]] last")
        self.w.navigate_history(True);self.assertEqual(self.w.current.id,target.id)
    def test_palette_update_refreshes_markers_and_timestamps(self):
        n=self.note(calendar_date="2026-12-27",color="red");self.calendar()
        palette=self.store.palette;desired={**palette,"red":("Scarlet","#112233")}
        self.assertTrue(self.w.apply_catalogue(palette,desired,{},self.w.default_color))
        self.assertEqual(self.cell("2026-12-27").data(MARK_ROLE),[("Scarlet","#112233",1)])
        self.assertEqual(self.store.get(n.id),n)
    def test_browse_preference_and_calendar_geometry(self):
        n=self.note(calendar_date="2026-12-27");self.w.set_view_mode("large-grid");self.calendar()
        self.assertEqual(self.w.mode,"large-grid");self.assertEqual(self.w.notes.mode,"list");self.assertFalse(self.w.browse_mode.isVisible())
        for layout in ("side-by-side","stacked"):
            self.w.set_layout(layout);self.w.resize(850,500);self.app.processEvents()
            self.assertEqual(self.w.calendar.table.rowCount(),6)
            self.assertGreaterEqual(self.w.calendar.table.height(),self.w.calendar.table.minimumHeight())
            self.assertGreaterEqual(self.w.calendar.height(),self.w.calendar.minimumSizeHint().height())
            self.assertEqual(self.ids(),{n.id})
        self.w.select_view("all");self.assertEqual(self.w.notes.mode,"large-grid");self.assertTrue(self.w.browse_mode.isVisible())
        self.assertFalse(self.w.calendar_scroll.isVisible())
    def test_native_link_hover_and_exact_whitespace_unicode(self):
        n=self.note("Source",body="ordinary 😀 [[Missing]]\nnext line")
        self.show(n);e=self.w.editor;v=e.body.viewport();baseline=self.store.get(n.id)
        # Exact visual hit (Qt cursor positions are UTF-16).
        cursor=e.body.textCursor();cursor.setPosition(15);point=e.body.cursorRect(cursor).center()
        self.assertIsNotNone(e.link_hit(v,point))
        QTest.mouseMove(v,point);self.app.processEvents()
        self.assertEqual(v.cursor().shape(),q("CursorShape","PointingHandCursor"))
        blank=C.QPoint(v.width()-4,point.y());self.assertIsNone(e.link_hit(v,blank))
        QTest.mouseMove(v,blank);self.app.processEvents()
        self.assertEqual(v.cursor().shape(),q("CursorShape","IBeamCursor"))
        self.assertIsNone(W.QApplication.overrideCursor());self.assertEqual(self.store.get(n.id),baseline)
        self.w.set_open_mode("reader");self.show(n);QTest.mouseMove(v,point);self.app.processEvents()
        self.assertEqual(v.cursor().shape(),q("CursorShape","PointingHandCursor"))
        W.QApplication.sendEvent(v,C.QEvent(enum(C.QEvent,"Type","Leave")));self.app.processEvents()
        self.assertEqual(v.cursor().shape(),q("CursorShape","IBeamCursor"))
    def test_checklist_hover_and_trash_no_hand(self):
        n=self.store.save(replace(Note.new("checklist"),title="Source",items=[new_item("ordinary\n[[Missing]]")]))
        self.w.refresh();self.show(n)
        e=self.w.editor;v=e.checks.viewport();rect=e.checks.visualItemRect(e.checks.item(0))
        hit=next((C.QPoint(x,y) for y in range(rect.top()+5,rect.bottom()) for x in range(rect.left()+22,min(rect.right(),rect.left()+150),3)
                  if e.link_hit(v,C.QPoint(x,y))),None)
        self.assertIsNotNone(hit);QTest.mouseMove(v,hit);self.app.processEvents()
        self.assertEqual(v.cursor().shape(),q("CursorShape","PointingHandCursor"))
        QTest.mouseMove(v,C.QPoint(rect.left()+5,rect.center().y()));self.app.processEvents()
        self.assertNotEqual(v.cursor().shape(),q("CursorShape","PointingHandCursor"));self.assertFalse(self.store.get(n.id).items[0]["done"])
        self.w.select_view("trash");deleted=self.store.save(replace(n,state="trashed"));self.show(deleted)
        QTest.mouseMove(v,hit);self.app.processEvents();self.assertNotEqual(v.cursor().shape(),q("CursorShape","PointingHandCursor"))
    def test_wrapped_link_and_blank_line_hit(self):
        n=self.note(body="[[Long target "+"word "*55+"end]]\n\nNo link")
        self.show(n);e=self.w.editor;v=e.body.viewport();cur=e.body.textCursor();cur.setPosition(60)
        point=e.body.cursorRect(cur).center();self.assertIsNotNone(e.link_hit(v,point))
        cur.setPosition(len(n.body)-2);point=e.body.cursorRect(cur).center()
        self.assertIsNone(e.link_hit(v,point))
    def test_trash_date_read_only(self):
        n=self.note(calendar_date="2026-12-27",state="trashed");self.w.select_view("trash");self.select(n)
        self.assertFalse(self.w.note_actions["calendar_date"].isEnabled());self.assertTrue(self.w.editor.calendar_read.isVisible())
        self.assertFalse(self.w.set_calendar_date(None));self.assertEqual(self.store.get(n.id),n)

if __name__=="__main__":unittest.main()
