import os,time,json,statistics
from pathlib import Path
from tempfile import TemporaryDirectory
from dataclasses import replace
from mosayq_pad import VERSION
from mosayq_pad.storage import Store,Note,new_item
from mosayq_pad.app import MainWindow
from mosayq_pad.qt import QtWidgets as W,QtCore as C,enum,QT_MAJOR
from mosayq_pad.calendar_ui import today
app=W.QApplication([])
assert QT_MAJOR==6
def duration(fn):
 a=time.perf_counter();fn();app.processEvents();return round((time.perf_counter()-a)*1000,2)
for k in (0,1,300,3000):
 with TemporaryDirectory() as t:
  p=Path(t);s=Store(p/"notes.sqlite3")
  f=s.create_folder("Folder")
  notes=[replace(Note.new("checklist" if i%5==0 else "text"),title=f"Note {i} "+("Straße" if i%3==0 else ""),body="" if i%5==0 else "Body alpha 😀 Café "+str(i),items=[new_item("Checklist alpha")] if i%5==0 else [],tags=["sample"],folder_id=f if i%3==0 else None,calendar_date=today() if i%11==0 else None,state="archived" if i%19==0 else "active") for i in range(k)]
  s.import_notes(notes)
  settings=C.QSettings(str(p/"settings.ini"),enum(C.QSettings,"Format","IniFormat"));settings.setValue("backups/frequency","off")
  a=time.perf_counter()
  w=MainWindow(s,settings);w.resize(1100,800);w.show();app.processEvents()
  startup=round((time.perf_counter()-a)*1000,2)
  # Measure persisted decoding, not just in-memory queries.
  decode=statistics.median(duration(s.all) for _ in range(3))
  modes=duration(lambda:[w.set_view_mode(x) for x in ("grid","details","list","large-grid")])
  def search():
   w.search.setText("alpha");w.filter_changed();w.search.clear();w.filter_changed()
  search_ms=duration(search)
  calendar_ms=duration(lambda:(w.select_view("calendar"),w.select_view("all")))
  if k:
   w.show_note(s.all()[0]);w.begin_edit()
   edit_ms=duration(lambda:(w.editor.title.setText("Edited"),w.flush()))
  else:edit_ms=0
  print(json.dumps(dict(version=VERSION,count=k,startup_ms=startup,decode_ms=decode,modes_ms=modes,search_ms=search_ms,calendar_ms=calendar_ms,edit_ms=edit_ms)),flush=True)
  w.close();w.deleteLater();app.processEvents();s.close()
