"""Generate with exact 0.2.1; verify and exercise real backup manager with 0.2.3."""
import json,os,shutil,sys,time
from pathlib import Path
from dataclasses import replace
from datetime import date
from mosayq_pad import VERSION
from mosayq_pad.storage import Store, Note, new_item, now
from mosayq_pad.recurrence import make_rule,first_alarm_pair,stamp
from mosayq_pad.backups import Repository, default_destination, choose_destination, profile_id, verify_bundle, recover_notes, fingerprint
from mosayq_pad.drafts import DraftJournal
from mosayq_pad.qt import QtWidgets as W,QtCore as C,enum,QT_MAJOR
from mosayq_pad.backup_ui import BackupManager,Policy
from mosayq_pad.app import MainWindow

root=Path(sys.argv[1]).resolve();root.mkdir(exist_ok=True)
parent=root/"parent";custom=root/"parent-custom"
if sys.argv[2]=="seed":
 assert VERSION=="0.2.1"
 custom.mkdir()
 s=Store(parent/"notes.sqlite3")
 group=s.change_group("new",name="Project")
 s.change_group("new",name="Empty group")
 folder=s.create_folder("Folder",group)
 s.create_folder("Empty folder")
 s.change_folder_details(folder,icon="star",expected=s.folder_details)
 title=s.save(replace(Note.new(),title="Destination",body="Literal <b>😀\r\nUnicode\u00a0source",folder_id=folder,pinned=True))
 a=date(2024,1,31)
 check=s.save(replace(Note.new("checklist"),title="To do",items=[new_item("[[Destination]]",True),new_item("Remaining")],folder_id=folder,important=True,my_day_date="2026-12-30",due_date=a.isoformat(),calendar_date=a.isoformat(),calendar_repeat=make_rule("monthly",a),link_bindings={"destination":title.id}))
 check=s.set_task_schedule(check,check.due_date,{"anchor":a.isoformat(),"recurrence":make_rule("monthly",a)})
 rule={"kind":"timed","anchor":"2024-01-31T09:30","zone":"Europe/London","recurrence":make_rule("daily",a,end={"kind":"count","value":3}),"slot":None}
 check=s.change_reminder(check.id,check.reminder_token,"schedule",rule=rule,value=stamp(first_alarm_pair(rule)[1]))
 check=s.change_reminder(check.id,check.reminder_token,"snooze",value="2024-02-01T12:00:00Z",moment="2024-01-31T10:00:00Z")
 s.save(replace(Note.new(),title="Archived",body="Archive",state="archived"))
 s.save(replace(Note.new(),title="Trashed",body="Trash",state="trashed",trashed_from="archived"))
 s.save(replace(Note.new(),title="Completed",body="Complete",completed=True,completed_at=now()))
 DraftJournal(parent).write(title,replace(title,body=title.body+"\nPending text"))
 settings=C.QSettings(str(parent/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
 settings.setValue("pane_layout","stacked");settings.setValue("backups/frequency","off");settings.sync()
 doc=s.document()
 (root/"parent.json").write_text(json.dumps(doc,ensure_ascii=False),encoding="utf-8")
 points=[]
 for dest in (default_destination(parent),choose_destination(custom)):
  repo=Repository(dest,profile_id(parent));p=repo.run(s.path,manual=True).path
  m,n,_=verify_bundle(p);points.append({"path":str(p),"fingerprint":m["fingerprint"]})
 (root/"points.json").write_text(json.dumps(points))
 s.close()
 print("Exact source generated schema11 profile:",len(doc["notes"]),"notes, groups, folders, recurrence, snooze, UUID link, draft, two independently verified points")
else:
 assert VERSION=="0.2.3" and QT_MAJOR==6
 stage=root/"stage";shutil.copytree(parent,stage)
 doc=json.loads((root/"parent.json").read_text())
 old=Store.validate_document(doc)
 s=Store(stage/"notes.sqlite3")
 by_id=lambda ns:{n.id:n for n in ns}
 assert by_id(s.all())==by_id(old)
 assert s.folder_details==(old.groups,old.attributes) and s.folders==old.folders and s.palette==old.palette
 assert s.migration_snapshot is None and s.db.execute("PRAGMA user_version").fetchone()==(11,)
 j=DraftJournal(stage);b,d,pending,tags=j.read();assert j.classify(s,b,d,pending)=="resume"
 assert d.body==b.body+"\nPending text"
 print("Canonical schema11 same-version layout opened: exact records, catalogue, pending draft, no migration")
 for i,point in enumerate(json.loads((root/"points.json").read_text())):
  m,n,_=verify_bundle(Path(point["path"]))
  assert m["schema"]==11 and m["fingerprint"]==point["fingerprint"] and by_id(n)==by_id(old)
  dest=root/f"old-recovery-{i}";recover_notes(n,dest)
  r=Store(dest/"notes.sqlite3");assert by_id(r.all())==by_id(old) and r.folder_details==s.folder_details;r.close()
  print("Historical point",i,"exact recovery",m["fingerprint"])
 # Preserve the original, and exercise actual recovery on a separate subprocess.
 # For policy test only, clear the working-copy journal after confirming resumability.
 j.clear()
 app=W.QApplication([]);settings=C.QSettings(str(stage/"settings.ini"),enum(C.QSettings,"Format","IniFormat"))
 w=MainWindow(s,settings);w.show();app.processEvents()
 c=w.backups;c.debounce.stop();c.periodic.stop()
 d=BackupManager(w);d.show();app.processEvents()
 ext=root/"stage-custom";ext.mkdir()
 def wait():
  end=time.monotonic()+12
  while c.busy and time.monotonic()<end:app.processEvents();time.sleep(.01)
  app.processEvents();assert not c.busy,c.warning()
 for i,dest in enumerate((None,choose_destination(ext))):
  d.policy=Policy("daily",14,dest)
  d.location.setText(d.policy.path_label(stage));d.frequency.setCurrentIndex(d.frequency.findData("daily"))
  for attempt in range(2):
   d.apply_policy();wait();assert c.warning() is None,c.warning()
   print("Apply Policy",i,attempt,c.last.status)
  d.backup_now();wait();assert c.warning() is None,c.warning()
  m,n,_=verify_bundle(c.last.path);assert m["schema"]==11 and by_id(n)==by_id(old)
  rec=root/f"new-recovery-{i}";recover_notes(n,rec)
  ss=Store(rec/"notes.sqlite3");assert by_id(ss.all())==by_id(old) and ss.folder_details==s.folder_details;ss.close()
  print("Manual point and independent recovery",i,"PASS",m["fingerprint"])
 d.close();d.deleteLater();w.close();s.close()
 print("Parent draft and both original points retained; new profile backups independently verified.")
