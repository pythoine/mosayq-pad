"""Schema boundary: synthetic v6 records and real SQLite fixtures, no cryptography."""
from dataclasses import asdict,replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json
import hashlib
import os
import sqlite3
import shutil
import uuid

from mosayq_pad.storage import Note, Store, COLORS, APP_ID, BACKUP_FORMAT, now, LegacySchema6Error
from mosayq_pad.knowledge import palette_document
from mosayq_pad.backups import (encode,digest,bundle_name,Repository,Destination,verify_bundle,
                              BackupError,default_destination,profile_id)
from mosayq_pad.legacy_conversion import convert,ConversionError
from mosayq_pad.recurrence import stamp
from datetime import datetime,timezone,timedelta

def historical(note):
    row=asdict(note)
    # Construct actual v6 wire shape independently, not via current projector.
    row["calendar_repeat"]=note.calendar_repeat["frequency"] if note.calendar_repeat else "none"
    if note.reminder_rule:
        row["reminder_rule"]={"repeat":note.reminder_rule["recurrence"]["frequency"],"anchor":note.reminder_rule["anchor"],"zone":note.reminder_rule["zone"]}
    row.pop("due_repeat");row.pop("folder_id");row.pop("important");row.pop("due_date");row.pop("my_day_date");return row

class Conversion(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.root=Path(self.tmp.name)
        self.palette=dict(COLORS);self.key=str(uuid.uuid4());self.palette[self.key]=("Fixture","#9966aa")
        self.note=replace(Note.new(),body="Synthetic body",color=self.key,calendar_date="2026-12-28",calendar_repeat="monthly")
        self.row={**historical(self.note),"protection":None}
        self.doc={"format":BACKUP_FORMAT,"schema":6,"exported":now(),"palette":palette_document(self.palette),"notes":[self.row]}
        self.source=self.root/"source.json";self.target=self.root/"out"
    def tearDown(self):self.tmp.cleanup()
    def save(self):self.source.write_bytes(encode(self.doc));return self.source
    def unchanged(self,src,operation):
        before=src.read_bytes();operation();self.assertEqual(src.read_bytes(),before)
    def reject(self,src=None):
        src=src or self.save()
        before=src.read_bytes()
        with self.assertRaises(ConversionError):convert(src,self.target)
        self.assertFalse(self.target.exists());self.assertEqual(src.read_bytes(),before)
    def inspect(self,expected):
        s=Store(self.target/"notes.sqlite3")
        try:
            self.assertEqual(s.all(),expected);self.assertEqual(list(s.palette.items()),list(self.palette.items()))
            self.assertEqual(s.db.execute("PRAGMA user_version").fetchone()[0],11)
        finally:s.close()
    def make_db(self):
        directory=self.root/"copy";directory.mkdir()
        path=directory/"notes.sqlite3";s=Store(path)
        s.update_palette(s.palette,self.palette,{})
        s.close()
        db=sqlite3.connect(path)
        with db:
            db.execute("DROP TABLE folder_details");db.execute("DROP TABLE folders")
            db.execute("PRAGMA user_version=6")
            for row in self.doc["notes"]:
                db.execute("INSERT INTO notes VALUES (?,?)",(row["id"],json.dumps(row)))
        db.close()
        return path
    def make_point(self,root=None):
        root=root or self.root/"managed";root.mkdir(exist_ok=True)
        raw=encode(self.doc);meta={"format":"mosayq-pad-recovery","version":1,"id":str(uuid.uuid4()),"profile":str(uuid.uuid4()),"origin":"automatic","created":self.doc["exported"],"app_version":"0.1.3","schema":6,"length":len(raw),"sha256":digest(raw),"count":len(self.doc["notes"]),"fingerprint":digest(encode({"schema":6,"palette":self.doc["palette"],"notes":sorted(self.doc["notes"],key=lambda n:n["id"])}))}
        point=root/bundle_name(meta);point.mkdir();(point/"notes.json").write_bytes(raw);(point/"manifest.json").write_bytes(encode(meta))
        return point,meta
    def test_standalone_exact_and_empty(self):
        src=self.save();self.unchanged(src,lambda:self.assertEqual(convert(src,self.target),1));self.inspect([self.note])
        self.target=self.root/"empty";self.doc["notes"]=[];self.assertEqual(convert(self.save(),self.target),0);self.inspect([])
    def test_every_non_null_and_missing_protection_rejected(self):
        for value in ({},False,0,"",[],{"example":"opaque"}):
            self.row["protection"]=value;self.reject()
        del self.row["protection"];self.reject()
    def test_mixed_duplicate_unknown_and_noncanonical(self):
        n={**historical(Note.new()),"protection":{"opaque":"placeholder"}};self.doc["notes"].append(n);self.reject()
        self.doc["notes"]=[self.row,self.row];self.reject()
        self.doc["notes"]=[self.row];self.row["future"]=1;self.reject();del self.row["future"]
        self.row["tags"]=[" leading "];self.reject()
        self.row["tags"]=[];self.row["pinned"]=1;self.reject()
    def test_unavailable_zone_preserved(self):
        self.note=replace(self.note,reminder_rule={"repeat":"daily","anchor":"2026-12-28T09:00","zone":"Unavailable/Fixture"},
                          reminder=stamp(datetime(2026,12,28,9,tzinfo=timezone.utc)),reminder_generation=str(uuid.uuid4()))
        self.doc["notes"]=[{**historical(self.note),"protection":None}]
        self.assertEqual(convert(self.save(),self.target),1);self.inspect([self.note])
    def test_managed_fingerprint_and_checksum(self):
        point,meta=self.make_point()
        raw=(point/"notes.json").read_bytes()
        self.assertEqual(convert(point,self.target),1);self.inspect([self.note]);self.assertEqual((point/"notes.json").read_bytes(),raw)
        self.target=self.root/"alias-result";self.assertEqual(convert(point/"notes.json",self.target),1)
        self.target=self.root/"reject";meta["fingerprint"]="0"*64;(point/"manifest.json").write_bytes(encode(meta))
        with self.assertRaises(ConversionError):convert(point,self.target)
        self.assertFalse(self.target.exists())
        meta["sha256"]="0"*64;(point/"manifest.json").write_bytes(encode(meta))
        with self.assertRaises(ConversionError):convert(point,self.target)
        self.assertFalse(self.target.exists())
    def test_schema6_catalogue_readonly(self):
        s=Store(self.root/"live"/"notes.sqlite3")
        try:
            repo=Repository(default_destination(s.path.parent),profile_id(s.path.parent))
            point,meta=self.make_point(repo.destination.path)
            meta["profile"]=repo.owner;(point/"manifest.json").write_bytes(encode(meta))
            e=repo.catalogue()[0];self.assertEqual(e.legacy,"Schema 6");self.assertIsNone(e.meta)
            with self.assertRaises(BackupError):repo.verify(e)
            with self.assertRaises(BackupError):repo.delete(e)
            # Even same-owner legacy points survive a real retention cycle.
            n=s.save(Note.new());t=datetime(2026,12,1,tzinfo=timezone.utc)
            for i in range(6):
                s.save(replace(n,body=str(i)));repo.run(s.path,moment=t+timedelta(days=i),retention=5)
            self.assertEqual(len([e for e in repo.catalogue() if e.meta]),5)
            self.assertTrue(point.is_dir())
        finally:s.close()
    def test_database_exact_rejected_natively(self):
        path=self.make_db();before=path.read_bytes();names=set(path.parent.iterdir())
        with self.assertRaises(LegacySchema6Error):Store(path)
        self.assertEqual(set(path.parent.iterdir()),names);self.assertEqual(path.read_bytes(),before)
        self.assertEqual(convert(path,self.target),1);self.inspect([self.note]);self.assertEqual(path.read_bytes(),before)
    def test_database_locks_journal_bad_layout(self):
        path=self.make_db()
        for name in ("mosayq-pad.lock","mosaic-pad.lock","edit-draft.json","notes.sqlite3-journal"):
            p=path.parent/name;p.write_text("fixture");self.reject(path);p.unlink()
        db=sqlite3.connect(path);db.execute("CREATE TABLE unexpected (id int)");db.close();self.reject(path)
    def test_database_committed_wal_and_malformed_wal(self):
        path=self.make_db();db=sqlite3.connect(path)
        try:
            db.execute("PRAGMA journal_mode=WAL");db.execute("PRAGMA wal_autocheckpoint=0")
            other=replace(Note.new(),body="Committed WAL")
            with db:db.execute("INSERT INTO notes VALUES (?,?)",(other.id,json.dumps({**historical(other),"protection":None})))
            # Simulate separately isolated, quiescent copy of database + WAL.
            dest=self.root/"wal-copy";dest.mkdir()
            for f in path.parent.iterdir():shutil.copyfile(f,dest/f.name)
        finally:db.close()
        source=dest/"notes.sqlite3";before={f.name:f.read_bytes() for f in dest.iterdir()}
        self.assertEqual(convert(source,self.target),2)
        s=Store(self.target/"notes.sqlite3")
        try:self.assertEqual({n.id:n for n in s.all()},{n.id:n for n in (self.note,other)})
        finally:s.close()
        self.assertEqual({f.name:f.read_bytes() for f in dest.iterdir()},before)
        self.target=self.root/"badwal";wal=dest/"notes.sqlite3-wal";wal.write_bytes(wal.read_bytes()[:-1]);self.reject(source)
    def test_bad_database_record_and_corruption(self):
        path=self.make_db();db=sqlite3.connect(path)
        with db:db.execute("UPDATE notes SET id='wrong'")
        db.close();self.reject(path)
        path.write_bytes(b"not sqlite");self.reject(path)
    def test_existing_target_links_and_failed_publish(self):
        self.save();self.target.mkdir();marker=self.target/"keep";marker.write_text("keep")
        with self.assertRaises(ConversionError):convert(self.source,self.target)
        self.assertEqual(marker.read_text(),"keep")
        self.target=self.root/"new";link=self.root/"link.json";link.symlink_to(self.source);self.reject(link)
        link.unlink();os.link(self.source,link);self.reject(link);link.unlink()
        with patch("mosayq_pad.backups.os.fsync",side_effect=OSError(9,"fixture")):self.reject(self.source)
        with patch("mosayq_pad.backups.rename_unique",side_effect=OSError(13,"fixture")):self.reject(self.source)
        self.assertFalse(any(p.name.startswith(".mosayq-recover-") for p in self.root.iterdir()))

    def test_recovery_parent_sync_failure_before_and_after_publish(self):
        self.save()
        with patch("mosayq_pad.backups.sync_dir",side_effect=[True,False]):self.reject(self.source)
        with patch("mosayq_pad.backups.sync_dir",side_effect=[True,True,False]):
            with self.assertRaisesRegex(ConversionError,"Complete verified profile published"):convert(self.source,self.target)
        self.inspect([self.note])

    def test_retired_schema_only_in_wal_refused_without_bookkeeping(self):
        path=self.root/"schema5"/"notes.sqlite3"
        s=Store(path);s.save(self.note if self.note.color in s.palette else replace(self.note,color="yellow"));s.close()
        db=sqlite3.connect(path)
        try:
            with db:
                db.execute("DROP TABLE folder_details");db.execute("DROP TABLE folders")
                db.execute("PRAGMA user_version=5")
                for key,payload in db.execute("SELECT id,payload FROM notes").fetchall():
                    row=json.loads(payload);row["calendar_repeat"]="monthly";row.pop("due_repeat");row.pop("folder_id");row.pop("important");row.pop("due_date");row.pop("my_day_date")
                    db.execute("UPDATE notes SET payload=? WHERE id=?",(json.dumps(row),key))
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            db.execute("PRAGMA journal_mode=WAL");db.execute("PRAGMA wal_autocheckpoint=0")
            with db:
                db.execute("PRAGMA user_version=6")
                for key,payload in db.execute("SELECT id,payload FROM notes").fetchall():
                    row=json.loads(payload);row["protection"]=None
                    db.execute("UPDATE notes SET payload=? WHERE id=?",(json.dumps(row),key))
            directory=self.root/"wal-only";directory.mkdir()
            for f in path.parent.iterdir():
                if not f.name.endswith("-shm"):shutil.copyfile(f,directory/f.name)
        finally:db.close()
        path=directory/"notes.sqlite3";before={f.name:f.read_bytes() for f in directory.iterdir()}
        self.assertEqual(int.from_bytes(path.read_bytes()[60:64],"big"),5)
        with self.assertRaises(LegacySchema6Error):Store(path)
        self.assertEqual({f.name:f.read_bytes() for f in directory.iterdir()},before)
        self.assertEqual(convert(path,self.target),1)
