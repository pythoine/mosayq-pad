"""0.0.9 rapid capture, calendar recurrence, and offline reminder acceptance."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from datetime import date,datetime,timezone,timedelta
from dataclasses import asdict,replace
from pathlib import Path
import tempfile
import time
import unittest
import uuid
import json
import sqlite3
from unittest.mock import patch
from mosayq_pad.storage import Note,Store,new_item,now,COLORS,APP_ID,SCHEMA,readable_note
from mosayq_pad.recurrence import occurs_on,occurrence,resolve_wall,zone,stamp,instant,alarm_at,next_alarm,make_rule,canonical_alarm
from mosayq_pad.knowledge import palette_document
from mosayq_pad.drafts import DraftJournal
from mosayq_pad.qt import QtCore as C, QtGui as G, QtWidgets as W, QT_MAJOR, q, enum
from mosayq_pad.app import MainWindow, ReminderDialog, ROLE
from mosayq_pad.calendar_ui import DateDialog, CalendarPane
if QT_MAJOR==5:from PyQt5.QtTest import QTest
else:from PyQt6.QtTest import QTest

def rule(repeat="monthly",anchor="2024-01-31T09:00",tz="Europe/London"):
    return {"repeat":repeat,"anchor":anchor,"zone":tz}

def prior4(note):
    d=asdict(note);d.pop("due_repeat");d.pop("folder_id");d.pop("important");d.pop("due_date");d.pop("my_day_date")
    for k in ("calendar_repeat","reminder_rule","reminder_snoozed_until","reminder_generation"):d.pop(k)
    return d

class CivilRecurrence(unittest.TestCase):
    def test_month_end_and_leap_no_drift(self):
        a=date(2024,1,31)
        self.assertEqual([occurrence(a,"monthly",i) for i in range(4)],
                         [a,date(2024,2,29),date(2024,3,31),date(2024,4,30)])
        self.assertEqual(occurrence(date(2024,2,29),"yearly",1),date(2025,2,28))
        self.assertEqual(occurrence(date(2024,2,29),"yearly",4),date(2028,2,29))
        self.assertFalse(occurs_on(a,"monthly",date(2024,3,29)))
        self.assertTrue(occurs_on(a,"monthly",date(9999,12,31)))
        self.assertIsNone(occurrence(date.max,"daily",1))

    def test_daily_weekly_membership(self):
        a=date(2026,12,27)
        self.assertFalse(occurs_on(a,"daily",date(2026,12,26)))
        self.assertTrue(occurs_on(a,"daily",date(2026,12,28)))
        self.assertTrue(occurs_on(a,"weekly",date(2027,1,3)))
        self.assertFalse(occurs_on(a,"weekly",date(2027,1,4)))

    def test_dst_gap_fold_and_named_timezone(self):
        z=zone("America/New_York")
        spring=resolve_wall(datetime(2024,3,10,2,30),z)
        self.assertEqual(spring,instant("2024-03-10T07:00:00Z"))
        fall=resolve_wall(datetime(2024,11,3,1,30),z)
        self.assertEqual(fall,instant("2024-11-03T05:30:00Z"))
        r=rule("daily","2024-03-09T02:30","America/New_York")
        self.assertEqual(alarm_at(r,1),spring)
        self.assertEqual(alarm_at(r,2),instant("2024-03-11T06:30:00Z"))
        self.assertEqual(alarm_at(r,0),instant("2024-03-09T07:30:00Z"))

    def test_skipped_day_and_large_lapse(self):
        z=zone("Pacific/Apia")
        self.assertEqual(resolve_wall(datetime(2011,12,30,12,30),z).astimezone(z).date(),date(2011,12,31))
        r=rule("daily","1900-01-01T10:00","UTC")
        self.assertEqual(next_alarm(r,"9998-12-31T10:00:00Z"),instant("9999-01-01T10:00:00Z"))
        self.assertIsNone(next_alarm(rule("daily","9999-12-31T10:00","UTC"),"9999-12-31T10:00:00Z"))

class ScheduleStore(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.store=Store(self.root/"notes.sqlite3")
    def tearDown(self):self.store.close();self.tmp.cleanup()
    def note(self,**kw):return self.store.save(replace(Note.new(),body="First\nBody",**kw))
    def schedule(self,n,r=None,when=None):
        return self.store.change_reminder(n.id,n.reminder_token,"schedule",value=when or stamp(alarm_at(r,0)),rule=r)

    def test_title_unicode_lines_and_export(self):
        n=self.store.save(replace(Note.new(),title=" \t",body="\r\n  É 🐈  \r\nsecond"))
        self.assertEqual(n.display_title,"É 🐈")
        self.assertEqual(n.title," \t");self.assertEqual(n.body,"\r\n  É 🐈  \r\nsecond")
        self.assertIn("É 🐈",readable_note(n))
        self.assertEqual(self.store.link_candidates("é 🐈"),[n])
        self.assertEqual(self.store.query(search="É"),[n])
        self.assertEqual(self.store.duplicate(n).title,"É 🐈 (copy)")
        self.assertEqual(replace(n,title="Manual").display_title,"Manual")
        self.assertEqual(replace(n,title="",body=" ").display_title,"Untitled")
        self.assertEqual(self.store.link_candidates("untitled"),[])
        self.assertEqual(replace(n,title="",body="x"*10000).display_title,"x"*10000)

    def test_checklist_title_canonical_and_bound_rename(self):
        target=self.store.save(replace(Note.new("checklist"),items=[new_item(" \n Zebra",True),new_item("Alpha")]))
        source=self.store.save(replace(Note.new(),body="[[Zebra]]"))
        self.assertEqual(target.display_title,"Zebra")
        src,t=self.store.bind_link(source,"zebra",target.id)
        target=self.store.commit_draft(target,replace(target,items=list(reversed(target.items))))
        self.assertEqual(target.display_title,"Alpha")
        self.assertEqual(self.store.link_state(src,"zebra"),("bound",[target]))
        self.assertEqual(self.store.link_candidates("zebra"),[])
        self.assertEqual(self.store.link_candidates("alpha"),[target])

    def test_one_time_due_snooze_ack_cas_and_modified(self):
        n=self.schedule(self.note(),when="2026-12-27T10:00:00Z")
        self.assertEqual(self.store.due("2026-12-27T09:59:59Z"),[])
        self.assertEqual(self.store.due("2026-12-27T10:00:00Z"),[n])
        snooze=self.store.change_reminder(n.id,n.reminder_token,"snooze",minutes=15,moment="2026-12-27T10:00:00Z")
        self.assertEqual(snooze.modified,n.modified);self.assertEqual(snooze.reminder,n.reminder)
        self.assertEqual(self.store.due("2026-12-27T10:14:59Z"),[])
        self.assertEqual(self.store.due("2026-12-27T10:15:00Z"),[snooze])
        with self.assertRaises(ValueError):self.store.change_reminder(n.id,n.reminder_token,"ack",moment="2026-12-27T10:16:00Z")
        ack=self.store.change_reminder(n.id,snooze.reminder_token,"ack",moment="2026-12-27T10:16:00Z")
        self.assertTrue(ack.reminded);self.assertIsNone(ack.reminder_snoozed_until)
        self.assertEqual(ack.modified,n.modified);self.assertEqual(self.store.query("reminders"),[])

    def test_repeat_coalesce_snooze_over_multiple_periods(self):
        n=self.schedule(self.note(calendar_date="2026-12-27",calendar_repeat="weekly"),rule("daily","2024-01-01T09:00","UTC"))
        s=self.store.change_reminder(n.id,n.reminder_token,"snooze",minutes=60,moment="2026-12-27T08:30:00Z")
        self.assertEqual(s.reminder_rule,n.reminder_rule)
        after=self.store.change_reminder(n.id,s.reminder_token,"ack",moment="2026-12-27T09:30:00Z")
        self.assertEqual(instant(after.reminder),instant("2026-12-28T09:00:00Z"))
        self.assertEqual(after.calendar_repeat,make_rule("weekly",n.calendar_date));self.assertEqual(after.modified,n.modified)
        self.assertFalse(after.reminded);self.assertIsNone(after.reminder_snoozed_until)
        with self.assertRaises(ValueError):self.store.change_reminder(n.id,s.reminder_token,"ack",moment="2026-12-28T09:30:00Z")

    def test_replacement_archive_completion_and_draft_merge(self):
        n=self.schedule(self.note(),rule())
        archive=self.store.save(replace(n,state="archived"))
        self.assertEqual(self.store.due("2027-01-01T00:00:00Z"),[])
        with self.assertRaises(ValueError):self.store.change_reminder(n.id,n.reminder_token,"ack",moment="2027-01-01T00:00:00Z")
        active=self.store.save(replace(archive,state="active",completed=True,completed_at=now()))
        self.assertEqual(self.store.due("2027-01-01T00:00:00Z"),[active])
        replacement=self.schedule(active,when="2026-12-27T10:00:00Z")
        self.assertNotEqual(replacement.reminder_generation,n.reminder_generation)
        saved=self.store.commit_draft(active,replace(active,body="Changed"))
        self.assertEqual(saved.reminder_token,replacement.reminder_token);self.assertTrue(saved.completed)
        with patch.object(Store,"_put",side_effect=OSError("injected")),self.assertRaises(OSError):
            self.store.change_reminder(saved.id,saved.reminder_token,"schedule")
        self.assertEqual(self.store.get(saved.id),saved)

    def test_pending_sort_and_clock_jump_no_mutation(self):
        a=self.schedule(self.note(),when="2026-12-27T10:00:00Z")
        b=self.schedule(self.note(pinned=True),when="2026-12-27T11:00:00Z")
        self.assertEqual([n.id for n in self.store.query("reminders")],[a.id,b.id])
        pending=self.store.change_reminder(a.id,a.reminder_token,"snooze",minutes=60,moment="2026-12-27T10:30:00Z")
        self.assertEqual([n.id for n in self.store.query("reminders")],[b.id,a.id])
        self.assertEqual(self.store.due("2026-12-27T09:00:00Z"),[])
        self.assertEqual({n.id for n in self.store.due("2027-01-01T00:00:00Z")},{pending.id,b.id})
        self.assertEqual(self.store.get(a.id),pending)

    def test_calendar_rule_cas_duplicate_and_backup(self):
        n=self.schedule(self.note(calendar_date="2024-01-31"),rule())
        n2=self.store.set_calendar_date(n.id,n.state,n.calendar_date,n.calendar_date,"monthly","none")
        self.assertEqual(n2.reminder_token,n.reminder_token)
        with self.assertRaises(ValueError):self.store.set_calendar_date(n.id,n.state,n.calendar_date,None,"none","none")
        d=self.store.duplicate(n2);self.assertEqual(d.calendar_repeat,make_rule("monthly",n2.calendar_date))
        self.assertIsNone(d.reminder_rule);self.assertIsNone(d.reminder_generation)
        exported=Store.validate_document(self.store.document([n2]))
        self.assertEqual(exported,[n2])
        self.store.import_notes(exported)
        imported=[x for x in self.store.all() if x.id not in {n.id,d.id}][0]
        self.assertEqual(imported.reminder_rule,n2.reminder_rule);self.assertEqual(imported.calendar_repeat,make_rule("monthly",n2.calendar_date))
        clear=self.store.set_calendar_date(n.id,n.state,n2.calendar_date,None,"monthly","monthly")
        self.assertIsNone(clear.calendar_repeat);self.assertEqual(clear.reminder_token,n2.reminder_token)
        self.assertIn("Monthly",readable_note(n2))

    def test_validation_rejects_cross_field_values(self):
        n=self.schedule(self.note(),rule())
        for changes in ({"calendar_repeat":"daily"},{"calendar_repeat":"weekly","calendar_date":"bad"},
                        {"reminder_rule":rule(tz="Invalid/Zone")},{"reminder_rule":rule(anchor="2024-01-31T09:01")},
                        {"reminder_rule":rule("none")},{"reminder_rule":rule(anchor="2024-01-31T09:00+00:00")},
                        {"reminded":True},{"reminder_generation":None},{"reminder_snoozed_until":n.reminder},
                        {"reminder_rule":[]},{"reminder":None}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                Note.from_dict(asdict(replace(n,**changes)))
        for key in ("calendar_repeat","reminder_rule","reminder_generation","reminder_snoozed_until"):
            d=asdict(n);d.pop(key)
            with self.assertRaises(ValueError):Note.from_dict(d)

    def test_v4_migration_and_journal(self):
        n=self.note(calendar_date="2024-02-29")
        legacy=self.root/"legacy.sqlite3"
        db=sqlite3.connect(legacy)
        with db:
            db.execute("CREATE TABLE notes (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
            db.execute("CREATE TABLE palette (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
            db.execute("INSERT INTO palette VALUES (1,?)",(json.dumps(palette_document(COLORS)),))
            db.execute("PRAGMA user_version=4");db.execute(f"PRAGMA application_id={APP_ID}")
            db.execute("INSERT INTO notes VALUES (?,?)",(n.id,json.dumps(prior4(n))))
        db.close()
        migrated=Store(legacy)
        try:
            self.assertEqual(migrated.get(n.id),n);self.assertEqual(migrated.migration_source_version,4)
            self.assertTrue(migrated.migration_snapshot.is_file())
        finally:migrated.close()
        j=DraftJournal(self.root)
        j.path.write_text(json.dumps({"schema":4,"baseline":prior4(n),"draft":prior4(replace(n,body="Draft")),"pending":"","raw_tags":None}))
        self.assertEqual(j.read()[1].display_title,"Draft")
        j.write(None,replace(n,calendar_repeat="weekly"),"")
        self.assertEqual(j.classify(self.store,*j.read()[:3]),"conflict")

class CaptureGUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=W.QApplication.instance() or W.QApplication([])

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.store=Store(self.root/"notes.sqlite3")
        self.w=MainWindow(self.store,C.QSettings(str(self.root/"settings.ini"),enum(C.QSettings,"Format","IniFormat")))
        self.w.resize(1280,850);self.w.show();self.w.activateWindow();self.app.processEvents()
    def tearDown(self):
        self.w.close();self.w.deleteLater();self.app.processEvents();self.store.close();self.tmp.cleanup()

    def test_body_and_composer_focus_all_layouts(self):
        w=self.w
        for layout in ("side-by-side","stacked"):
            w.set_layout(layout)
            for mode in ("list","details","grid","large-grid"):
                w.set_view_mode(mode)
                w.create("text");self.app.processEvents()
                self.assertIs(self.app.focusWidget(),w.editor.body)
                QTest.keyClicks(w.editor.body,"Body first")
                self.assertEqual(w.editor.title.placeholderText(),"Body first")
                self.assertEqual(w.editor.title.text(),"")
                self.assertTrue(w.flush());self.assertEqual(self.store.get(w.current.id).title,"")
                w.create("checklist");self.app.processEvents()
                self.assertIs(self.app.focusWidget(),w.editor.item_input)
                QTest.keyClicks(w.editor.item_input,"First item")
                self.assertEqual(w.editor.title.placeholderText(),"Title (automatic)")
                self.assertTrue(w.flush());self.assertEqual(self.store.get(w.current.id).display_title,"First item")

    def test_new_shortcuts_and_blank_suppression(self):
        w=self.w
        QTest.keyClick(w,q("Key","Key_N"),q("KeyboardModifier","ControlModifier"));self.app.processEvents()
        self.assertIs(self.app.focusWidget(),w.editor.body)
        w.editor.body.setPlainText("  \n ")
        self.assertTrue(w.flush());self.assertEqual(self.store.all(),[])
        QTest.keyClick(w,q("Key","Key_N"),q("KeyboardModifier","ControlModifier")|q("KeyboardModifier","ShiftModifier"))
        self.app.processEvents();self.assertIs(self.app.focusWidget(),w.editor.item_input)
        self.assertEqual(self.store.all(),[])

    def test_checklist_title_not_changed_by_presentation(self):
        w=self.w;w.create("checklist")
        w.editor.apply_items([new_item("Zebra",True),new_item("Alpha")])
        self.assertEqual(w.editor.title.placeholderText(),"Zebra")
        w.editor.hide_done.setChecked(True);w.editor.item_order.setCurrentIndex(w.editor.item_order.findData("title"))
        self.assertEqual(w.editor.title.placeholderText(),"Zebra")
        w.editor.apply_items(list(reversed(w.editor.items)))
        self.assertEqual(w.editor.title.placeholderText(),"Alpha")
        self.assertTrue(w.flush());self.assertEqual(self.store.get(w.current.id).display_title,"Alpha")

    def test_title_override_undo_clear_and_read_mode(self):
        w=self.w;w.create("text");w.editor.body.setPlainText("\nFirst\nsecond")
        self.assertTrue(w.flush());ident=w.current.id
        self.assertEqual(self.store.get(ident).display_title,"First")
        w.editor.title.setFocus();QTest.keyClicks(w.editor.title,"Manual")
        w.editor.body.setPlainText("Changed")
        self.assertTrue(w.flush());self.assertEqual(self.store.get(ident).display_title,"Manual")
        w.editor.title.selectAll();QTest.keyClick(w.editor.title,q("Key","Key_Backspace"))
        self.assertEqual(w.editor.title.placeholderText(),"Changed")
        w.editor.title.undo();self.assertEqual(w.editor.title.text(),"Manual")
        w.editor.title.redo();self.assertTrue(w.flush())
        self.assertEqual(self.store.get(ident).display_title,"Changed")
        w.end_edit();self.assertEqual(w.editor.title.text(),"Changed")
        w.begin_edit();self.assertEqual(w.editor.title.text(),"")
        self.assertEqual(w.editor.title.placeholderText(),"Changed")

    def test_calendar_recurring_same_id_and_new_focus(self):
        w=self.w
        n=self.store.save(replace(Note.new(),body="Recurring",calendar_date="2024-01-31",calendar_repeat="monthly"))
        w.select_view("calendar");w.change_calendar_day("2024-02-29")
        self.assertEqual(w.notes.item(0).data(ROLE).id,n.id)
        w.change_calendar_day("2024-03-31")
        self.assertEqual(w.notes.item(0).data(ROLE).id,n.id)
        w.create("text");self.app.processEvents()
        self.assertIs(self.app.focusWidget(),w.editor.body)
        self.assertEqual(w.current.calendar_date,"2024-03-31");self.assertIsNone(w.current.calendar_repeat)
        d=DateDialog(w,n.calendar_date,repeat="monthly");d.done_date();self.assertEqual(d.result_repeat,make_rule("monthly",n.calendar_date))
        d.clear_date();self.assertIsNone(d.result_repeat)
        self.assertEqual(len(self.store.all()),1)

    def test_reminder_dialog_quick_cancel_clear_and_past(self):
        w=self.w;n=self.store.save(replace(Note.new(),body="Reminder"))
        d=ReminderDialog(w,n);self.assertIsNone(d.value())
        with patch("mosayq_pad.app.now",return_value="2026-12-27T12:00:00+00:00"):
            d.quick(15)
        self.assertEqual(instant(d.value()),instant("2026-12-27T12:15:00Z"))
        d=ReminderDialog(w,n);d.zone_name="UTC";d.set_wall(datetime(2024,1,31,9))
        d.repeat.setCurrentIndex(d.repeat.findData("monthly"));d.done_schedule()
        self.assertEqual(d.rule_value,{**canonical_alarm(rule(tz="UTC")),"slot":"2024-01-31"});self.assertIn("Immediately due",d.message.text())
        d.clear();self.assertIsNone(d.value());self.assertIsNone(d.rule_value)

    def test_nonmodal_timer_dedup_dirty_and_explicit_actions(self):
        w=self.w;w.create("text");w.editor.body.setPlainText("First");self.assertTrue(w.flush())
        n=self.store.change_reminder(w.current.id,w.current.reminder_token,"schedule",value="2000-01-01T00:00:00Z")
        w.current=n;w.edit_base=n;w.editor.update_meta(n,update_original=True)
        w.editor.body.setPlainText("Unsaved content")
        cursor=w.editor.body.textCursor();cursor.setPosition(4);w.editor.body.setTextCursor(cursor)
        with patch("mosayq_pad.app.execute",side_effect=AssertionError("modal")),patch("mosayq_pad.app.confirm",side_effect=AssertionError("modal")):
            w.check_reminders();w.check_reminders()
        self.assertEqual(len(w.notified_reminders),1);self.assertFalse(w.due_button.isHidden())
        self.assertEqual(w.editor.body.textCursor().position(),4)
        self.assertEqual(self.store.get(n.id).body,"First");self.assertFalse(self.store.get(n.id).reminded)
        w.reminder_action("snooze",15)
        self.assertTrue(w.due_button.isHidden());self.assertEqual(self.store.get(n.id).body,"Unsaved content")
        w.reminder_action("ack");self.assertTrue(self.store.get(n.id).reminded)

    def test_3000_calendar_bounded(self):
        pane=CalendarPane()
        notes=[replace(Note.new(),body=str(i),calendar_date="1900-01-31",calendar_repeat=("monthly" if i%2 else "daily")) for i in range(3000)]
        start=time.monotonic();pane.render("2026-12-31",notes,COLORS,False)
        self.assertEqual(len(pane.grouped["2026-12-31"]),3000)
        self.assertEqual(len({n.id for n in pane.grouped["2026-12-31"]}),3000)
        self.assertLessEqual(len(pane.grouped),42);self.assertLess(time.monotonic()-start,5)
        pane.deleteLater()
