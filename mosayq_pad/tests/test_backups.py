"""Offline backup qualification: real snapshots and injected failure boundaries."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from dataclasses import replace
from datetime import datetime,timezone,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json
import sqlite3
import threading
import time
import uuid
from mosayq_pad import VERSION
from mosayq_pad.storage import Store,Note,COLORS,new_item,now,recover_to_new_dir
from mosayq_pad.backups import (Repository,Destination,BackupError,Cancelled,default_destination,choose_destination,
    profile_id,clock,verify_bundle,snapshot,capture,recover_notes,encode,metadata,MANIFEST,PAYLOAD,MAX_IMPORT,Directory)
from mosayq_pad.qt import QtCore as C,QtWidgets as W,QtGui as G,enum
from mosayq_pad.app import MainWindow
from mosayq_pad.backup_ui import BackupManager,Policy
from mosayq_pad.safety import guard_export

T=datetime(2026,12,27,12,tzinfo=timezone.utc)

class RepositoryTests(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.root=Path(self.tmp.name)
        self.profile=self.root/"profile"
        self.store=Store(self.profile/"notes.sqlite3")
        self.owner=profile_id(self.profile)
        self.repo=Repository(default_destination(self.profile),self.owner)
    def tearDown(self):
        self.store.close();self.tmp.cleanup()
    def note(self,**kw):return self.store.save(replace(Note.new(),body="First line",**kw))
    def run_auto(self,when=T,**kw):return self.repo.run(self.store.path,moment=when,**kw)
    def test_empty_first_save_due_unchanged_and_modified_timestamp(self):
        self.assertEqual(self.run_auto().status,"empty")
        n=self.note()
        result=self.run_auto()
        self.assertEqual(result.status,"created");self.assertEqual(self.store.get(n.id),n)
        self.assertEqual(self.run_auto(T+timedelta(hours=23)).status,"not-due")
        self.assertEqual(self.run_auto(T+timedelta(days=1)).status,"unchanged")
        self.assertEqual(len(self.repo.catalogue()),1)
        n=self.store.save(replace(n,pinned=True))
        self.assertEqual(self.run_auto(T+timedelta(days=1)).status,"created")
        self.assertEqual(self.store.get(n.id),n)
    def test_manual_when_off_and_no_unchanged_prune(self):
        self.note()
        self.assertEqual(self.run_auto(frequency="off").status,"off")
        self.assertEqual(self.run_auto(frequency="off",manual=True).status,"created")
        self.assertEqual(self.run_auto(frequency="off",manual=True).status,"created")
        self.assertEqual(len(self.repo.catalogue()),2)
        self.assertTrue(all(e.meta["origin"]=="manual" for e in self.repo.catalogue()))
    def test_clock_backwards_and_empty_after_delete(self):
        n=self.note(state="trashed");first=self.run_auto()
        self.assertEqual(self.run_auto(T-timedelta(days=1)).status,"unchanged")
        self.store.delete(n.id)
        later=clock()+timedelta(days=2)
        self.assertEqual(self.run_auto(later).status,"created")
        latest=self.repo.catalogue()[0]
        self.assertEqual(verify_bundle(latest.path)[0]["count"],0)
        self.assertTrue(first.path.exists())
    def test_retention_only_verified_own_automatic(self):
        n=self.note()
        manual=self.run_auto(manual=True).path
        for i in range(7):
            n=self.store.save(replace(n,body=str(i)))
            self.run_auto(T+timedelta(days=i+1),retention=5)
        self.assertEqual(sum(e.meta["origin"]=="automatic" for e in self.repo.catalogue()),5)
        self.assertTrue(manual.exists())
        n=self.store.save(replace(n,state="trashed"));self.store.delete(n.id)
        protected=self.store.last_safety_point
        # Foreign recovery point, corrupt auto, unmanaged directory.
        n=self.note();payload,notes=snapshot(self.store.path,T+timedelta(days=20))
        foreign=Repository(self.repo.destination,str(uuid.uuid4())).create(payload,notes,"automatic",T+timedelta(days=20))[0]
        first=self.repo.catalogue()[-1]
        automatic=next(e for e in self.repo.catalogue() if e.meta["origin"]=="automatic" and e.meta["profile"]==self.owner)
        (automatic.path/PAYLOAD).write_text("bad",encoding="utf-8")
        unknown=self.repo.destination.path/"unmanaged";unknown.mkdir()
        self.run_auto(clock()+timedelta(days=10),retention=5)
        self.assertTrue(protected.exists() and manual.exists() and foreign.exists() and unknown.exists() and automatic.path.exists())
        with self.assertRaises(ValueError):self.repo.delete(next(e for e in self.repo.catalogue() if e.path==foreign))
    def test_retention_failure_never_prunes_prior_points(self):
        n=self.note()
        for i in range(6):
            n=self.store.save(replace(n,body=str(i)))
            self.run_auto(T+timedelta(days=i),retention=0)
        original={e.path for e in self.repo.catalogue()}
        n=self.store.save(replace(n,body="changed"))
        with patch.object(Repository,"create",side_effect=OSError("injected disk failure")),self.assertRaises(OSError):
            self.run_auto(T+timedelta(days=10),retention=5)
        self.assertEqual({e.path for e in self.repo.catalogue()},original)
        with patch.object(Repository,"delete",side_effect=OSError("injected prune failure")):
            result=self.run_auto(T+timedelta(days=10),retention=5)
        self.assertIn("retention incomplete",result.message)
        self.assertTrue(original.issubset({e.path for e in self.repo.catalogue()}))
    def test_corruption_checksum_and_alias_and_manifest(self):
        self.note();r=self.run_auto();p=r.path
        original=(p/PAYLOAD).read_bytes()
        (p/PAYLOAD).write_bytes(original+b" ")
        with self.assertRaises(ValueError):verify_bundle(p)
        (p/PAYLOAD).write_bytes(original)
        alias=self.root/"alias.json";os.link(p/PAYLOAD,alias)
        with self.assertRaises(ValueError):verify_bundle(p)
        with self.assertRaises(ValueError):self.store.export(alias)
        alias.unlink()
        original_manifest=(p/MANIFEST).read_bytes()
        (p/MANIFEST).write_text('{"format":"bad"}')
        self.assertIsNone(self.repo.catalogue()[0].meta)
        (p/MANIFEST).write_bytes(original_manifest)
        self.assertEqual(Store.read_document(p/PAYLOAD),self.store.all())
        with self.assertRaises(ValueError):self.store.export(p/PAYLOAD)
        with self.assertRaises(ValueError):self.store.export(p/"extra.json")
    def test_external_identity_no_fallback_and_reconnect(self):
        ext=self.root/"drive";ext.mkdir()
        destination=choose_destination(ext);r=Repository(destination,self.owner)
        self.note();created=r.run(self.store.path,moment=T)
        hidden=self.root/"removed";ext.rename(hidden)
        with self.assertRaises(OSError):r.run(self.store.path,moment=T+timedelta(days=1))
        ext.mkdir();(ext/destination.path.name).mkdir()
        with self.assertRaises(BackupError):r.run(self.store.path,moment=T+timedelta(days=1))
        (ext/destination.path.name).rmdir();ext.rmdir();hidden.rename(ext)
        self.assertEqual(r.run(self.store.path,moment=T+timedelta(days=1)).status,"unchanged")
        self.assertTrue(created.path.exists());self.assertEqual(self.repo.catalogue(),[])
    def test_cancel_publication_and_failed_write_leave_last_good(self):
        self.note();good=self.run_auto().path
        event=threading.Event();event.set()
        with self.assertRaises(Cancelled):self.run_auto(T+timedelta(days=2),cancel=event)
        self.note()
        original=Directory.write
        def broken(d,name,data):
            if name==MANIFEST:raise OSError("injected full disk")
            return original(d,name,data)
        with patch.object(Directory,"write",broken),self.assertRaises(OSError):
            self.run_auto(T+timedelta(days=2))
        self.assertEqual([e.path for e in self.repo.catalogue()],[good])
        self.assertFalse(any(p.name.startswith(".staging-") for p in self.repo.destination.path.iterdir()))
    def test_size_limit_and_future_manifest(self):
        self.note()
        with patch("mosayq_pad.backups.MAX_IMPORT",10),self.assertRaises(BackupError):self.run_auto()
        self.assertEqual(self.repo.catalogue(),[])
        r=self.run_auto()
        doc=json.loads((r.path/MANIFEST).read_text());doc["version"]=2
        (r.path/MANIFEST).write_bytes(encode(doc))
        self.assertEqual(self.repo.catalogue()[0].status,"Invalid / unsupported")
    def test_all_destructive_paths_fail_closed(self):
        a=self.note(state="trashed");b=self.note(state="trashed")
        before=self.store.all()
        with patch("mosayq_pad.backups.safety_point",side_effect=OSError("disk full")):
            for action in (lambda:self.store.delete(a.id),lambda:self.store.empty_trash(),
                           lambda:self.store.batch([a.id,b.id],"delete"),
                           lambda:self.store.import_notes([],restore=True)):
                with self.assertRaises(OSError):action()
                self.assertEqual(self.store.all(),before)
        self.assertEqual(self.store.batch([a.id,b.id],"delete"),2)
        safety=self.store.last_safety_point
        self.assertEqual({n.id:n for n in verify_bundle(safety)[1]},{n.id:n for n in before})
        self.assertEqual(self.store.all(),[])
    def test_stale_expected_and_failed_transaction(self):
        n=self.note(state="trashed")
        newer=self.store.save(replace(n,body="Newer"))
        with self.assertRaises(ValueError):self.store.delete(n.id,expected=n)
        with self.assertRaises(ValueError):self.store.empty_trash(expected=[n])
        with self.assertRaises(ValueError):self.store.batch([n.id],"delete",expected=[n])
        with patch.object(Store,"_put",side_effect=OSError("commit fault")),self.assertRaises(OSError):
            self.store.import_notes([replace(n,body="Restored")],restore=True)
        self.assertEqual(self.store.get(n.id),newer)
        self.assertEqual(verify_bundle(self.store.last_safety_point)[1],[newer])
    def test_restore_undo_and_recover_new_folder(self):
        n=self.note();r=self.run_auto();prior=verify_bundle(r.path)[1]
        changed=self.store.save(replace(n,body="Changed"))
        self.store.import_notes(prior,restore=True);safety=self.store.last_safety_point
        self.assertEqual(self.store.get(n.id),n)
        self.store.import_notes(verify_bundle(safety)[1],restore=True)
        self.assertEqual(self.store.get(n.id),changed)
        dest=self.root/"new"/"profile"
        self.assertEqual(recover_notes(prior,dest,self.profile),1)
        rec=Store(dest/"notes.sqlite3")
        try:self.assertEqual(rec.all(),prior)
        finally:rec.close()
        for bad in (self.profile,self.profile/"nested",dest,self.repo.destination.path/"nested"):
            with self.assertRaises(ValueError if bad not in (self.profile,dest) else FileExistsError):recover_notes(prior,bad,self.profile)
    def test_export_guards_every_historical_snapshot(self):
        for name in ("before-schema2-one.sqlite3","before-schema3-two.sqlite3","before-schema4-three.sqlite3","before-schema5-four.sqlite3","before-restore-one.json","before-delete-one.json","retained-draft-one.json","backup-profile.json"):
            path=self.profile/name
            if not path.exists():path.write_bytes(b"protected")
            data=path.read_bytes()
            with self.assertRaises(ValueError):self.store.export(path)
            self.assertEqual(path.read_bytes(),data)
    def test_read_transaction_snapshot_during_concurrent_write(self):
        n=self.note()
        conn=sqlite3.connect(self.store.path)
        try:
            conn.execute("BEGIN")
            conn.execute("SELECT count(*) FROM notes").fetchone()
            self.store.save(replace(n,body="New committed text"))
            payload,notes=capture(conn,T)
            self.assertEqual(notes,[n])
            self.assertEqual(snapshot(self.store.path,T)[1][0].body,"New committed text")
        finally:conn.close()
    def test_atomic_no_clobber_publication_and_recovery_failure(self):
        n=self.note();r=self.run_auto();old=r.path
        with patch("mosayq_pad.backups.rename_unique",side_effect=FileExistsError("collision")),self.assertRaises(FileExistsError):
            self.run_auto(manual=True)
        self.assertTrue(old.exists());self.assertEqual(len(self.repo.catalogue()),1)
        dest=self.root/"failed-recovered"
        notes=verify_bundle(old)[1]
        with patch.object(Store,"_put",side_effect=OSError("write error")),self.assertRaises(OSError):
            recover_notes(notes,dest)
        self.assertFalse(dest.exists())
    def test_delete_owned_verified_only(self):
        self.note();r=self.run_auto();entry=self.repo.catalogue()[0]
        self.repo.delete(entry)
        self.assertFalse(r.path.exists());self.assertEqual(self.repo.catalogue(),[])

class BackupGuiTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=W.QApplication.instance() or W.QApplication([])

    def setUp(self):
        self.tmp=TemporaryDirectory();self.root=Path(self.tmp.name)
        self.store=Store(self.root/"notes.sqlite3")
        self.settings=C.QSettings(str(self.root/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
        self.w=MainWindow(self.store,self.settings);self.w.show();self.app.processEvents()
    def tearDown(self):
        self.w.close();self.w.deleteLater();self.app.processEvents();self.store.close();self.tmp.cleanup()
    def wait(self):
        end=time.monotonic()+8
        while self.w.backups.busy and time.monotonic()<end:
            self.app.processEvents();time.sleep(.01)
        self.app.processEvents()
        self.assertFalse(self.w.backups.busy)
    def test_auto_worker_no_pending_item_finalization_and_manual(self):
        w=self.w;w.create("checklist");w.editor.item_input.setText("Pending")
        self.assertTrue(w.backups.start());self.wait()
        self.assertEqual(w.editor.item_input.text(),"Pending");self.assertEqual(self.store.all(),[])
        self.assertEqual(w.backups.last.status,"empty")
        self.assertTrue(w.flush())
        self.assertTrue(w.backups.start());self.assertFalse(w.backups.start());self.wait()
        self.assertEqual(w.backups.last.status,"created")
        w.backups.set_policy(Policy("off",14))
        self.assertFalse(w.backups.start())
        self.assertTrue(w.backups.start(True));self.wait()
        self.assertEqual(w.backups.last.latest["origin"],"manual")
    def test_manager_catalogue_and_restore_due_no_barrage(self):
        w=self.w;w.create("text");w.editor.body.setPlainText("Before");w.flush()
        w.backups.start(True);self.wait()
        d=BackupManager(w);d.show();self.app.processEvents()
        self.assertEqual(d.table.rowCount(),1)
        d.table.selectRow(0);e,notes,created,_=d.verified_selection()
        self.assertEqual(notes[0].display_title,"Before")
        w.editor.body.setPlainText("Changed");w.flush()
        with patch("mosayq_pad.app.confirm",return_value=True):
            self.assertTrue(w.restore_validated(notes,created))
        self.assertEqual(self.store.all()[0].display_title,"Before")
        self.assertTrue(self.store.last_safety_point.exists())
        d.close();d.deleteLater();self.app.processEvents()
    def test_worker_failure_nonmodal_and_policy_persistence(self):
        w=self.w
        w.backups.set_policy(Policy("daily",5,Destination(self.root/"missing"/"Mosayq-Pad-Backups",1,1)))
        w.backups.start();self.wait()
        self.assertIsNotNone(w.backups.failure)
        self.assertFalse(w.backup_alert.isHidden())
        self.assertEqual(Policy.load(self.settings).retention,5)
        self.assertFalse((self.root/"backups").exists())
        w.backups.set_policy(Policy("off",14));self.assertTrue(w.backup_alert.isHidden())
