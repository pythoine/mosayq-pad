"""0.1.8: repeated enumeration, strict point integrity and policy retry."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase, skipUnless
from unittest.mock import patch
import time

from mosayq_pad.backups import (
    BackupError,Directory,Repository,MANIFEST,PAYLOAD,clock,
    default_destination,choose_destination,profile_id,verify_bundle,recover_notes
)
from mosayq_pad.storage import Store,Note
from mosayq_pad.app import MainWindow
from mosayq_pad.backup_ui import BackupManager,Policy
from mosayq_pad.qt import QtCore as C,QtWidgets as W,enum

class BackupReliability(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.root=Path(self.tmp.name);self.profile=self.root/"profile"
        self.store=Store(self.profile/"notes.sqlite3")
        self.note=self.store.save(replace(Note.new(),body="Synthetic recovery data"))
        self.repo=Repository(default_destination(self.profile),profile_id(self.profile))
    def tearDown(self):
        self.store.close();self.tmp.cleanup()

    @skipUnless(os.name=="posix","POSIX directory descriptors")
    def test_independent_directory_description_recovers_from_sticky_cursor(self):
        real_listdir=os.listdir
        def sticky(fd):
            # Inject an exhausted-cursor implementation of listdir(fd). The
            # counter is attached to the open description, not the fd number.
            if not isinstance(fd,int):return real_listdir(fd)
            if os.lseek(fd,0,os.SEEK_CUR)!=0:return []
            result=real_listdir(fd);os.lseek(fd,1,os.SEEK_SET)
            return result
        ext=self.root/"other";ext.mkdir()
        external=Repository(choose_destination(ext),self.repo.owner)
        with patch.object(os,"listdir",sticky):
            for i,repo in enumerate((self.repo,external)):
                moment=clock()+timedelta(days=i)
                a=repo.run(self.store.path,moment=moment)
                self.assertEqual(a.status,"created")
                self.assertEqual(repo.run(self.store.path,moment=moment+timedelta(hours=1)).status,"not-due")
                self.assertEqual(verify_bundle(a.path)[1],[self.note])
                b=repo.run(self.store.path,manual=True,moment=moment)
                self.assertEqual(len(repo.catalogue()),2)
                self.assertEqual(repo.verify(repo.catalogue()[0])[1],[self.note])
                recovered=self.root/f"recovered-{i}"
                self.assertEqual(recover_notes(verify_bundle(b.path)[1],recovered),1)
                separate=Store(recovered/"notes.sqlite3")
                try:self.assertEqual(separate.all(),[self.note])
                finally:separate.close()

    @skipUnless(os.name=="posix","POSIX directory descriptors")
    def test_own_cursor_untouched_and_no_descriptor_leak(self):
        with Directory(self.repo.destination.path) as d:
            # Independent open must not alter the pinned fd's existing cursor.
            os.lseek(d.fd,1,os.SEEK_SET)
            expected=os.lseek(d.fd,0,os.SEEK_CUR)
            proc=Path("/proc/self/fd")
            before=len(list(proc.iterdir())) if proc.is_dir() else None
            for _ in range(50):
                self.assertEqual(d.names(),[])
                self.assertEqual(os.lseek(d.fd,0,os.SEEK_CUR),expected)
            if before is not None:self.assertEqual(len(list(proc.iterdir())),before)
            with patch.object(os,"listdir",side_effect=OSError("injected read failure")):
                with self.assertRaises(OSError):d.names()
            if before is not None:self.assertEqual(len(list(proc.iterdir())),before)

    def test_replaced_directory_refusal(self):
        original=self.repo.destination.path
        with Directory(original) as d:
            original.rename(self.root/"moved")
            original.mkdir()
            with self.assertRaisesRegex(BackupError,"changed"):d.names()
        self.assertEqual(list(original.iterdir()),[])

    def test_missing_and_unexpected_files_are_not_ignored(self):
        good=self.repo.run(self.store.path,manual=True).path
        prior=(good/PAYLOAD).read_bytes()
        original_write=Directory.write
        def inject(d,name,data):
            original_write(d,name,data)
            if name==MANIFEST:
                (d.path/PAYLOAD).unlink()
                (d.path/".unexpected").write_text("foreign")
        with patch.object(Directory,"write",inject):
            with self.assertRaises(BackupError) as raised:
                self.repo.run(self.store.path,manual=True)
        message=str(raised.exception)
        self.assertIn("staging",message);self.assertIn("missing: 'notes.json'",message)
        self.assertIn("unexpected: '.unexpected'",message)
        pending=next(self.repo.destination.path.glob(".staging-*"))
        self.assertEqual((pending/".unexpected").read_text(),"foreign")
        self.assertEqual(verify_bundle(good)[2],prior)
        (good/".foreign").write_text("foreign")
        with self.assertRaisesRegex(BackupError,"published recovery point.*unexpected: '.foreign'"):verify_bundle(good)
        entry=self.repo.catalogue()[0]
        self.assertEqual(entry.status,"Invalid / unsupported")
        self.assertIn("'.foreign'",entry.detail)
        (good/".foreign").unlink()
        (good/MANIFEST).unlink()
        self.assertIn("missing: 'manifest.json'",self.repo.catalogue()[0].detail)

    def test_published_point_failure_preserves_previous_point(self):
        good=self.repo.run(self.store.path,manual=True).path
        original_publish=Directory.publish
        def inject(d,stage,name):
            original_publish(d,stage,name)
            if stage.startswith(".staging-"):
                (d.path/name/".unrelated").write_text("foreign")
        with patch.object(Directory,"publish",inject):
            with self.assertRaisesRegex(BackupError,"published recovery point.*'.unrelated'"):
                self.repo.run(self.store.path,manual=True)
        self.assertEqual(verify_bundle(good)[1],[self.note])
        invalid=next(e for e in self.repo.catalogue() if not e.meta)
        self.assertTrue((invalid.path/".unrelated").is_file())
        self.assertIn("'.unrelated'",invalid.detail)

    def test_retry_bypasses_healthy_due_check_but_off_stays_off(self):
        moment=clock()
        first=self.repo.run(self.store.path,moment=moment)
        self.assertEqual(self.repo.run(self.store.path,moment=moment).status,"not-due")
        second=self.repo.run(self.store.path,moment=moment,retry=True)
        self.assertEqual(second.status,"created");self.assertNotEqual(first.path,second.path)
        self.assertEqual(self.repo.run(self.store.path,frequency="off",retry=True).status,"off")
        self.assertEqual(len(self.repo.catalogue()),2)

    def test_automatic_retention_and_manual_protection(self):
        moment=clock()
        manual=self.repo.run(self.store.path,manual=True,moment=moment).path
        for i in range(8):
            self.store.save(replace(self.note,body=f"Revision {i}"))
            result=self.repo.run(self.store.path,moment=moment+timedelta(days=i+1),retention=5)
            self.assertEqual(result.status,"created")
            self.assertIsNone(result.warning)
        entries=self.repo.catalogue()
        self.assertEqual(len(entries),6)
        self.assertTrue(manual.is_dir())
        for e in entries:self.repo.verify(e)

class BackupPolicyReliability(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=W.QApplication.instance() or W.QApplication([])
    def setUp(self):
        self.tmp=TemporaryDirectory();self.root=Path(self.tmp.name)
        self.store=Store(self.root/"notes.sqlite3")
        self.settings=C.QSettings(str(self.root/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
        self.w=MainWindow(self.store,self.settings);self.w.show();self.app.processEvents()
        self.c=self.w.backups
        self.c.debounce.stop();self.c.periodic.stop()
        self.note=self.store.save(replace(Note.new(),body="Synthetic backup test"))
        self.d=BackupManager(self.w);self.d.show();self.app.processEvents()
    def tearDown(self):
        self.d.close();self.d.deleteLater()
        self.w.close();self.w.deleteLater();self.app.processEvents();self.store.close();self.tmp.cleanup()
    def wait(self):
        until=time.monotonic()+8
        while self.c.busy and time.monotonic()<until:
            self.app.processEvents();time.sleep(.01)
        self.app.processEvents();self.assertFalse(self.c.busy)

    def test_apply_policy_retries_real_error_and_clears_after_success(self):
        original_write=Directory.write
        def injected(d,name,data):
            original_write(d,name,data)
            if name==MANIFEST:(d.path/".extra").write_text("external")
        with patch.object(Directory,"write",injected):
            self.d.apply_policy();self.assertTrue(self.c.busy);self.wait()
            self.assertIn("staging",self.c.failure);self.assertIn("'.extra'",self.d.status.text())
            self.assertFalse(self.w.backup_alert.isHidden())
            self.d.apply_policy();self.assertTrue(self.c.busy)
            self.assertFalse(self.w.backup_alert.isHidden())
            self.wait();self.assertIn("'.extra'",self.c.failure)
        started=Event();release=Event()
        def slow(d,name,data):
            if name==MANIFEST:
                started.set()
                if not release.wait(5):raise OSError("test timed out")
            original_write(d,name,data)
        with patch.object(Directory,"write",slow):
            try:
                self.d.apply_policy();self.assertTrue(self.c.busy);self.assertTrue(started.wait(3))
                self.assertIn("Previous warning",self.d.status.text())
                self.assertFalse(self.w.backup_alert.isHidden())
            finally:release.set()
            self.wait()
        self.assertEqual(self.c.last.status,"created");self.assertIsNone(self.c.warning())
        self.assertTrue(self.w.backup_alert.isHidden())
        self.assertIn("Verified backup created",self.d.status.text())
        self.assertEqual(verify_bundle(self.c.last.path)[1],[self.note])
        count=self.d.table.rowCount()
        self.d.apply_policy();self.wait()
        self.assertEqual(self.c.last.status,"not-due");self.assertEqual(self.d.table.rowCount(),count)

    def test_custom_destination_and_off_apply_validates_without_writing_point(self):
        ext=self.root.parent/(self.root.name+"-external")
        ext.mkdir()
        try:
            dest=choose_destination(ext)
            self.d.policy=Policy("daily",14,dest)
            self.d.location.setText(str(dest.path))
            self.d.apply_policy();self.wait()
            self.assertEqual(self.c.last.path.parent,dest.path)
            self.assertIsNone(self.c.warning())
            before=set(dest.path.iterdir())
            self.d.frequency.setCurrentIndex(self.d.frequency.findData("off"))
            self.d.apply_policy();self.wait()
            self.assertEqual(self.c.last.status,"off")
            self.assertIn("destination checked",self.d.status.text())
            self.assertEqual(set(dest.path.iterdir()),before)
            self.assertEqual(Policy.load(self.settings).external,dest)
            self.d.backup_now();self.wait()
            self.assertEqual(self.c.last.latest["origin"],"manual")
            self.assertEqual(len(set(dest.path.iterdir())-before),1)
        finally:
            import shutil
            shutil.rmtree(ext)

    def test_verified_with_warning_is_not_failed_or_falsely_cleared(self):
        with patch.object(Directory,"sync",return_value=None):
            self.d.apply_policy();self.wait()
        self.assertIsNone(self.c.failure);self.assertIn("directory durability not confirmed",self.c.warning())
        self.assertIn("Verified backup created",self.d.status.text())
        self.assertIn("retention deferred",self.c.warning())
        self.assertTrue(self.c.start());self.wait()
        self.assertEqual(self.c.last.status,"not-due")
        self.assertIn("directory durability not confirmed",self.c.warning())
        self.d.apply_policy();self.wait()
        # A new successful automatic point settles both outstanding warnings.
        if os.name=="posix":
            self.assertEqual(self.c.last.status,"created")
            self.assertIsNone(self.c.warning())
            self.assertTrue(self.w.backup_alert.isHidden())

    def test_retention_warning_survives_manual_backup(self):
        with patch.object(Repository,"retention",return_value=["injected"]):
            self.d.apply_policy();self.wait()
        if os.name=="posix":
            self.assertIn("retention incomplete",self.c.warning())
            self.d.backup_now();self.wait()
            self.assertEqual(self.c.last.latest["origin"],"manual")
            self.assertIn("retention incomplete",self.c.warning())
            self.d.apply_policy();self.wait()
            self.assertIsNone(self.c.warning())
