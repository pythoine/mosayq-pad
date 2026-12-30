"""Schema 10, extended recurrence and native UI contract."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from datetime import date,datetime,timedelta,timezone
from calendar import monthrange
from dataclasses import replace,asdict
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json,sqlite3,unittest,uuid,time
from unittest.mock import patch
from mosayq_pad.recurrence import (make_rule,slots,occurs_on,validate_repeat,with_exclusion,
    first_alarm_pair,next_alarm_pair,nominal_slot,canonical_alarm,stamp,instant,valid_nominal,zone)
from mosayq_pad.storage import Store,Note,SCHEMA,now,APP_ID,readable_note
from mosayq_pad.backups import Repository,default_destination,choose_destination,profile_id,verify_bundle,recover_notes,encode,digest,bundle_name
from mosayq_pad.drafts import DraftJournal
from mosayq_pad.qt import QtWidgets as W,QtCore as C,enum
from mosayq_pad.app import MainWindow,ReminderDialog,SnoozeDialog,ROLE
from mosayq_pad.calendar_ui import DateDialog,CalendarPane

A=date(2024,1,30)
def dates(a,r,limit=10):return list(slots(a,r,a,limit))
def alarm(a,r,kind="timed",tz="UTC"):
    return {"kind":kind,"anchor":a.isoformat() if kind=="all-day" else a.isoformat()+"T09:00","zone":tz,"recurrence":r,"slot":None}

class ExtendedRules(unittest.TestCase):
    def test_biweekly_and_multi_weekday_partial_first_week(self):
        a=date(2024,1,2)
        r=make_rule("weekly",a,2,[1,3,5])
        self.assertEqual(dates(a,r,6),[date(2024,1,d) for d in (3,5,15,17,19,29)])
        self.assertTrue(occurs_on(a,r,date(2024,1,29)))
        self.assertFalse(occurs_on(a,r,date(2024,1,8)))
        self.assertEqual(dates(a,make_rule("weekdays",a),5),[date(2024,1,d) for d in (2,3,4,5,8)])
    def test_monthly_ordinals_and_clamp(self):
        r=make_rule("monthly",A,month_mode="ordinal",ordinal=-1,weekday=5)
        self.assertEqual(dates(A,r,3),[date(2024,2,23),date(2024,3,29),date(2024,4,26)])
        r=make_rule("monthly",A,2,month_mode="ordinal",ordinal=1,weekday=1)
        self.assertEqual(dates(A,r,3),[date(2024,3,4),date(2024,5,6),date(2024,7,1)])
        a=date(2024,1,31);self.assertEqual(dates(a,make_rule("monthly",a),3),[a,date(2024,2,29),date(2024,3,31)])
    def test_finite_exclusions_and_bounds(self):
        r=make_rule("daily",A,end={"kind":"count","value":3})
        r=with_exclusion(A,r,A+timedelta(days=1))
        self.assertEqual(dates(A,r),[A,A+timedelta(days=2)])
        self.assertFalse(occurs_on(A,r,A+timedelta(days=3)))
        r=with_exclusion(A,r,A);r=with_exclusion(A,r,A+timedelta(days=2))
        self.assertEqual(dates(A,r),[])
        with self.assertRaises(ValueError):with_exclusion(A,r,A)
        r=make_rule("daily",A,end={"kind":"date","value":"2024-02-01"})
        self.assertEqual(len(dates(A,r)),3)
        self.assertEqual(dates(date.max,make_rule("daily",date.max)),[date.max])
    def test_strict_rule_validation(self):
        r=make_rule("weekly",A)
        for changes in ({"interval":True},{"interval":1000},{"weekdays":[]},{"weekdays":[2,2]},{"month_mode":"date"},{"excluded":["2024-01-31"]},{"end":{"kind":"date","value":"2024-01-29"}},{"end":{"kind":"count","value":0}},{"unknown":1}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):validate_repeat({**r,**changes},A)
    def test_membership_against_independent_day_enumeration(self):
        a=date(2024,1,31)
        for f in ("daily","weekly","monthly","yearly"):
            for n in (1,2,3,7):
                r=make_rule(f,a,n,[1,3,5] if f=="weekly" else None)
                expected=[]
                for j in range(1000):
                    d=a+timedelta(days=j)
                    if f=="daily":ok=j%n==0
                    elif f=="weekly":ok=((j+a.isoweekday()-1)//7)%n==0 and d.isoweekday() in (1,3,5)
                    elif f=="monthly":ok=((d.year-a.year)*12+d.month-a.month)%n==0 and d.day==min(a.day,monthrange(d.year,d.month)[1])
                    else:ok=(d.year-a.year)%n==0 and d.month==a.month and d.day==min(a.day,monthrange(d.year,d.month)[1])
                    if ok:expected.append(d)
                    self.assertEqual(occurs_on(a,r,d),ok,(f,n,d))
                self.assertEqual([d for d in slots(a,r,a,len(expected))],expected)
    def test_all_day_dst_and_whole_day_gap_dedup(self):
        a=date(2011,12,29);r=alarm(a,make_rule("daily",a),"all-day","Pacific/Apia")
        first=first_alarm_pair(r);self.assertEqual(first[0],a)
        second=next_alarm_pair(r,first[1]);self.assertEqual(second[0],date(2011,12,30))
        third=next_alarm_pair(r,second[1]);self.assertEqual(third[0],date(2012,1,1))
        stored={**r,"slot":second[0].isoformat()}
        self.assertEqual(nominal_slot(stored,stamp(second[1])),second[0])
        a=date(2024,3,9);r={"kind":"timed","anchor":"2024-03-09T02:30","zone":"America/New_York","recurrence":make_rule("daily",a),"slot":None}
        first=first_alarm_pair(r);second=next_alarm_pair(r,first[1]);third=next_alarm_pair(r,second[1])
        self.assertEqual(second[1],instant("2024-03-10T07:00:00Z"))
        self.assertEqual(third[1],instant("2024-03-11T06:30:00Z"))
    def test_large_lapse_and_offset(self):
        a=date(1900,1,1);r=make_rule("weekly",a,2,[1,3,5])
        d=date(9998,12,1)
        result=list(slots(a,r,d,5));self.assertEqual(len(result),5)
        self.assertTrue(all(x>=d and occurs_on(a,r,x) for x in result))

class ExtendedStore(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.root=Path(self.tmp.name);self.s=Store(self.root/"live"/"notes.sqlite3")
    def tearDown(self):self.s.close();self.tmp.cleanup()
    def new(self):return self.s.save(replace(Note.new(),title="Note",body="Body",calendar_date=A.isoformat(),calendar_repeat=make_rule("monthly",A)))
    def schedule(self,r):
        n=self.new();pair=first_alarm_pair(r)
        return self.s.change_reminder(n.id,n.reminder_token,"schedule",rule=r,value=stamp(pair[1]))
    def test_all_day_one_time_and_terminal_series(self):
        n=self.schedule(alarm(A,None,"all-day"))
        self.assertEqual(n.reminder,stamp(datetime(2024,1,30,tzinfo=timezone.utc)))
        end=self.s.change_reminder(n.id,n.reminder_token,"ack",moment="2024-01-30T12:00:00Z")
        self.assertTrue(end.reminded);self.assertEqual(end.reminder_rule["kind"],"all-day")
        n=self.schedule(alarm(A,make_rule("daily",A,end={"kind":"count","value":2})))
        a=self.s.change_reminder(n.id,n.reminder_token,"ack",moment="2024-01-30T10:00:00Z")
        self.assertFalse(a.reminded);self.assertEqual(a.reminder_rule["slot"],"2024-01-31")
        b=self.s.change_reminder(a.id,a.reminder_token,"ack",moment="2024-02-10T00:00:00Z")
        self.assertTrue(b.reminded);self.assertIsNotNone(b.reminder_rule);self.assertEqual(b.modified,n.modified)
        self.assertEqual(b.calendar_repeat,n.calendar_repeat);self.assertEqual(self.s.query("reminders"),[])
        self.assertEqual(Store.validate_document(self.s.document()),self.s.all())
    def test_skip_and_custom_snooze_stale_cas(self):
        n=self.schedule(alarm(A,make_rule("daily",A,end={"kind":"count","value":2})))
        s=self.s.change_reminder(n.id,n.reminder_token,"snooze",value="2024-02-04T08:00:00Z",moment="2024-01-30T10:00:00Z")
        self.assertEqual(s.reminder,n.reminder);self.assertEqual(s.reminder_rule,n.reminder_rule)
        with self.assertRaises(ValueError):self.s.change_reminder(n.id,n.reminder_token,"skip")
        b=self.s.change_reminder(s.id,s.reminder_token,"skip",moment="2024-01-30T11:00:00Z")
        self.assertEqual(b.reminder_rule["recurrence"]["excluded"],["2024-01-30"])
        self.assertEqual(b.reminder_rule["slot"],"2024-01-31");self.assertIsNone(b.reminder_snoozed_until)
        t=self.s.change_reminder(b.id,b.reminder_token,"skip",moment="2024-01-30T12:00:00Z")
        self.assertTrue(t.reminded);self.assertEqual(t.reminder_rule["recurrence"]["excluded"],["2024-01-30","2024-01-31"])
        self.assertIsNone(t.reminder_problem)
        self.assertEqual(Store.validate_document(self.s.document()),[t])
    def test_exception_edit_preserves_pending_and_does_not_reactivate(self):
        n=self.schedule(alarm(A,make_rule("daily",A,end={"kind":"count","value":3})))
        a=self.s.change_reminder(n.id,n.reminder_token,"ack",moment="2024-01-30T10:00:00Z")
        r={**a.reminder_rule,"recurrence":with_exclusion(A,a.reminder_rule["recurrence"],A)}
        e=self.s.change_reminder(a.id,a.reminder_token,"exceptions",rule=r)
        self.assertEqual(e.reminder,a.reminder);self.assertEqual(e.reminder_generation,a.reminder_generation)
        end=self.s.change_reminder(e.id,e.reminder_token,"ack",moment="2024-02-05T00:00:00Z")
        self.assertTrue(end.reminded)
        restored={**end.reminder_rule,"recurrence":{**end.reminder_rule["recurrence"],"excluded":[]}}
        b=self.s.change_reminder(end.id,end.reminder_token,"exceptions",rule=restored)
        self.assertTrue(b.reminded);self.assertEqual(b.reminder,end.reminder)
    def test_calendar_exception_independence_and_rollback(self):
        n=self.schedule(alarm(A,make_rule("daily",A)))
        r=with_exclusion(A,n.calendar_repeat,A)
        x=self.s.set_calendar_date(n.id,n.state,n.calendar_date,n.calendar_date,r,n.calendar_repeat)
        self.assertFalse(occurs_on(A,x.calendar_repeat,A));self.assertEqual(x.reminder_token,n.reminder_token)
        with self.assertRaises(ValueError):self.s.set_calendar_date(n.id,n.state,n.calendar_date,n.calendar_date,None,n.calendar_repeat)
        with patch.object(self.s,"_put",side_effect=OSError("disk")),self.assertRaises(OSError):
            self.s.change_reminder(x.id,x.reminder_token,"skip",moment="2024-01-29T09:00:00Z")
        self.assertEqual(self.s.get(x.id),x)
    def test_backup_extended_and_recovery_both_destinations(self):
        r=make_rule("weekly",A,2,[1,3,5],end={"kind":"count","value":7})
        n=self.schedule(alarm(A,r))
        ext=self.root/"custom";ext.mkdir();owner=profile_id(self.s.path.parent)
        for i,repo in enumerate((Repository(default_destination(self.s.path.parent),owner),Repository(choose_destination(ext),owner))):
            p=repo.run(self.s.path,manual=True)
            self.assertEqual(p.latest["schema"],11);self.assertEqual(verify_bundle(p.path)[1],[n])
            self.assertEqual(repo.verify(repo.catalogue()[0])[1],[n])
            temp=self.root/f"recovered-{i}";recover_notes(verify_bundle(p.path)[1],temp)
            s=Store(temp/"notes.sqlite3")
            try:self.assertEqual(s.all(),[n])
            finally:s.close()
    def test_actual_schema9_wire_projection_fingerprint_and_upgrade(self):
        n=self.new();old=asdict(n);old.pop("due_repeat")
        old["calendar_repeat"]="monthly";old["reminder_rule"]={"repeat":"daily","anchor":"2024-01-30T09:00","zone":"UTC"}
        old["reminder"]="2024-01-30T09:00:00.000000+00:00";old["reminder_generation"]=str(uuid.uuid4())
        old["reminder_snoozed_until"]="2024-02-01T09:00:00.000000+00:00"
        doc=self.s.document();doc.update(schema=9,notes=[old]);doc.pop("folder_groups");doc["folders"]=[{"id":f["id"],"name":f["name"]} for f in doc["folders"]]
        owner=profile_id(self.s.path.parent);repo=Repository(default_destination(self.s.path.parent),owner)
        raw=encode(doc);meta={"format":"mosayq-pad-recovery","version":1,"id":str(uuid.uuid4()),"profile":owner,"origin":"automatic","created":doc["exported"],"app_version":"0.1.9","schema":9,"count":1,"length":len(raw),"sha256":digest(raw),"fingerprint":digest(encode({"schema":9,"palette":doc["palette"],"folders":doc["folders"],"notes":[old]}))}
        path=repo.destination.path/bundle_name(meta);path.mkdir();(path/"notes.json").write_bytes(raw);(path/"manifest.json").write_bytes(encode(meta))
        verified=verify_bundle(path)[1][0];self.assertEqual(verified.reminder_rule["recurrence"],make_rule("daily",A))
        self.s.close();db=sqlite3.connect(self.root/"live"/"notes.sqlite3")
        with db:
            db.execute("DROP TABLE folder_details");db.execute("PRAGMA user_version=9");db.execute("UPDATE notes SET payload=? WHERE id=?",(json.dumps(old),n.id))
        db.close();self.s=Store(self.root/"live"/"notes.sqlite3")
        self.assertEqual(self.s.migration_source_version,9);self.assertTrue(self.s.migration_snapshot.is_file());self.assertEqual(self.s.all(),[verified])
        with self.assertRaises(ValueError):repo.delete(repo.catalogue()[0])
        self.assertEqual((path/"notes.json").read_bytes(),raw)
    def test_schema10_strict_wire_and_new_draft(self):
        n=self.new();doc=self.s.document()
        bad=deepcopy(doc);bad["notes"][0]["calendar_repeat"]="monthly"
        with self.assertRaises(ValueError):Store.validate_document(bad)
        j=DraftJournal(self.s.path.parent);draft=replace(n,body="edited",calendar_repeat=make_rule("daily",A,2))
        j.write(n,draft,"");base,loaded,*_=j.read();self.assertEqual(loaded,draft)
        self.assertEqual(self.s.get(n.id),n)

class ExtendedGUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=W.QApplication.instance() or W.QApplication([])
    def setUp(self):
        self.tmp=TemporaryDirectory();self.root=Path(self.tmp.name);self.s=Store(self.root/"notes.sqlite3")
        self.settings=C.QSettings(str(self.root/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
        self.settings.setValue("backups/frequency","off");self.w=MainWindow(self.s,self.settings);self.w.resize(1280,850);self.w.show();self.app.processEvents()
    def tearDown(self):self.w.close();self.w.deleteLater();self.app.processEvents();self.s.close();self.tmp.cleanup()
    def test_custom_ordinal_and_calendar_dialog(self):
        d=DateDialog(self.w,"2024-01-30")
        d.repeat.setCurrentIndex(d.repeat.findData("custom"));r=d.recurrence
        r.frequency.setCurrentIndex(r.frequency.findData("monthly"));r.interval.setValue(2)
        r.month_mode.setCurrentIndex(r.month_mode.findData("ordinal"));r.ordinal.setCurrentIndex(r.ordinal.findData(-1));r.weekday.setCurrentIndex(r.weekday.findData(5))
        r.end.setCurrentIndex(r.end.findData("count"));r.count.setValue(4)
        d.done_date();self.assertEqual(d.result_repeat,make_rule("monthly",A,2,month_mode="ordinal",ordinal=-1,weekday=5,end={"kind":"count","value":4}))
    def test_all_day_unchanged_and_notification_setting(self):
        n=self.s.save(replace(Note.new(),title="test"))
        d=ReminderDialog(self.w,n);d.zone_name="UTC";d.set_wall(datetime(2024,1,30,18))
        d.kind.setCurrentIndex(d.kind.findData("all-day"));d.repeat.setCurrentIndex(d.repeat.findData("weekdays"))
        d.done_schedule();self.assertEqual(d.rule_value["kind"],"all-day");self.assertEqual(d.rule_value["anchor"],"2024-01-30")
        saved=self.s.change_reminder(n.id,n.reminder_token,"schedule",value=d.result,rule=d.rule_value)
        unchanged=ReminderDialog(self.w,saved);unchanged.done_schedule();self.assertEqual(unchanged.action,"unchanged")
        self.assertEqual(unchanged.rule_value,saved.reminder_rule)
        snooze=SnoozeDialog(self.w,saved);snooze.choice.setCurrentIndex(snooze.choice.findData(1440));snooze.done_snooze();self.assertEqual(snooze.minutes,1440)
        self.w.desktop_notifications=False
        with patch.object(self.w,"tray",None):
            self.w.check_reminders()
        self.assertFalse(self.w.due_button.isHidden())
    def test_calendar_exclusion_marker_and_search_type(self):
        r=make_rule("daily",A,end={"kind":"count","value":4});r=with_exclusion(A,r,date(2024,1,31))
        n=self.s.save(replace(Note.new(),title="Match",calendar_date=A.isoformat(),calendar_repeat=r))
        self.w.select_view("calendar");self.w.search.setText("Match");self.w.filter_changed()
        self.w.change_calendar_day("2024-01-31");self.assertEqual(self.w.notes.count(),0)
        self.w.change_calendar_day("2024-02-01");self.assertEqual(self.w.notes.count(),1)
        self.assertEqual(self.w.notes.item(0).data(ROLE).id,n.id)
