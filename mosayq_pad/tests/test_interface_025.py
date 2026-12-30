"""Regression gates for the 0.2.5 presentation-only consolidation."""
from dataclasses import replace
import unittest
from mosayq_pad.tests.test_category_024 import WindowFixture, QTest, W, C, G, q
from mosayq_pad.app import MainWindow, ROLE
from mosayq_pad.presentation import NAV_HEADER, NAV_SECTION, NAV_COUNT
from mosayq_pad.storage import new_item


def actions(menu):
    for a in menu.actions():
        if not a.isSeparator():
            yield a
            if a.menu():
                yield from actions(a.menu())


def popup(menu, window, app):
    menu.popup(window.mapToGlobal(C.QPoint(12, 12)))
    app.processEvents()
    result = list(menu.actions())
    menu.hide()
    app.processEvents()
    return result


class InterfaceConsolidation(unittest.TestCase):
    def test_menu_inventory_and_shortcuts(self):
        with WindowFixture() as f:
            w = f.window
            self.assertEqual([a.text().replace("&","") for a in w.menuBar().actions()],
                             ["File","Edit","Note","Folder","Navigate","View","Help"])
            all_actions = list(actions(w.menuBar()))
            for a in (*w.note_actions.values(), *w.batch_actions.values(), w.stop_repeat_action,
                      w.next_task_action, w.empty_trash_action):
                self.assertIn(a, all_actions)
            keys = ["Ctrl+N","Ctrl+Shift+N","Ctrl+S","Ctrl+Q","F2","Ctrl+Shift+F","Ctrl+P",
                    "Ctrl+Shift+D","Ctrl+Shift+A","Ctrl+Shift+Delete","Ctrl+R","Ctrl+Z",
                    "Ctrl+Shift+Z","Ctrl+Y","F3","Shift+F3","Ctrl+F","Alt+Left","Alt+Right",
                    "Ctrl+1","Ctrl+2","Ctrl+3","Ctrl+4","Ctrl+L","F9","Shift+F9",
                    "Ctrl+Tab","Ctrl+Shift+Tab","F1","Shift+F1"]
            for key in keys:
                found = {id(a) for a in all_actions if any(k==G.QKeySequence(key) for k in a.shortcuts())}
                self.assertEqual(len(found),1,key)

    def test_compact_header_and_controls(self):
        with WindowFixture() as f:
            w = f.window
            for width,height in ((960,693),(850,600)):
                w.resize(width,height);f.app.processEvents()
                self.assertEqual(w.width(),width)
                brand_group = w.brand_icon.parentWidget()
                self.assertGreaterEqual(brand_group.width(),brand_group.sizeHint().width())
                self.assertLessEqual(brand_group.mapTo(w,C.QPoint()).x()+brand_group.width(),
                                     w.search.mapTo(w,C.QPoint()).x())
                self.assertGreater(w.search.width(),60)
                self.assertLessEqual(w.new_check.mapTo(w,C.QPoint()).x()+w.new_check.width(),w.width())
                for b in (w.color_button,w.sort_button,w.mode_button):
                    self.assertTrue(b.isVisible())
                    self.assertLessEqual(b.geometry().right(),b.parentWidget().rect().right())
                self.assertFalse(w.sort.isVisible());self.assertFalse(w.color_filter.isVisible())
                f.edit(f.text)
                self.assertTrue(w.editor.more.isVisible())
                self.assertGreaterEqual(w.editor.more.width(),w.editor.more.minimumSizeHint().width())
                f.edit(f.check)
                self.assertTrue(w.editor.check_tools.isVisible())

    def test_sidebar_collapse_persistence_and_navigation(self):
        with WindowFixture() as f:
            w = f.window
            def header():
                return next(w.nav.item(i) for i in range(w.nav.count())
                            if w.nav.item(i).data(NAV_HEADER) and w.nav.item(i).data(NAV_SECTION)=="notes")
            def note_items():
                return [w.nav.item(i) for i in range(w.nav.count())
                        if w.nav.item(i).data(NAV_SECTION)=="notes" and w.nav.item(i).data(ROLE) is not None]
            QTest.mouseClick(w.nav.viewport(),q("MouseButton","LeftButton"),pos=w.nav.visualItemRect(header()).center())
            f.app.processEvents()
            self.assertIn("notes",w.collapsed_sections)
            self.assertTrue(all(i.isHidden() for i in note_items()))
            self.assertIn(("pinned",None),dict(w.category_entries()))
            w.category_actions[("pinned",None)].trigger();f.app.processEvents()
            self.assertEqual(w.view,"pinned");self.assertNotIn("notes",w.collapsed_sections)
            w.choose_category(("all",None));w.set_section_expanded("notes",False)
            w.settings.sync();settings=w.settings
            w.close();w.deleteLater();f.app.processEvents()
            f.window=w=MainWindow(f.store,settings);w.show();f.app.processEvents()
            self.assertIn("notes",w.collapsed_sections)
            self.assertTrue(all(i.isHidden() for i in note_items()))
            w.next_category_action.trigger();f.app.processEvents()
            self.assertEqual(w.view,"pinned")
            self.assertNotIn("notes",w.collapsed_sections)
            self.assertTrue(any(w.nav.item(i).data(NAV_COUNT) is not None for i in range(w.nav.count())))

    def test_local_choice_menus_and_calendar(self):
        with WindowFixture() as f:
            w = f.window
            before = f.store.all()
            w.mode_actions["list"].trigger();f.app.processEvents()
            self.assertEqual(w.mode,"list")
            self.assertEqual(w.mode_button.text(),"List")
            opts = popup(w.sort_by_menu,w,f.app)
            opts[w.sort.findData("title")].trigger()
            self.assertEqual(w.sort.currentData(),"title")
            self.assertIn("Title",w.sort_button.text())
            opts = popup(w.popup_group_menu,w,f.app)
            opts[w.group_choice.findData("due")].trigger()
            self.assertEqual(w.group_by,"due")
            w.reverse_action.trigger()
            self.assertTrue(w.reverse_sort)
            self.assertIn("Reverse",w.group_status.text())
            options = popup(w.color_button.menu(),w,f.app)
            options[1].trigger()
            self.assertEqual(w.color_filter.currentIndex(),1)
            self.assertEqual(w.color_button.text(),w.color_filter.currentText())
            self.assertEqual(w.color_button.toolTip(),w.color_filter.currentText())
            opts = popup(w.color_filter_menu,w,f.app)
            self.assertTrue(opts[1].isChecked());opts[0].trigger()
            w.select_view("calendar");f.app.processEvents()
            self.assertFalse(w.mode_button.isVisible());self.assertFalse(w.display_menu.menuAction().isVisible())
            self.assertFalse(w.popup_group_menu.isEnabled())
            w.select_view("all");f.app.processEvents()
            self.assertTrue(w.mode_button.isVisible());self.assertEqual(w.mode,"list")
            self.assertEqual(w.group_by,"due")
            self.assertEqual(f.store.all(),before)

    def test_contextual_single_and_multiple_operations(self):
        with WindowFixture() as f:
            w = f.window
            f.edit(f.text)
            for key in ("complete","pin","duplicate","archive","trash","move_folder","due_date"):
                self.assertIn(w.note_actions[key],list(actions(w.editor_more_menu)))
            w.note_actions["pin"].trigger();self.assertTrue(w.flush())
            self.assertTrue(f.store.get(f.text.id).pinned)
            w.select_view("all");w.notes.selectAll();f.app.processEvents()
            self.assertEqual(w.selected_ids,{f.text.id,f.check.id})
            self.assertTrue(w.multi_quick["complete"].isVisible())
            self.assertTrue(w.multi_quick["complete"].isEnabled())
            self.assertIn(w.batch_actions["complete"],list(actions(w.multi_menu)))
            self.assertFalse(w.note_actions["delete"].isVisible())
            w.multi_quick["complete"].click();f.app.processEvents()
            self.assertTrue(all(f.store.get(i).completed for i in (f.text.id,f.check.id)))
            self.assertEqual(w.multi_quick["complete"].text(),"Incomplete")
            w.multi_quick["complete"].click();f.app.processEvents()
            self.assertFalse(any(f.store.get(i).completed for i in (f.text.id,f.check.id)))

    def test_checklist_preferences_in_native_menu(self):
        with WindowFixture() as f:
            w = f.window
            note = f.store.save(replace(f.check,items=[new_item("Zebra",True),new_item("Alpha")]))
            f.edit(note);e=w.editor
            self.assertFalse(e.item_order.isVisible());self.assertFalse(e.hide_done.isVisible())
            opts=popup(e.check_popup,w,f.app)
            order=next(a.menu() for a in opts if a.menu() and a.text()=="Order")
            order.actions()[1].trigger();f.app.processEvents()
            self.assertEqual(e.item_order.currentData(),"title")
            self.assertEqual(e.checks.item(0).text(),"Alpha")
            opts=popup(e.check_popup,w,f.app)
            next(a for a in opts if a.text()=="Hide completed items").trigger()
            self.assertEqual(e.checks.count(),1);self.assertTrue(e.hide_done.isChecked())
            self.assertEqual(f.store.get(note.id).items,note.items)
            w.select_view("all")
            trashed=f.store.save(replace(note,state="trashed"))
            w.select_view("trash");w.show_note(trashed);f.app.processEvents()
            self.assertTrue(e.check_tools.isVisible())
            opts=popup(e.check_popup,w,f.app)
            self.assertEqual([a.text() for a in opts],["Order","Hide completed items"])
            self.assertTrue(next(a for a in opts if a.text()=="Hide completed items").isChecked())
