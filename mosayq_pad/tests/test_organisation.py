"""0.0.4 organisation, selection, transaction and export qualification."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from datetime import datetime, timezone, timedelta
from mosayq_pad.storage import COLORS, Note, Store
from mosayq_pad import VERSION


class OrganisationStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = Store(self.root/"notes.sqlite3")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def make(self, **kw):
        return self.store.save(replace(Note.new(), **kw))

    def test_large_collection_query_counts_sorts_and_read_only(self):
        base=datetime(2026,1,1,tzinfo=timezone.utc)
        notes=[]
        for i in range(326):
            kind="checklist" if i%3==0 else "text"
            date=(base+timedelta(days=i%27)).isoformat()
            notes.append(replace(Note.new(kind), title=f"Note {i%17:02d}" if i%8 else "",
                                 body="Needle" if kind=="text" and i%2 else "",
                                 items=[{"text":"Needle" if i%2 else "Task","done":i%4==0}] if kind=="checklist" else [],
                                 color=list(COLORS)[i%9], tags=["Work"] if i%2 else ["Home"],
                                 pinned=i%7==0, state="active" if i<293 else "archived" if i<310 else "trashed",
                                 modified=date,created=date,reminder=date if i%3 else None,reminded=i%5==0))
        self.store.import_notes(notes)
        before=self.store.all()
        payload=self.store.db.total_changes
        self.assertEqual(len(self.store.query()),293)
        for view,tag in (("all",None),("archive",None),("trash",None),("pinned",None),
                         ("tag","WORK"),("checklists",None),("reminders",None)):
            for search in ("","needle","not found"):
                base_notes=self.store.query(view,search,tag)
                counts=self.store.color_counts(base_notes)
                self.assertEqual(sum(counts.values()),len(base_notes))
                for color in COLORS:
                    filtered=self.store.query(view,search,tag,color=color)
                    self.assertEqual(len(filtered),counts[color])
                    self.assertTrue(all(n.color==color for n in filtered))
        rank={k:i for i,k in enumerate(COLORS)}
        def stamp(s):
            return datetime.fromisoformat(s).timestamp()
        for view in ("all","archive","trash"):
            for sort in ("modified","created","title","color","reminder"):
                for secondary in ("title","modified"):
                    q=self.store.query(view,sort=sort,secondary=secondary)
                    def key(n):
                        pin=not n.pinned if view=="all" else False
                        sub=(n.display_title.casefold(),) if secondary=="title" else (-stamp(n.modified),)
                        primary={"modified":(-stamp(n.modified),),"created":(-stamp(n.created),),
                                 "title":(n.display_title.casefold(),),"color":(rank[n.color],)+sub,
                                 "reminder":(0,stamp(n.reminder),-stamp(n.modified)) if n.reminder and not n.reminded
                                 else (1,0,-stamp(n.modified))}[sort]
                        return (pin,)+primary+(n.id,)
                    self.assertEqual(q,sorted(q,key=key))
        self.assertEqual(self.store.all(),before)
        self.assertEqual(self.store.db.total_changes,payload)
        self.assertEqual(self.store.db.execute("PRAGMA user_version").fetchone()[0],11)

    def test_batch_roundtrip_and_no_op(self):
        a=self.make(title="One",tags=["Work"],pinned=True)
        b=self.make(title="Two",tags=["Home"],reminder="2027-01-01T10:00:00+00:00")
        ids=[a.id,b.id]
        self.assertEqual(self.store.batch(ids,"color",color="blue"),2)
        after=self.store.selected(ids)
        self.assertEqual(self.store.batch(ids,"color",color="blue"),0)
        self.assertEqual(self.store.selected(ids),after)
        self.assertEqual(self.store.batch(ids,"add_tags",tags=["work","NEW"]),2)
        self.assertEqual(self.store.get(a.id).tags,["Work","NEW"])
        self.assertEqual(self.store.get(b.id).tags,["Home","work","NEW"])
        self.assertEqual(self.store.batch(ids,"add_tags",tags=["new"]),0)
        self.assertEqual(self.store.batch(ids,"remove_tags",tags=["wOrK"]),2)
        self.assertEqual(self.store.get(b.id).tags,["Home","NEW"])
        self.assertEqual(self.store.batch(ids,"archive"),2)
        self.assertEqual(self.store.batch([a.id],"unarchive"),1)
        self.assertEqual(self.store.batch(ids,"trash"),2)
        self.assertEqual(self.store.get(a.id).trashed_from,"active")
        self.assertEqual(self.store.get(b.id).trashed_from,"archived")
        self.assertEqual(self.store.batch(ids,"restore"),2)
        self.assertEqual(self.store.get(a.id).state,"active")
        self.assertEqual(self.store.get(b.id).state,"archived")
        self.assertTrue(self.store.get(a.id).pinned)
        self.assertEqual(self.store.get(b.id).reminder,b.reminder)
        self.assertEqual(self.store.get(a.id).created,a.created)
        self.store.batch(ids,"trash")
        self.assertEqual(self.store.batch(ids,"delete"),2)
        self.assertEqual(self.store.all(),[])

    def test_mixed_invalid_stale_and_transaction_rollback(self):
        a=self.make(title="First")
        b=self.make(title="Second")
        c=self.make(state="trashed")
        before=self.store.all()
        for ids,action,kw in (([a.id,c.id],"archive",{}),([a.id,"missing"],"trash",{}),
                              ([a.id,a.id],"color",{"color":"blue"}),([a.id,b.id],"color",{"color":"bad"}),
                              ([a.id],"delete",{}),([],"archive",{}),
                              ([a.id],"add_tags",{"tags":[]})):
            with self.assertRaises(ValueError):
                self.store.batch(ids,action,**kw)
            self.assertEqual(self.store.all(),before)
        original=self.store._put
        def fail(n):
            if n.id==b.id:
                raise OSError("Simulated second-write failure")
            original(n)
        with patch.object(self.store,"_put",side_effect=fail):
            with self.assertRaises(OSError):
                self.store.batch([a.id,b.id],"archive")
        self.assertEqual(self.store.all(),before)
        self.assertFalse(self.store.db.in_transaction)

    def test_selected_export_excludes_hidden_and_roundtrips_backup(self):
        a=self.make(title="../same / title",body="Alpha unique")
        b=self.store.save(replace(Note.new("checklist"),title=a.title,state="trashed",
                                 items=[{"text":"Done unique","done":True}]))
        self.make(title="Hidden note",body="Never export me")
        ids=[b.id,a.id]
        for fmt in ("txt","md"):
            path=self.root/("selected."+fmt)
            self.assertEqual(self.store.export_selected_document(path,ids,fmt),2)
            content=path.read_text()
            self.assertIn("Alpha unique",content)
            self.assertIn("Done unique",content)
            self.assertNotIn("Never export me",content)
            self.assertIn("- [x]" if fmt=="md" else "☑",content)
            folder,count=self.store.export_selected_files(self.root,ids,fmt)
            self.assertEqual(count,2)
            self.assertEqual(len(list(folder.glob("*."+fmt))),2)
            self.assertTrue(all(p.parent==folder for p in folder.iterdir()))
        before=self.store.all()
        with patch.object(self.store,"export_text",side_effect=OSError("Disk full")):
            existing=set(self.root.iterdir())
            with self.assertRaises(OSError):
                self.store.export_selected_files(self.root,ids)
            self.assertEqual(set(self.root.iterdir()),existing)
        with self.assertRaises(ValueError):
            self.store.export_selected_document(self.store.path,ids)
        self.assertEqual(self.store.all(),before)
        backup=self.root/"backup.json"
        self.store.export(backup)
        self.store.batch([a.id],"trash")
        self.store.import_notes(self.store.read_document(backup),restore=True)
        self.assertEqual(self.store.all(),before)

    def test_export_partial_failure_removes_only_own_files(self):
        a=self.make(title="A"); b=self.make(title="B")
        marker=self.root/"keep.txt"; marker.write_text("keep")
        actual=self.store.export_text
        def fail(path,note,fmt):
            if note.id==b.id:
                raise OSError("Disk full")
            actual(path,note,fmt)
        before=set(self.root.iterdir())
        with patch.object(self.store,"export_text",side_effect=fail):
            with self.assertRaises(OSError):
                self.store.export_selected_files(self.root,[a.id,b.id])
        self.assertEqual(set(self.root.iterdir()),before)
        self.assertEqual(marker.read_text(),"keep")


try:
    from mosayq_pad.qt import QtCore as C, QtWidgets as W, QtGui as G, q, enum, QT_MAJOR
    from mosayq_pad.app import MainWindow, ROLE, CardDelegate, BROWSE_MODES
    if QT_MAJOR == 6:
        from PyQt6.QtTest import QTest
    else:
        from PyQt5.QtTest import QTest
    HAS_QT=True
except ImportError:
    HAS_QT=False


@unittest.skipUnless(HAS_QT,"Qt not installed")
class OrganisationGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=W.QApplication.instance() or W.QApplication([])


    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.store=Store(self.root/"notes.sqlite3")
        self.settings=C.QSettings(str(self.root/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
        self.settings.setValue("open_existing_notes","reader")
        self.settings.setValue("view","list")
        self.settings.setValue("sort","title")
        self.window=MainWindow(self.store,self.settings)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.editor.item_input.clear()
        with patch("mosayq_pad.app.execute",side_effect=AssertionError("Unexpected prompt")):
            self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        self.store.close()
        self.tmp.cleanup()

    def populate(self,n=8):
        for i in range(n):
            self.store.save(replace(Note.new(),title=f"Note {i:03d}",
                                    body="matches" if i%2==0 else "other",
                                    color="blue" if i%2==0 else "yellow"))
        self.window.refresh()
        self.app.processEvents()

    def click(self,row,modifier=None):
        w=self.window
        item=w.notes.item(row)
        w.notes.scrollToItem(item)
        self.app.processEvents()
        QTest.mouseClick(w.notes.viewport(),q("MouseButton","LeftButton"),
                         q("KeyboardModifier","NoModifier") if modifier is None else modifier,
                         w.notes.visualItemRect(item).center())
        self.app.processEvents()

    def test_modes_native_selection_all_range_escape_and_editor(self):
        self.populate()
        w=self.window
        self.assertEqual(w.mode,"details")
        total=self.store.db.total_changes
        for mode in BROWSE_MODES:
            w.set_view_mode(mode)
            self.app.processEvents()
            self.assertEqual(self.settings.value("browse_mode"),mode)
            self.assertEqual(w.delegate.mode,mode)
            self.click(0)
            self.click(2,q("KeyboardModifier","ControlModifier"))
            self.assertEqual(len(w.selected_ids),2,mode)
            self.assertIsNone(w.current)
            self.assertEqual(w.editor_pages.currentIndex(),2)
            self.assertFalse(w.note_actions["reminder"].isVisible())
            self.click(2,q("KeyboardModifier","ControlModifier"))
            self.assertEqual(len(w.selected_ids),1,mode)
            self.click(0)
            self.click(3,q("KeyboardModifier","ShiftModifier"))
            self.assertEqual(len(w.selected_ids),4,mode)
            QTest.keyClick(w.notes,q("Key","Key_A"),q("KeyboardModifier","ControlModifier"))
            self.assertEqual(len(w.selected_ids),8,mode)
            self.assertIn("8 of 8",w.count.text())
            QTest.keyClick(w.notes,q("Key","Key_Escape"))
            self.assertFalse(w.selected_ids)
            self.assertIsNone(w.current)
            self.click(0)
            w.editor.body.setFocus()
            QTest.keyClick(w.editor.body,q("Key","Key_A"),q("KeyboardModifier","ControlModifier"))
            self.assertEqual(len(w.selected_ids),1)
            self.assertTrue(w.editor.body.textCursor().hasSelection())
            self.assertFalse(w.grab().isNull())
        self.assertEqual(self.store.db.total_changes,total)
        self.assertEqual([w.mode_actions[k].shortcut().toString() for k in BROWSE_MODES],
                         ["Ctrl+1","Ctrl+2","Ctrl+3","Ctrl+4"])

    def test_mode_sort_filter_selection_count_and_persist(self):
        self.populate()
        w=self.window
        w.notes.selectAll()
        ids=set(w.selected_ids)
        for mode in BROWSE_MODES:
            w.set_view_mode(mode)
            self.assertEqual(w.selected_ids,ids)
        w.sort.setCurrentIndex(w.sort.findData("color"))
        self.assertTrue(w.secondary_sort_menu.menuAction().isVisible())
        w.secondary_sort.setCurrentIndex(w.secondary_sort.findData("title"))
        self.assertEqual(self.settings.value("secondary_sort"),"title")
        self.assertEqual(w.selected_ids,ids)
        self.assertEqual(w.color_filter.itemText(0),"All colours (8)")
        w.color_filter.setCurrentIndex(w.color_filter.findData("blue"))
        self.assertEqual(len(w.selected_ids),4)
        self.assertEqual(w.color_filter.itemText(0),"All colours (8)")
        self.assertEqual(w.color_filter.itemText(w.color_filter.findData("yellow")),"Butter (4)")
        w.search.setText("matches")
        w.filter_changed()
        self.assertEqual(w.color_filter.itemText(0),"All colours (4)")
        self.assertEqual(w.color_filter.itemText(w.color_filter.findData("yellow")),"Butter (0)")
        w.counts_action.trigger()
        self.assertEqual(w.color_filter.itemText(0),"All colours")
        self.assertFalse(self.settings.value("show_color_counts",type=bool))
        w.select_view("archive")
        self.assertFalse(w.selected_ids)
        self.assertEqual(w.notes.count(),0)

    def test_save_failure_reverts_selection_and_success_flushes(self):
        self.populate()
        w=self.window
        self.click(0)
        ident=w.current.id
        w.begin_edit()
        w.editor.body.setPlainText("Pending edit")
        with patch.object(self.store,"commit_draft",side_effect=OSError("Disk full")), patch.object(w,"error"):
            self.click(1,q("KeyboardModifier","ControlModifier"))
            self.assertEqual(w.selected_ids,{ident})
            self.assertTrue(w.dirty)
            self.assertEqual(w.current.id,ident)
            self.assertEqual(w.editor.body.toPlainText(),"Pending edit")
        with patch("mosayq_pad.app.execute",side_effect=AssertionError("Unexpected prompt")):
            self.click(1,q("KeyboardModifier","ControlModifier"))
        self.assertEqual(len(w.selected_ids),2)
        self.assertIsNone(w.current)
        self.assertEqual(self.store.get(ident).body,"Pending edit")

    def test_batch_selected_dialog_cancel_then_success_no_hidden_targets(self):
        self.populate()
        w=self.window
        self.click(0)
        self.click(1,q("KeyboardModifier","ControlModifier"))
        ids=set(w.selected_ids)
        with patch("mosayq_pad.app.confirm",return_value=False):
            w.trash()
        self.assertEqual(len(self.store.query()),8)
        with patch("mosayq_pad.app.confirm",return_value=True):
            w.trash()
        self.assertEqual({n.id for n in self.store.query("trash")},ids)
        self.assertEqual(len(self.store.query()),6)
        self.assertEqual(w.view,"all")
        self.assertEqual(len(w.selected_ids),1)
        self.assertFalse(ids & w.selected_ids)
        self.assertIn(w.current.id,w.selected_ids)
        w.select_view("trash")
        w.notes.selectAll()
        with patch("mosayq_pad.app.confirm",return_value=False):
            w.delete_permanent()
        self.assertEqual(len(self.store.query("trash")),2)
        w.trash()
        self.assertEqual(len(self.store.query()),8)

    def test_selected_export_exact_and_cancel(self):
        self.populate()
        w=self.window
        self.click(0)
        self.click(2,q("KeyboardModifier","ControlModifier"))
        target=self.root/"selected.md"
        with patch.object(W.QFileDialog,"getSaveFileName",return_value=("","")):
            w.export_selected(False)
        self.assertFalse(target.exists())
        with patch.object(W.QFileDialog,"getSaveFileName",return_value=(str(target),"Markdown (*.md)")):
            w.export_selected(False)
        text=target.read_text()
        self.assertIn("Note 000",text)
        self.assertIn("Note 002",text)
        self.assertNotIn("Note 001",text)

    def test_batch_recolour_tags_and_counts(self):
        self.populate()
        w=self.window
        w.notes.selectAll()
        with patch("mosayq_pad.app.execute",return_value=1):
            w.batch_dialog("color")  # first choice is Neutral
        self.assertEqual(w.color_filter.itemText(w.color_filter.findData("neutral")),"Neutral (8)")
        self.assertEqual(w.color_filter.itemText(w.color_filter.findData("blue")),"Sky (0)")
        with patch.object(W.QInputDialog,"getText",return_value=("Work, Ideas",True)):
            w.batch_dialog("add_tags")
        self.assertTrue(all(n.tags==["Work","Ideas"] for n in self.store.all()))
        with patch.object(W.QInputDialog,"getText",return_value=("work",True)):
            w.batch_dialog("remove_tags")
        self.assertTrue(all(n.tags==["Ideas"] for n in self.store.all()))

    def test_changed_filter_cancels_selection_action(self):
        self.populate()
        w=self.window
        w.notes.selectAll()
        w.search.setText("matches")
        # Search timer has not fired: snapshot must apply it and abort the action.
        with patch("mosayq_pad.app.confirm",return_value=True) as ask:
            w.trash()
            ask.assert_not_called()
        self.assertEqual(len(self.store.query()),8)
        self.assertEqual(len(w.selected_ids),4)
        self.assertIn("Selection changed",w.statusBar().currentMessage())

    def test_selected_individual_archived_trash_and_delete(self):
        for i in range(4):
            self.store.save(replace(Note.new(),title=f"Trash {i}",state="trashed"))
        self.store.save(replace(Note.new(),title="Archived",state="archived"))
        w=self.window
        w.select_view("trash")
        self.click(0)
        self.click(1,q("KeyboardModifier","ControlModifier"))
        ids=set(w.selected_ids)
        self.assertFalse(w.batch_actions["color"].isVisible())
        self.assertFalse(w.note_actions["duplicate"].isVisible())
        with patch.object(W.QInputDialog,"getItem",return_value=("Markdown (.md)",True)), patch.object(W.QFileDialog,"getExistingDirectory",return_value=str(self.root)):
            w.export_selected(True)
        folder=next(self.root.glob("Mosayq-Pad-notes-*"))
        self.assertEqual(len(list(folder.glob("*.md"))),2)
        with patch("mosayq_pad.app.confirm",return_value=True):
            w.delete_permanent()
        self.assertEqual(len(self.store.all()),3)
        self.assertTrue(all(self.store.get(i) is None for i in ids))
        self.assertEqual(len(self.store.query("archive")),1)

    def test_preview_strikeout_and_theme(self):
        w=self.window
        note=self.store.save(replace(Note.new("checklist"),title="Checklist",
                                     items=[{"text":"Finished","done":True},{"text":"Open","done":False}]))
        doc=CardDelegate.preview_document(note,w.font(),G.QColor("black"),200,100)
        first=doc.begin().begin().fragment()
        second=doc.begin().next().begin().fragment()
        self.assertTrue(first.charFormat().fontStrikeOut())
        self.assertFalse(second.charFormat().fontStrikeOut())
        w.refresh()
        from native_palette_probe import platform_palette
        for theme in ("Dark","Light","System"):
            with platform_palette(self.app,theme):
                for mode in BROWSE_MODES:
                    w.set_view_mode(mode)
                    self.app.processEvents()
                    self.assertFalse(w.grab().isNull())

    def test_293_note_browse_and_select_visible(self):
        self.populate(293)
        w=self.window
        w.notes.selectAll()
        self.assertEqual(len(w.selected_ids),293)
        w.set_view_mode("large-grid")
        self.assertEqual(len(w.selected_ids),293)
        w.color_filter.setCurrentIndex(w.color_filter.findData("yellow"))
        self.assertEqual(len(w.selected_ids),146)
        self.assertEqual(w.notes.count(),146)
        w.archive()
        self.assertEqual(len(self.store.query("archive")),146)
        self.assertEqual(len(self.store.query()),147)
