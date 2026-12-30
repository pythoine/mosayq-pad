"""Regression coverage for confirmed 0.01 audit findings and rebrand."""
import json
import os
import sqlite3
import stat
import tempfile
import unittest
from pathlib import Path
from dataclasses import asdict, replace
from unittest.mock import patch

from mosayq_pad.storage import (Store, Note, SCHEMA, APP_ID, BACKUP_FORMAT, LEGACY_FORMAT,
                                 migrate_legacy_database, recover_to_new_dir)
from mosayq_pad.safety import atomic_text

class HardeningTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.store=Store(self.root/"new"/"notes.sqlite3")
        self.note=self.store.save(replace(Note.new(),title="Private",body="Confidential",tags=["one,two"]))
    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_internal_paths_and_aliases_protected(self):
        for name in ("notes.sqlite3","notes.sqlite3-wal","notes.sqlite3-shm",
                     "notes.sqlite3-journal","mosaic-pad.lock","mosayq-pad.lock","settings.ini"):
            with self.subTest(name=name):
                target=self.store.path.parent/name
                with self.assertRaises(ValueError):
                    self.store.export(target)
                with self.assertRaises(ValueError):
                    self.store.export_text(target,self.note)
        if hasattr(os,"symlink"):
            alias=self.root/"alias"
            alias.symlink_to(self.store.path)
            with self.assertRaises(ValueError):
                self.store.export_text(alias,self.note)
        if hasattr(os,"link"):
            alias2=self.root/"hardlink"
            os.link(self.store.path,alias2)
            with self.assertRaises(ValueError):
                self.store.export(alias2)

    @unittest.skipUnless(os.name=="posix","POSIX permissions")
    def test_private_modes(self):
        path=self.root/"private-backup.json"
        self.store.export(path)
        self.assertEqual(stat.S_IMODE(self.store.path.parent.stat().st_mode),0o700)
        for p in (self.store.path,path,Path(str(self.store.path)+"-wal"),Path(str(self.store.path)+"-shm")):
            self.assertEqual(stat.S_IMODE(p.stat().st_mode),0o600)

    def test_atomic_write_failure(self):
        target=self.root/"export.txt"
        target.write_text("old",encoding="utf-8")
        def writer(stream):
            stream.write("new")
            raise OSError("simulated failure")
        with self.assertRaises(OSError):
            atomic_text(target,writer,self.store.path)
        self.assertEqual(target.read_text(),"old")
        self.assertEqual(list(self.root.glob(".export.txt.*.tmp")),[])

    def test_reject_foreign_db_unchanged(self):
        foreign=self.root/"foreign.sqlite3"
        db=sqlite3.connect(foreign)
        db.execute("CREATE TABLE unrelated(value TEXT)")
        db.commit();db.close()
        before=foreign.read_bytes()
        with self.assertRaises(ValueError):
            Store(foreign)
        self.assertEqual(foreign.read_bytes(),before)

    def test_corrupt_or_mismatched_record(self):
        original=asdict(self.note)
        self.store.db.execute("UPDATE notes SET payload=? WHERE id=?",("bad json",self.note.id))
        self.store.db.commit()
        with self.assertRaises(ValueError):
            self.store.get(self.note.id)
        original["id"]="different"
        self.store.db.execute("UPDATE notes SET payload=? WHERE id=?",(json.dumps(original),self.note.id))
        self.store.db.commit()
        with self.assertRaises(ValueError):
            self.store.all()

    def test_strict_backup_validation(self):
        d=self.store.document()
        self.assertEqual(d["format"],BACKUP_FORMAT)
        d["schema"]=True
        with self.assertRaises(ValueError):
            Store.validate_document(d)
        d["schema"]=SCHEMA
        d["notes"][0]["items"]=[{"text":"hidden","done":False}]
        with self.assertRaises(ValueError):
            Store.validate_document(d)

    def test_legacy_backup_read(self):
        f=self.root/"legacy.json"
        d=self.store.document()
        d["format"]=LEGACY_FORMAT
        d["schema"]=1
        d.pop("palette");d.pop("folders");d.pop("folder_groups")
        for n in d["notes"]:
            n.pop("due_repeat");n.pop("folder_id");n.pop("important");n.pop("due_date");n.pop("my_day_date");n.pop("completed"); n.pop("completed_at"); n.pop("link_bindings"); n.pop("calendar_date"); [n.pop(k) for k in ("calendar_repeat","reminder_rule","reminder_snoozed_until","reminder_generation")]
        f.write_text(json.dumps(d))
        self.assertEqual(Store.read_document(f),[self.note])

    def test_legacy_migration_copy_and_conflict(self):
        old=self.root/"mosaic-pad"
        old.mkdir()
        old_db=old/"notes.sqlite3"
        # Exact legacy schema and no application_id.
        db=sqlite3.connect(old_db)
        db.execute("CREATE TABLE notes (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        db.execute("PRAGMA user_version=1")
        payload=asdict(self.note);payload.pop("due_repeat");payload.pop("folder_id");payload.pop("important");payload.pop("due_date");payload.pop("my_day_date")
        payload.pop("completed"); payload.pop("completed_at"); payload.pop("link_bindings"); payload.pop("calendar_date"); [payload.pop(k) for k in ("calendar_repeat","reminder_rule","reminder_snoozed_until","reminder_generation")]
        db.execute("INSERT INTO notes VALUES (?,?)",(self.note.id,json.dumps(payload)))
        db.commit();db.close()
        (old/"settings.ini").write_text("[General]\ntheme=Dark\n")
        source_bytes=old_db.read_bytes()
        new=self.root/"mosayq-pad"
        new.mkdir()
        self.assertEqual(migrate_legacy_database(old,new),1)
        self.assertEqual(old_db.read_bytes(),source_bytes)
        with self.assertRaises(FileExistsError):
            migrate_legacy_database(old,new)
        copy=Store(new/"notes.sqlite3")
        try:
            self.assertEqual(copy.get(self.note.id),self.note)
            self.assertEqual(copy.db.execute("PRAGMA application_id").fetchone()[0],APP_ID)
            self.assertTrue((new/"settings.ini").exists())
        finally: copy.close()

    def test_recovery_into_unused_directory(self):
        backup=self.root/"restore.json"
        self.store.export(backup)
        dest=self.root/"recovered"
        self.assertEqual(recover_to_new_dir(backup,dest),1)
        with self.assertRaises(FileExistsError):
            recover_to_new_dir(backup,dest)
        copy=Store(dest/"notes.sqlite3")
        try: self.assertEqual(copy.get(self.note.id),self.note)
        finally: copy.close()

    def test_combined_import_limit(self):
        a=self.root/"a.txt";b=self.root/"b.txt"
        a.write_text("12345");b.write_text("67890")
        with patch("mosayq_pad.storage.MAX_IMPORT",8):
            with self.assertRaises(ValueError):
                self.store.import_text([a,b])
        self.assertEqual(self.store.all(),[self.note])
