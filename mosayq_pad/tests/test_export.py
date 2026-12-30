"""Readable export scope and safety; independent of Qt."""
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from mosayq_pad.storage import Note, Store, readable_note

class ExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.store=Store(self.root/"notes.sqlite3")
        self.active=self.store.save(replace(Note.new(),title="Café",body="First line\nSecond line",tags=["one,two","work"]))
        self.check=self.store.save(replace(Note.new("checklist"),title="Shopping",items=[
            {"text":"Coffee","done":True},{"text":"Tea","done":False}]))
        self.archived=self.store.save(replace(Note.new(),title="Archived note",body="archive body",state="archived"))
        self.trashed=self.store.save(replace(Note.new(),title="Trashed note",body="trash body",state="trashed"))

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_current_text_preserves_title_body_tags(self):
        path=self.root/"current.txt"
        self.store.export_text(path,self.active)
        content=path.read_text(encoding="utf-8")
        self.assertIn("Café",content)
        self.assertIn('Tags: ["one,two", "work"]',content)
        self.assertIn("First line\nSecond line",content)

    def test_current_markdown_preserves_task_states(self):
        path=self.root/"current.md"
        self.store.export_text(path,self.check)
        content=path.read_text(encoding="utf-8")
        self.assertIn("# Shopping",content)
        self.assertIn("- [x] Coffee",content)
        self.assertIn("- [ ] Tea",content)

    def test_combined_default_active_and_archive_not_trash(self):
        target=self.root/"all.txt"
        self.assertEqual(self.store.export_all_document(target),3)
        content=target.read_text(encoding="utf-8")
        self.assertIn("archive body",content)
        self.assertNotIn("trash body",content)
        self.assertIn("☑ Coffee",content)
        self.assertIn("☐ Tea",content)
        self.assertIn("Café",content)
        self.assertEqual(len(self.store.all()),4)

    def test_combined_markdown_all_states(self):
        target=self.root/"all.md"
        self.assertEqual(self.store.export_all_document(target,"md",True,True),4)
        content=target.read_text(encoding="utf-8")
        for expected in ("## Café","## Shopping","- [x] Coffee","- [ ] Tea","## Archived note","## Trashed note","**State:** Trash"):
            self.assertIn(expected,content)
        self.assertEqual(content.count("\n---\n"),3)

    def test_scope_excludes_archive_includes_trash(self):
        target=self.root/"scope.txt"
        self.assertEqual(self.store.export_all_document(target,"txt",False,True),3)
        content=target.read_text()
        self.assertNotIn("archive body",content)
        self.assertIn("trash body",content)

    def test_individual_unique_safe_names_and_unrelated_files(self):
        self.store.save(replace(Note.new(),title="Café",body="Duplicate"))
        self.store.save(replace(Note.new(),title="../../CON: a|b?*",body="Odd title"))
        self.store.save(replace(Note.new(),title="界"*300,body="Long title"))
        self.store.save(Note.new())
        ignored=self.root/"keep.txt"
        ignored.write_text("existing")
        directory,count=self.store.export_all_files(self.root,"md",True,True)
        files=sorted(directory.glob("*.md"))
        self.assertEqual(len(files),count)
        self.assertEqual(count,len(self.store.all()))
        self.assertEqual(len({p.name.casefold() for p in files}),count)
        self.assertTrue(all(len(p.name.encode("utf-8"))<=255 for p in files))
        self.assertTrue(all(p.parent==directory for p in files))
        self.assertTrue(any("Odd title" in p.read_text() for p in files))
        self.assertTrue(any("Duplicate" in p.read_text() for p in files))
        self.assertEqual(ignored.read_text(),"existing")
        directory2,count2=self.store.export_all_files(self.root,"txt",True,True)
        self.assertNotEqual(directory,directory2)
        self.assertEqual(len(list(directory2.glob("*.txt"))),count2)

    def test_folder_scope_active_only(self):
        directory,count=self.store.export_all_files(self.root,"txt",False,False)
        self.assertEqual(count,2)
        self.assertEqual(len(list(directory.glob("*.txt"))),2)

    def test_empty_scope_no_output(self):
        other=Store(self.root/"empty"/"notes.sqlite3")
        target=self.root/"empty.txt"
        try:
            with self.assertRaises(ValueError):
                other.export_all_document(target)
            with self.assertRaises(ValueError):
                other.export_all_files(self.root)
            self.assertFalse(target.exists())
            self.assertFalse(list(self.root.glob("Mosayq-Pad-notes-*")))
        finally:
            other.close()

    def test_combined_protected_destination(self):
        path=Path(str(self.store.path)+"-wal")
        before=path.read_bytes()
        with self.assertRaises(ValueError):
            self.store.export_all_document(path,"txt")
        self.assertEqual(path.read_bytes(),before)

    def test_atomic_combined_failure_preserves_old_file(self):
        path=self.root/"old.txt"
        path.write_text("old file")
        with patch("mosayq_pad.storage.readable_note",side_effect=["first",OSError("write error")]):
            with self.assertRaises(OSError):
                self.store.export_all_document(path)
        self.assertEqual(path.read_text(),"old file")
        self.assertEqual(list(self.root.glob(".old.txt.*.tmp")),[])

    def test_individual_failure_removes_own_batch_only(self):
        old=self.root/"unrelated.txt"
        old.write_text("keep")
        original=self.store.export_text
        count=0
        def fail_second(path,note,format):
            nonlocal count
            count+=1
            if count==2:
                raise OSError("simulated write failure")
            original(path,note,format)
        with patch.object(self.store,"export_text",side_effect=fail_second):
            with self.assertRaises(OSError):
                self.store.export_all_files(self.root,"txt")
        self.assertFalse(list(self.root.glob("Mosayq-Pad-notes-*")))
        self.assertEqual(old.read_text(),"keep")

    def test_invalid_format(self):
        with self.assertRaises(ValueError):
            self.store.export_all_document(self.root/"invalid.pdf","pdf")
        with self.assertRaises(ValueError):
            self.store.export_all_files(self.root,"pdf")

    def test_markdown_escapes_metadata(self):
        note=replace(Note.new(),title="Hello # <tag> [title]",tags=["a*b","x,y"])
        content=readable_note(note,"md")
        self.assertIn(r"\#",content)
        self.assertIn(r"\<tag\>",content)
        self.assertIn(r"a\*b",content)
