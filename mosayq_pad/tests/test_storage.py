import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from mosayq_pad.storage import Note, Store, normalize_tags


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = Store(self.root / "notes.sqlite3")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def note(self, title="Example", **changes):
        return self.store.save(replace(Note.new(), title=title, **changes))

    def test_text_persistence(self):
        n = self.note("Café", body="Unicode — こんにちは")
        self.assertEqual(self.store.get(n.id), n)
        self.store.close()
        self.store = Store(self.root / "notes.sqlite3")
        self.assertEqual(self.store.get(n.id), n)

    def test_empty_note(self):
        n = self.store.save(Note.new())
        self.assertEqual(n.display_title, "Untitled")
        self.assertEqual(n.preview, "")

    def test_modified_and_created(self):
        n = self.note()
        self.assertEqual(self.store.save(n).modified, n.modified)
        changed = self.store.save(replace(n, title="Changed"))
        self.assertEqual(n.created, changed.created)
        self.assertGreater(changed.modified, n.modified)

    def test_checklist(self):
        n = self.store.save(replace(Note.new("checklist"), items=[
            {"text":"Milk", "done":False},{"text":"Tea","done":True}]))
        self.assertEqual(n.progress, (1,2))
        self.assertIn("☑ Tea", n.preview)
        self.assertEqual(self.store.get(n.id).items, n.items)

    def test_search_tags_and_colour(self):
        n = self.note("Café", body="Shopping list", tags=["Work", "work", "  Personal "],color="yellow")
        self.note("Elsewhere", color="green")
        self.assertEqual(self.store.tags(), ["Personal", "Work"])
        self.assertEqual([x.id for x in self.store.query(search="CAFÉ personal shopping",color="yellow")],[n.id])
        self.assertEqual(self.store.query(color="red"),[])
        self.assertEqual(self.store.query("tag",tag="WORK"),[n])

    def test_checklist_search(self):
        n = self.store.save(replace(Note.new("checklist"), items=[{"text":"Cinnamon", "done":True}]))
        self.assertEqual(self.store.query(search="cinnamon"), [n])

    def test_views(self):
        a = self.note("active",pinned=True)
        b = self.note("archived",state="archived")
        c = self.note("trashed",state="trashed")
        d = self.store.save(Note.new("checklist"))
        self.assertEqual({x.id for x in self.store.query()}, {a.id,d.id})
        self.assertEqual(self.store.query("pinned"),[a])
        self.assertEqual(self.store.query("archive"),[b])
        self.assertEqual(self.store.query("trash"),[c])
        self.assertEqual(self.store.query("checklists"),[d])

    def test_sort_pinned(self):
        a = self.note("Z", pinned=True)
        b = self.note("A")
        c = self.note("B")
        self.assertEqual(self.store.query(sort="title"), [a,b,c])
        self.assertEqual(self.store.query(sort="created"), [a,c,b])

    def test_reminders(self):
        a = self.note("Due", reminder="2000-01-01T00:00:00+00:00")
        self.note("Later",reminder="2999-01-01T00:00:00+00:00")
        self.note("Archived",state="archived",reminder="2000-01-01T00:00:00+00:00")
        self.assertEqual([n.id for n in self.store.due()],[a.id])
        self.store.save(replace(a,reminded=True))
        self.assertEqual(self.store.due(),[])
        self.assertEqual(len(self.store.query("reminders")),1)

    def test_restore_state(self):
        note = self.note(state="trashed",trashed_from="archived")
        self.assertEqual(self.store.get(note.id).trashed_from,"archived")

    def test_delete_guard(self):
        n = self.note()
        with self.assertRaises(ValueError):
            self.store.delete(n.id)
        self.store.save(replace(n,state="trashed"))
        self.store.delete(n.id)
        self.assertIsNone(self.store.get(n.id))

    def test_empty_trash(self):
        a = self.note()
        self.note(state="trashed")
        self.note(state="trashed")
        self.assertEqual(self.store.empty_trash(),2)
        self.assertEqual(self.store.all(),[a])

    def test_duplicate(self):
        n = self.note(pinned=True, color="purple", reminder="2099-01-01T00:00:00+00:00")
        c = self.store.duplicate(n)
        self.assertNotEqual(c.id,n.id)
        self.assertFalse(c.pinned)
        self.assertIsNone(c.reminder)
        self.assertEqual(c.color,n.color)

    def test_export_roundtrip(self):
        a = self.note(body="All details",tags=["a"],pinned=True)
        b = self.note(state="trashed")
        path = self.root/"backup.json"
        self.store.export(path)
        recovered = self.store.read_document(path)
        self.assertEqual({n.id:n for n in recovered},{a.id:a,b.id:b})
        path2 = self.root/"selected.json"
        self.store.export(path2,[a])
        self.assertEqual(self.store.read_document(path2),[a])

    def test_import_merge_avoids_collision(self):
        a = self.note()
        self.assertEqual(self.store.import_notes([a]),1)
        self.assertEqual(len(self.store.all()),2)
        self.assertEqual(self.store.get(a.id),a)

    def test_restore_replaces_atomically(self):
        a = self.note()
        b = Note.new()
        with self.assertRaises(ValueError):
            self.store.import_notes([b,b],restore=True)
        self.assertEqual(self.store.all(),[a])
        self.assertEqual(self.store.import_notes([b],restore=True),1)
        self.assertEqual(self.store.get(b.id),b)
        self.assertIsNone(self.store.get(a.id))

    def test_import_validation(self):
        a = self.note()
        document = self.store.document()
        document["notes"][0]["items"] = [{"text":"bad","done":0}]
        with self.assertRaises(ValueError):
            self.store.validate_document(document)
        self.assertEqual(self.store.all(),[a])
        with self.assertRaises(ValueError):
            self.store.validate_document({"format":"unknown","schema":1,"notes":[]})

    def test_import_text_utf8(self):
        path = self.root/"my-note.md"
        path.write_text("# Café\n",encoding="utf-8")
        self.assertEqual(self.store.import_text([path]),1)
        n = self.store.all()[0]
        self.assertEqual(n.title,"my-note")
        self.assertEqual(n.body,"# Café\n")

    def test_reject_export_over_live_db(self):
        with self.assertRaises(ValueError):
            self.store.export(self.store.path)

    def test_normalize_tags(self):
        self.assertEqual(normalize_tags([" One ","one","","TWO"]),["One","TWO"])
        with self.assertRaises(ValueError):
            normalize_tags([1])

    def test_invalid_schema_rejected(self):
        self.store.db.execute("PRAGMA user_version=99")
        with self.assertRaises(ValueError):
            Store(self.store.path)


if __name__ == "__main__":
    unittest.main()
