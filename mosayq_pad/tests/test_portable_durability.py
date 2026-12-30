"""Windows file-descriptor durability contract and failure-safe publication."""
import errno
import json
import os
import sqlite3
import stat
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from mosayq_pad.backups import recover_notes
from mosayq_pad.storage import BackupNotes, Note, SCHEMA, Store


@contextmanager
def require_writable_flush():
    """On every host, reject fsync of a read-only Python file stream.

    Directory flushes are separate and use native platform semantics.
    No operating-system identity is mocked.
    """
    real_open = Path.open
    real_fsync = os.fsync
    streams = []
    flushed = []

    def open_stream(path, *args, **kwargs):
        stream = real_open(path, *args, **kwargs)
        streams.append((path, stream))
        return stream

    def flush(fd):
        for path, stream in streams:
            if not stream.closed and stream.fileno() == fd:
                if not stream.writable():
                    raise OSError(errno.EBADF, os.strerror(errno.EBADF))
                flushed.append(path)
        return real_fsync(fd)

    with patch.object(Path, "open", open_stream), patch("os.fsync", flush):
        yield flushed


def raw_state(path):
    con = sqlite3.connect(path)
    try:
        return (con.execute("PRAGMA user_version").fetchone()[0],
                con.execute("SELECT * FROM notes ORDER BY id").fetchall(),
                con.execute("SELECT * FROM palette ORDER BY id").fetchall())
    finally:
        con.close()


class PortableDurabilityTests(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = self.root / "profile" / "notes.sqlite3"
        store = Store(self.db)
        try:
            note = store.save(replace(Note.new(), body="Retain this note — Café"))
            self.notes = BackupNotes([note], store.palette)
        finally:
            store.close()
        # Produce the exact schema-4 record contract before calendar and reminder recurrence.
        con = sqlite3.connect(self.db)
        try:
            with con:
                for note_id, payload in con.execute("SELECT id,payload FROM notes").fetchall():
                    data = json.loads(payload)
                    for key in ("folder_id","important","due_date","my_day_date","due_repeat","calendar_repeat","reminder_rule","reminder_snoozed_until","reminder_generation"):
                        data.pop(key)
                    con.execute("UPDATE notes SET payload=? WHERE id=?",
                                (json.dumps(data, ensure_ascii=False), note_id))
                con.execute("DROP TABLE folder_details");con.execute("DROP TABLE folders")
                con.execute("PRAGMA user_version=4")
        finally:
            con.close()
        self.before = raw_state(self.db)

    def test_migration_flush_requires_writable_descriptor(self):
        with require_writable_flush() as flushed:
            store = Store(self.db)
            try:
                self.assertEqual(store.all(), self.notes)
                self.assertEqual(store.palette, self.notes.palette)
                self.assertEqual(raw_state(store.migration_snapshot), self.before)
                self.assertEqual(raw_state(self.db)[0], SCHEMA)
                self.assertIn(store.migration_snapshot, flushed)
            finally:
                store.close()

    def test_recovery_flush_requires_writable_descriptor(self):
        destination = self.root / "recovered"
        with require_writable_flush() as flushed:
            self.assertEqual(recover_notes(self.notes, destination), 1)
        self.assertTrue(any(p.name == "notes.sqlite3" and
                            p.parent.name.startswith(".mosayq-recover-") for p in flushed))
        store = Store(destination / "notes.sqlite3")
        try:
            self.assertEqual(store.all(), self.notes)
            self.assertEqual(store.palette, self.notes.palette)
        finally:
            store.close()
        self.assertEqual(raw_state(self.db), self.before)

    def _fail_regular_flush(self, action):
        real_fsync = os.fsync

        def fail(fd):
            if stat.S_ISREG(os.fstat(fd).st_mode):
                raise OSError(errno.EIO, "Injected storage failure")
            return real_fsync(fd)

        with patch("os.fsync", fail):
            with self.assertRaises(OSError) as outcome:
                action()
        self.assertEqual(outcome.exception.errno, errno.EIO)

    def test_actual_flush_error_rolls_back_migration(self):
        self._fail_regular_flush(lambda: Store(self.db))
        self.assertEqual(raw_state(self.db), self.before)
        self.assertEqual(list(self.db.parent.glob("before-schema11-*")), [])
        # Same profile can retry successfully when the real failure is gone.
        store = Store(self.db)
        try:
            self.assertEqual(store.all(), self.notes)
            self.assertEqual(raw_state(store.migration_snapshot), self.before)
        finally:
            store.close()

    def test_actual_flush_error_never_publishes_recovery(self):
        destination = self.root / "recovered"
        self._fail_regular_flush(lambda: recover_notes(self.notes, destination))
        self.assertFalse(destination.exists())
        self.assertEqual(list(self.root.glob(".mosayq-recover-*")), [])
        self.assertEqual(raw_state(self.db), self.before)
        self.assertEqual(recover_notes(self.notes, destination), 1)
