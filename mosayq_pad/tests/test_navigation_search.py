"""0.1.9 independent navigation and search presentation contracts."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from mosayq_pad.storage import Note,Store,new_item
from mosayq_pad import search_results as m
from mosayq_pad.qt import QtCore as C,QtWidgets as W,QT_MAJOR,enum,q
from mosayq_pad.app import MainWindow,ROLE,MATCH_ROLE,BROWSE_MODES,utf16_offset
from mosayq_pad.calendar_ui import today
if QT_MAJOR==5:from PyQt5.QtTest import QTest
else:from PyQt6.QtTest import QTest

class MatchModel(unittest.TestCase):
    def test_unicode_nonbmp_casefold_overlap(self):
        self.assertEqual(list(m.folded_ranges("😀Straße","strasse")),[(1,7)])
        self.assertEqual(utf16_offset("😀Straße",1),2)
        self.assertEqual(list(m.folded_ranges("banana","ana")),[(1,4),(3,6)])
        self.assertEqual(list(m.folded_ranges("ß","s")),[(0,1)])

    def test_bound_and_paging(self):
        n=replace(Note.new(),title="heading",body="a"*25000+"Straße"+" tail "*99)
        s=m.summarize(n,"STRASSE")
        e=s.excerpt()
        self.assertTrue(e.text.startswith("…") and e.text.endswith("…"))
        self.assertIn("Straße",e.text)
        self.assertEqual(e.text[e.spans[0][0]:e.spans[0][1]],"Straße")
        self.assertLessEqual(len(e.text),182)
        n=replace(n,body="hit "*500)
        hits,more=m.choices(n,"hit","body",60)
        self.assertEqual(len(hits),60)
        self.assertEqual(hits[0].start,240)
        self.assertTrue(more)

    def test_checklist_tags_and_title(self):
        item=new_item("checked Straße");item["done"]=True
        n=replace(Note.new("checklist"),title="Project",items=[item],tags=["x&y"])
        s=m.summarize(n,"project strasse x&y ☑")
        self.assertEqual(set(s.kinds),{"title","item","tag"})
        self.assertEqual(s.first["item"].ident,item["id"])
        self.assertTrue(m.summarize(n,"☑").first["item"].status)
        self.assertIn("checked",s.excerpt("item").text)
        self.assertEqual(m.summarize(n,"absent").kinds,())

class NavigationSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=W.QApplication.instance() or W.QApplication([])
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.store=Store(self.root/"notes.sqlite3")
        self.settings=C.QSettings(str(self.root/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
        self.open()
    def open(self):
        self.w=MainWindow(self.store,self.settings);self.w.resize(1280,850);self.w.show();self.w.activateWindow();self.app.processEvents()
    def tearDown(self):
        self.w.close();self.w.deleteLater();self.app.processEvents();self.store.close();self.tmp.cleanup()
    def restart(self):
        self.assertTrue(self.w.close());self.w.deleteLater();self.app.processEvents();self.open()
    def save(self,kind="text",**kw):
        n=self.store.save(replace(Note.new(kind),**kw));self.w.refresh();return n
    def press(self,widget,key,mods):
        widget.setFocus();self.app.processEvents()
        QTest.keyClick(widget,q("Key",key),mods);self.app.processEvents()
    def query(self,text):
        self.w.search.setText(text)
        self.assertTrue(self.w.filter_changed())
        self.app.processEvents()
    def group(self,key):
        self.w.match_type.setCurrentIndex(self.w.match_type.findData(key));self.app.processEvents()
    def ids(self):
        return [self.w.notes.item(i).data(ROLE).id for i in range(self.w.notes.count())]
    def select(self,n,mouse=False):
        item=next(self.w.notes.item(i) for i in range(self.w.notes.count()) if self.w.notes.item(i).data(ROLE).id==n.id)
        if mouse:
            self.w.notes.scrollToItem(item);self.app.processEvents()
            QTest.mouseClick(self.w.notes.viewport(),q("MouseButton","LeftButton"),pos=self.w.notes.visualItemRect(item).center())
        else:self.w.notes.setCurrentItem(item,enum(C.QItemSelectionModel,"SelectionFlag","ClearAndSelect"))
        self.app.processEvents()
    def test_actual_shortcuts_sidebar_and_layout(self):
        n=self.save(title="Test",body="unchanged")
        self.select(n)
        ctrl=q("KeyboardModifier","ControlModifier");shift=q("KeyboardModifier","ShiftModifier");none=q("KeyboardModifier","NoModifier")
        self.press(self.w.editor.body,"Key_L",ctrl)
        self.assertEqual(self.w.pane_layout,"stacked")
        self.press(self.w.editor.body,"Key_F9",none)
        self.assertFalse(self.w.sidebar_visible)
        self.press(self.w.editor.body,"Key_F9",shift)
        self.assertEqual(self.w.sidebar_position,"right");self.assertFalse(self.w.sidebar_visible)
        self.assertEqual(self.store.get(n.id),n)
        self.press(self.w.editor.body,"Key_Tab",ctrl)
        self.assertEqual(self.w.view,"pinned")
        self.press(self.w.search,"Key_Tab",ctrl|shift)
        self.assertEqual(self.w.view,"all")
        self.restart()
        self.assertEqual(self.w.sidebar_position,"right");self.assertFalse(self.w.sidebar_visible)
        self.assertEqual(self.w.pane_layout,"stacked")
        self.press(self.w.search,"Key_F9",none)
        self.assertTrue(self.w.sidebar_visible);self.assertEqual(self.w.splitter.indexOf(self.w.sidebar),1)
    def test_dynamic_category_menu_and_cycle(self):
        ident=self.store.create_folder("A & B")
        self.save(title="x",tags=["a&b"],folder_id=ident)
        self.assertIn(("folder",ident),self.w.category_actions)
        self.assertIn(("tag","a&b"),self.w.category_actions)
        self.w.category_actions[("folder",ident)].trigger()
        self.assertEqual((self.w.view,self.w.tag),("folder",ident))
        self.assertEqual(sum(a.isChecked() for a in self.w.category_actions.values()),1)
        keys=[k for k,_ in self.w.category_entries()]
        self.w.choose_category(keys[-1]);self.w.cycle_category(1)
        self.assertEqual((self.w.view,self.w.tag),keys[0])
        self.w.cycle_category(-1);self.assertEqual((self.w.view,self.w.tag),keys[-1])
    def test_startup_and_invalid_setting(self):
        self.settings.setValue("startup_screen","calendar");self.restart()
        self.assertEqual(self.w.view,"calendar");self.assertEqual(self.w.calendar_day,today())
        self.settings.setValue("startup_screen","invalid");self.restart()
        self.assertEqual(self.w.view,"all")
    def test_group_counts_and_original_order(self):
        a=self.save(title="Straße",body="other")
        b=self.save(title="Other",body="😀 "+"a"*1400+" Straße")
        c=self.save(title="Other",tags=["Straße"])
        d=self.save("checklist",title="Other",items=[new_item("Straße")])
        e=self.save(title="Straße",body="Straße")
        self.query("STRASSE")
        self.assertEqual(self.ids(),[n.id for n in self.store.query(search="STRASSE")])
        self.assertEqual(self.w.match_type.itemText(0),"All matches (5)")
        self.assertEqual(self.w.match_type.itemText(1),"Title (2)")
        self.group("body");self.assertEqual(set(self.ids()),{b.id,e.id})
        self.group("tag");self.assertEqual(self.ids(),[c.id])
        self.group("item");self.assertEqual(self.ids(),[d.id])
        self.w.submit_search();self.assertEqual(self.w.search_group,"all")
        self.assertEqual(len(self.ids()),5)
        self.group("body")
        self.query("other");self.assertEqual(self.w.search_group,"all")
        self.query(" ");self.assertTrue(self.w.match_type.isHidden())
        self.assertEqual(self.store.get(a.id),a)
    def test_match_reveal_no_edit_or_find_mutation(self):
        n=self.save(title="Heading",body="😀"+"a"*1500+" Straße")
        self.query("STRASSE");self.group("body")
        self.select(n,mouse=True)
        self.assertIsNotNone(self.w.editor.global_hit)
        self.assertEqual(self.w.editor.global_hit.start,1502)
        self.assertFalse(self.w.dirty)
        self.w.editor.open_find();self.w.editor.find_input.setText("Heading")
        self.assertTrue(self.w.reveal_first_search_match())
        self.assertEqual(self.w.editor.find_input.text(),"Heading")
        self.assertEqual(self.store.get(n.id),n)
        self.query("");self.assertIsNone(self.w.editor.global_hit)
    def test_hidden_checked_match_and_modes(self):
        i=new_item("needle");i["done"]=True
        n=self.save("checklist",title="heading",items=[i,new_item("other")])
        self.query("needle");self.group("item");self.select(n)
        self.w.editor.hide_done.setChecked(True)
        self.assertTrue(self.w.reveal_first_search_match())
        self.assertEqual(self.w.editor.search_revealed,i["id"])
        self.assertEqual(self.w.editor.checks.count(),2)
        for mode in BROWSE_MODES:
            self.w.set_view_mode(mode);self.app.processEvents()
            self.assertEqual(self.ids(),[n.id]);self.assertIsNotNone(self.w.notes.item(0).data(MATCH_ROLE))
        self.query("");self.assertEqual(self.w.editor.checks.count(),1)
        self.assertEqual(self.store.get(n.id),n)
    def test_calendar_group_day_and_recurrence(self):
        n=self.save(title="match",calendar_date=today(),calendar_repeat="daily")
        self.save(title="other",body="match",calendar_date="2000-01-01")
        self.w.select_view("calendar");self.query("match")
        self.assertEqual(self.ids(),[n.id]);self.assertEqual(self.w.match_type.itemText(0),"All matches (1)")
        self.group("body");self.assertEqual(self.ids(),[])
        self.group("all");self.assertEqual(self.ids(),[n.id])
    def test_failure_gate(self):
        n=self.save(title="needle",body="needle")
        self.query("needle");self.select(n)
        self.group("body")
        with patch.object(self.w,"flush",return_value=False):
            self.w.search.setText("else");self.assertFalse(self.w.filter_changed())
            self.assertEqual(self.w.search.text(),"needle");self.assertEqual(self.w.search_group,"body")
        with patch.object(self.w,"prepare_leave",return_value=False):
            self.w.cycle_category(1)
            self.assertEqual(self.w.view,"all");self.assertEqual(self.w.current.id,n.id)
    def test_keys_multiple_controls_and_modal(self):
        n=self.save(title="heading",body="body")
        self.select(n)
        ctrl=q("KeyboardModifier","ControlModifier");shift=q("KeyboardModifier","ShiftModifier")
        for field in (self.w.editor.title,self.w.editor.body,self.w.notes,self.w.nav,self.w.search):
            self.w.choose_category(("all",None));self.select(n)
            self.press(field,"Key_Tab",ctrl);self.assertEqual(self.w.view,"pinned")
            self.press(self.w.search,"Key_Tab",ctrl|shift);self.assertEqual(self.w.view,"all")
        d=W.QDialog(self.w);d.setModal(True);edit=W.QLineEdit(d);d.show();self.app.processEvents()
        self.press(edit,"Key_Tab",ctrl);self.assertEqual(self.w.view,"all");d.close()
        self.assertEqual(self.store.get(n.id),n)
    def test_chooser_multiple_hits_and_tags(self):
        n=self.save(title="heading",body="needle first needle second",tags=["tag,needle"])
        self.query("needle");self.group("body");self.select(n)
        def choose(dialog):
            listing=dialog.findChild(W.QListWidget);self.assertEqual(listing.count(),2)
            listing.setCurrentRow(1);return True
        with patch("mosayq_pad.app.execute",side_effect=choose):
            self.w.note_actions["search_match"].trigger()
        self.assertEqual(self.w.editor.global_hit.start,13)
        self.group("tag");self.assertTrue(self.w.reveal_first_search_match())
        self.assertEqual(self.w.editor.tags.selectedText(),"needle")
        self.assertFalse(self.w.dirty);self.assertEqual(self.store.get(n.id),n)
    def test_reader_derived_title_and_trash_menu(self):
        n=self.save(body="😀 needle\nother")
        self.w.set_open_mode("reader");self.query("needle");self.select(n,mouse=True)
        self.assertFalse(self.w.editing);self.assertEqual(self.w.editor.global_hit.kind,"title")
        t=self.save(title="needle",state="trashed")
        self.w.select_view("trash");self.assertTrue(self.w.empty_trash_action.isEnabled())
        self.select(t,mouse=True);self.assertFalse(self.w.editing)
        self.w.toggle_sidebar();self.assertTrue(self.w.empty_trash_action.isEnabled())
        self.w.select_view("all");self.assertFalse(self.w.empty_trash_action.isEnabled())
        self.assertEqual(self.store.get(t.id),t)
