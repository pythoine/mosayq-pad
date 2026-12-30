"""0.1.4 retained non-protection corrections: reproduce audited failures on isolated real profiles."""
from dataclasses import asdict, replace
from datetime import datetime, timezone, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zoneinfo import ZoneInfoNotFoundError
import os
import time
import threading

from mosayq_pad import app as a
from mosayq_pad.backups import Repository, default_destination, profile_id, BackupError, CapacityError, verify_bundle, recover_notes, fingerprint, snapshot, Directory, Cancelled
from mosayq_pad.backup_ui import BackupManager, Policy
from mosayq_pad.storage import Note, Store
from mosayq_pad.recurrence import stamp
from mosayq_pad.qt import QtCore as C, QtGui as G, QtWidgets as W, enum
T=datetime(2026,12,20,9,tzinfo=timezone.utc)
RULE={"repeat":"daily","anchor":"2026-12-20T09:00","zone":"Europe/London"}
SECRET="PRIVATE-0.1.3-TEST"

class StoreCorrections(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.path=Path(self.tmp.name)
        self.store=Store(self.path/"profile"/"notes.sqlite3")
    def tearDown(self):
        self.store.close();self.tmp.cleanup()
    def repo(self):
        return Repository(default_destination(self.store.path.parent),profile_id(self.store.path.parent))
    def scheduled(self):
        n=self.store.save(Note.new())
        return self.store.change_reminder(n.id,n.reminder_token,"schedule",value=stamp(T),rule=RULE)
    def test_retention_deferred_for_failed_stage_or_root_and_unsupported(self):
        s=self.store;repo=self.repo();n=s.save(Note.new())
        for i in range(5):
            n=s.save(replace(n,body=str(i)));repo.run(s.path,moment=T+timedelta(days=i),retention=5)
        for i,statuses in enumerate(((False,True),(True,False),(None,None)),5):
            prior={e.path for e in repo.catalogue()}
            n=s.save(replace(n,body=str(i)))
            with patch("mosayq_pad.backups.sync_dir",side_effect=statuses):
                result=repo.run(s.path,moment=T+timedelta(days=i),retention=5)
            self.assertIn("retention deferred",result.message)
            self.assertTrue(prior < {e.path for e in repo.catalogue()})
        n=s.save(replace(n,body="confirmed"))
        result=repo.run(s.path,moment=T+timedelta(days=9),retention=5)
        self.assertEqual(len(repo.catalogue()),5)
        self.assertTrue(result.path.exists())
    def test_uncertain_safety_point_does_not_delete(self):
        s=self.store;n=s.save(replace(Note.new(),state="trashed"))
        self.repo()
        with patch("mosayq_pad.backups.sync_dir",return_value=False),self.assertRaises(BackupError):
            s.delete(n.id)
        self.assertEqual(s.get(n.id),n)
    def test_capacity_message_and_exact_boundary(self):
        s=self.store;n=s.save(replace(Note.new(),body="A"*8192,state="trashed"))
        self.repo()
        with patch("mosayq_pad.backups.MAX_IMPORT",4096),self.assertRaises(CapacityError) as err:
            s.delete(n.id)
        self.assertIn("4,096-byte limit",str(err.exception));self.assertIn("Partial exports are not full recovery",str(err.exception))
        self.assertEqual(s.get(n.id),n)
        raw,_=snapshot(s.path,T)
        with patch("mosayq_pad.backups.MAX_IMPORT",len(raw)):
            self.assertEqual(snapshot(s.path,T)[0],raw)
        with patch("mosayq_pad.backups.MAX_IMPORT",len(raw)-1),self.assertRaises(CapacityError) as err:
            snapshot(s.path,T)
        self.assertIn("Serialized backup",str(err.exception))
    def test_unavailable_timezone_does_not_block_database_backup_or_recovery(self):
        s=self.store;n=self.scheduled();ordinary=s.save(replace(Note.new(),body="Ordinary"))
        result=self.repo().run(s.path,manual=True);before=verify_bundle(result.path)
        with patch("mosayq_pad.recurrence.ZoneInfo",side_effect=ZoneInfoNotFoundError("fixture")):
            s.close();self.store=s=Store(s.path)
            self.assertEqual(s.get(n.id),n);self.assertEqual(s.get(ordinary.id),ordinary)
            self.assertTrue(s.get(n.id).reminder_problem);self.assertFalse(s.get(n.id).is_due(stamp(T)))
            self.assertEqual(s.due(stamp(T)),[])
            self.assertEqual(verify_bundle(result.path)[2],before[2])
            self.assertEqual(fingerprint(snapshot(s.path)[1]),fingerprint(before[1]))
            self.assertEqual(recover_notes(before[1],self.path/"recovered"),2)
            copy=Store(self.path/"recovered"/"notes.sqlite3")
            try:self.assertEqual(copy.get(n.id),n)
            finally:copy.close()
            with self.assertRaises(ValueError):s.change_reminder(n.id,n.reminder_token,"ack",moment=stamp(T))
            changed=s.save(replace(n,body="Edited while zone unavailable"))
            self.assertEqual(changed.reminder_token,n.reminder_token)
            with self.assertRaises(ValueError):s.change_reminder(changed.id,changed.reminder_token,"schedule",value=stamp(T),rule=RULE)
            self.assertIsNone(s.change_reminder(changed.id,changed.reminder_token,"schedule").reminder)
    def test_rule_disagreement_and_strict_structural_validation(self):
        s=self.store;n=self.scheduled()
        with patch("mosayq_pad.recurrence.valid_nominal",return_value=False),patch("mosayq_pad.storage.valid_nominal",return_value=False):
            self.assertEqual(s.get(n.id),n);self.assertFalse(s.get(n.id).is_due(stamp(T)))
            with self.assertRaises(ValueError):Note.from_dict(asdict(n))
            self.assertEqual(Note.from_dict(asdict(n),stored=True),n)
        with self.assertRaises(ValueError):Note.from_dict(asdict(replace(n,reminder_rule={**RULE,"zone":"../bad"})),stored=True)
    def test_safe_cancellation_during_slow_staging_write(self):
        s=self.store;s.save(replace(Note.new(),body="Old"));repo=self.repo();old=repo.run(s.path,manual=True)
        s.save(replace(Note.new(),body="New"));cancel=threading.Event()
        original=Directory.write
        def write(d,name,data):
            original(d,name,data)
            if name=="notes.json":time.sleep(.05);cancel.set()
        with patch.object(Directory,"write",write),self.assertRaises(Cancelled):repo.run(s.path,manual=True,cancel=cancel)
        self.assertEqual([e.path for e in repo.catalogue()],[old.path])
        self.assertFalse(any(p.name.startswith(".staging-") for p in repo.destination.path.iterdir()))
        verify_bundle(old.path)

class GuiCorrections(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=W.QApplication.instance() or W.QApplication([])

    def setUp(self):
        self.tmp=TemporaryDirectory();self.path=Path(self.tmp.name)
        self.store=Store(self.path/"notes.sqlite3")
        settings=C.QSettings(str(self.path/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
        settings.setValue("backups/frequency","off")
        self.w=a.MainWindow(self.store,settings);self.w.show();self.app.processEvents()
        self.w.error=lambda title,msg:self.fail(f"{title}: {msg}")
    def tearDown(self):
        w=self.w
        w.editing=False;w.dirty=False;w.journal_blocked=False
        self.assertTrue(w.close());w.deleteLater();self.app.processEvents()
        self.store.close();self.tmp.cleanup()
    def test_noop_recurrence_ack_snooze_and_one_time(self):
        s=self.store;n=s.save(Note.new())
        n=s.change_reminder(n.id,n.reminder_token,"schedule",value=stamp(T),rule=RULE)
        n=s.change_reminder(n.id,n.reminder_token,"ack",moment=stamp(T))
        n=s.change_reminder(n.id,n.reminder_token,"snooze",minutes=30,moment=stamp(T+timedelta(days=1)))
        for i in range(2):
            d=a.ReminderDialog(self.w,n);d.done_schedule()
            self.assertEqual(d.action,"unchanged");self.assertEqual(s.change_reminder(n.id,n.reminder_token,d.action,value=d.value(),rule=d.rule_value),n)
            d.deleteLater()
            n=s.change_reminder(n.id,n.reminder_token,"schedule",value=stamp(T))
            n=s.change_reminder(n.id,n.reminder_token,"ack",moment=stamp(T))
        d=a.ReminderDialog(self.w,n);d.reschedule()
        self.assertEqual(d.action,"schedule");d.deleteLater()
    def test_stale_worker_result_cannot_override_failed_verification(self):
        s=self.store;s.save(replace(Note.new(),body="Known-good backup"))
        repo=Repository(default_destination(s.path.parent),profile_id(s.path.parent));r=repo.run(s.path,manual=True)
        self.w.backups.last=r
        d=BackupManager(self.w)
        try:
            d.table.selectRow(0);self.assertIn("Last verified",d.table.item(0,4).text())
            p=r.path/"notes.json";raw=p.read_bytes();p.write_bytes(raw.replace(b"Known-good",b"Known-bad!"))
            d.refresh();self.assertIn("Changed",d.table.item(0,4).text())
            errors=[];d.error=lambda *args:errors.append(args)
            d.verify();self.assertTrue(errors);self.assertIn("Failed",d.table.item(0,4).text())
            d.refresh();self.assertIn("Failed",d.table.item(0,4).text())
            p.write_bytes(raw);d.refresh();self.assertIn("Failed",d.table.item(0,4).text())
            d.verify();self.assertIn("Last verified",d.table.item(0,4).text())
        finally:d.close();d.deleteLater()
    def test_slow_verification_keeps_event_loop_alive(self):
        s=self.store;s.save(replace(Note.new(),body="Sample"))
        repo=Repository(default_destination(s.path.parent),profile_id(s.path.parent));r=repo.run(s.path,manual=True)
        self.w.backups.last=r;d=BackupManager(self.w);d.table.selectRow(0)
        ticks=[];timer=C.QTimer();timer.timeout.connect(lambda:ticks.append(time.monotonic()));timer.start(20)
        actual=Repository.verify_observed
        def slow(*args,**kwargs):
            time.sleep(.25);return actual(*args,**kwargs)
        try:
            start=time.monotonic()
            with patch.object(Repository,"verify_observed",slow):d.verify()
            self.assertGreaterEqual(time.monotonic()-start,.25);self.assertGreaterEqual(len(ticks),3)
            self.assertIn("Last verified",d.table.item(0,4).text())
        finally:timer.stop();d.close();d.deleteLater()
    def test_slow_worker_stop_keeps_event_loop_alive(self):
        self.store.save(replace(Note.new(),body="Sample"))
        started=threading.Event();ticks=[]
        def slow_run(repo,*args,cancel=None,**kwargs):
            started.set();cancel.wait(2);time.sleep(.25);raise Cancelled("fixture")
        timer=C.QTimer();timer.timeout.connect(lambda:ticks.append(time.monotonic()));timer.start(20)
        try:
            with patch.object(Repository,"run",slow_run):
                self.assertTrue(self.w.backups.start(True));self.assertTrue(started.wait(2))
                self.w.backups.stop_job()
            self.assertFalse(self.w.backups.busy);self.assertGreaterEqual(len(ticks),3)
            self.assertEqual(Repository(default_destination(self.path),profile_id(self.path)).catalogue(),[])
        finally:timer.stop()

    def test_restore_safety_point_under_slow_io(self):
        s=self.store;old=s.save(replace(Note.new(),body="Before restore"))
        from mosayq_pad.storage import BackupNotes
        target=replace(Note.new(),body="Restored")
        ticks=[];timer=C.QTimer();timer.timeout.connect(lambda:ticks.append(time.monotonic()));timer.start(20)
        original=Directory.write
        def slow(d,name,data):
            if name=="notes.json":time.sleep(.25)
            return original(d,name,data)
        try:
            start=time.monotonic()
            with patch.object(Directory,"write",slow),patch("mosayq_pad.app.confirm",return_value=True):
                self.assertTrue(self.w.restore_validated(BackupNotes([target],s.palette)))
            elapsed=time.monotonic()-start
            self.assertGreaterEqual(elapsed,.25)
            self.assertEqual(s.all(),[target]);self.assertEqual(verify_bundle(s.last_safety_point)[1],[old])
            print(f"Slow restore: {elapsed:.3f}s, {len(ticks)} GUI timer ticks during synchronous safety/restore transaction; deferred architecture.",flush=True)
        finally:timer.stop()

    def test_diagnosis_distinguishes_io_and_corruption_without_private_data(self):
        text=a.failure_message("Open database",OSError(9,SECRET))
        self.assertIn("code 9",text);self.assertNotIn(SECRET,text);self.assertNotIn("recover",text)
        text=a.failure_message("Open database",ValueError("Invalid note record "+SECRET))
        self.assertIn("recover",text);self.assertNotIn(SECRET,text)
