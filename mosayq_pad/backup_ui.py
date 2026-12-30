"""Native Backup Manager and bounded background scheduler."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from datetime import datetime, timezone
import os
import re
import threading

from .qt import QtCore as C, QtGui as G, QtWidgets as W, enum, q, execute
from .backups import (BackupError, Cancelled, Result, Destination, Repository, Entry, BUNDLE,
                      EXTERNAL_NAME, PROFILE_ID, INTERVALS, RETENTIONS, clock, utc,
                      default_destination, choose_destination, profile_id, verify_bundle,
                      recover_notes, path_dir, PAYLOAD, identity, read_backup_file, file_signature)
from .storage import Store, MAX_IMPORT, SCHEMA
from .safety import atomic_text
from .knowledge import strict_json

FREQUENCIES={"hourly":"Every hour","six-hourly":"Every 6 hours","daily":"Daily","weekly":"Weekly","off":"Off"}

def as_local(value):
    return utc(value).astimezone().strftime("%d %b %Y, %H:%M:%S") if value else "—"

def message_for(exc):
    if isinstance(exc,BackupError):return str(exc)
    if isinstance(exc,PermissionError):return "Backup permission denied; check destination access."
    if isinstance(exc,FileNotFoundError):return "Backup destination unavailable; reconnect it or choose a location."
    if isinstance(exc,OSError):
        code=f" (errno {exc.errno})" if exc.errno is not None else ""
        return "Backup I/O failure"+code+"; check available space and destination."
    return "Backup data could not be validated; existing recovery points retained."

@dataclass(frozen=True)
class Policy:
    frequency: str = "daily"
    retention: int = 14
    external: Destination | None = None
    invalid_destination: bool = False

    @classmethod
    def load(cls,settings):
        frequency=settings.value("backups/frequency","daily")
        if not isinstance(frequency,str) or frequency not in INTERVALS:frequency="daily"
        try:retention=int(settings.value("backups/retention",14))
        except (ValueError,TypeError):retention=14
        if retention not in RETENTIONS:retention=14
        path=settings.value("backups/path","")
        destination=None;invalid=False
        if path:
            try:
                path=Path(str(path))
                if not path.is_absolute() or path.name!=EXTERNAL_NAME:raise ValueError()
                destination=Destination(path,int(settings.value("backups/device")),int(settings.value("backups/inode")))
            except (TypeError,ValueError):invalid=True
        return cls(frequency,retention,destination,invalid)

    def save(self,settings):
        if self.invalid_destination:raise BackupError("Reselect backup destination or reset to default")
        settings.setValue("backups/frequency",self.frequency)
        settings.setValue("backups/retention",self.retention)
        if self.external:
            settings.setValue("backups/path",str(self.external.path))
            settings.setValue("backups/device",str(self.external.device))
            settings.setValue("backups/inode",str(self.external.inode))
        else:
            for key in ("path","device","inode"):settings.remove("backups/"+key)
        settings.sync()
        if settings.status()!=enum(C.QSettings,"Status","NoError"):
            raise BackupError("Backup preferences could not be persisted")

    def destination(self,profile):
        if self.invalid_destination:raise BackupError("Backup destination is invalid; reselect it")
        return self.external or default_destination(profile)

    def path_label(self,profile):
        if self.invalid_destination:return "Invalid destination — reselect"
        return str(self.external.path if self.external else profile/"backups")

class BackupJob(C.QThread):
    def __init__(self,db,policy,manual,db_identity,parent=None,*,retry=False,check_only=False):
        super().__init__(parent)
        self.db=Path(db);self.policy=policy;self.manual=manual;self.db_identity=db_identity
        self.retry=retry;self.check_only=check_only
        self.cancel=threading.Event()
        self.result=None;self.failure=None
    def run(self):
        try:
            owner=profile_id(self.db.parent)
            repo=Repository(self.policy.destination(self.db.parent),owner)
            if self.check_only:
                with repo.destination.open() as root:root.names()
                self.result=Result("off","Backup destination checked (read access) · automatic backups off",clock())
            else:
                self.result=repo.run(self.db,self.policy.frequency,self.policy.retention,self.manual,
                                     cancel=self.cancel,expected_db=self.db_identity,retry=self.retry)
        except Cancelled:self.result=Result("cancelled","Backup cancelled",clock())
        except Exception as exc:
            self.failure=message_for(exc)


class WaitingDialog(W.QDialog):
    def reject(self):pass
    def closeEvent(self,event):event.ignore()

def wait_for_job(parent,job,message):
    dialog=WaitingDialog(parent);dialog.setWindowTitle("Backup operation")
    dialog.setWindowModality(q("WindowModality","ApplicationModal"))
    layout=W.QVBoxLayout(dialog);label=W.QLabel(message);label.setWordWrap(True);layout.addWidget(label)
    bar=W.QProgressBar();bar.setRange(0,0);layout.addWidget(bar)
    job.finished.connect(dialog.accept)
    if job.isRunning():execute(dialog)
    job.wait()
    try:job.finished.disconnect(dialog.accept)
    except (TypeError,RuntimeError):pass
    dialog.deleteLater()

class ReadJob(C.QThread):
    def __init__(self,call,parent):
        super().__init__(parent);self.call=call;self.result=None;self.error=None
    def run(self):
        try:self.result=self.call()
        except Exception as exc:self.error=exc
        finally:self.call=None

def wait_for_read(parent,call,message):
    job=ReadJob(call,parent);job.start()
    wait_for_job(parent,job,message)
    result,error=job.result,job.error;job.result=None;job.error=None;job.deleteLater()
    if error:raise error
    return result

class BackupController(C.QObject):
    updated=C.pyqtSignal()
    def __init__(self,window):
        super().__init__(window)
        self.window=window;self.store=window.store;self.settings=window.settings
        self.policy=Policy.load(self.settings)
        self.db_identity=identity(self.store.path.stat())
        self.job=None;self.last=None;self.failure=None;self.pending_warning=None;self.verifications={}
        self.closed=False;self.stopping=False;self.last_changes=self.store.db.total_changes
        self.periodic=C.QTimer(self);self.periodic.setInterval(300000);self.periodic.timeout.connect(self.tick)
        self.debounce=C.QTimer(self);self.debounce.setSingleShot(True);self.debounce.setInterval(750)
        self.debounce.timeout.connect(self.tick)
        self.periodic.start();self.debounce.start(1200)
    @property
    def busy(self):return self.job is not None
    def changed(self):
        if self.closed:return
        changes=self.store.db.total_changes
        if changes!=self.last_changes:
            self.last_changes=changes
            # Do not launch a worker on every keystroke or after unchanged UI refresh.
            if self.policy.frequency!="off" and (not self.last or not self.last.next_due or clock()>=self.last.next_due):
                self.debounce.start()
    def tick(self):
        if self.closed or self.busy or self.policy.frequency=="off":return
        # Periodic wall clock check catches resume and backward/forward clock jumps.
        moment=clock()
        if self.last and not self.failure and self.last.next_due and self.last.checked<=moment<self.last.next_due:
            # On an external destination, check periodically in the worker,
            # not on the GUI thread (removable media can be slow).
            if self.policy.external:self.start(False)
            return
        self.start(False,retry=bool(self.failure))
    def finished(self):
        job=self.job
        if job is None or job.isRunning() or self.stopping:return
        self.job=None
        previous=self.warning()
        if job.failure:self.failure=job.failure
        elif job.result and job.result.status!="cancelled":
            self.last=job.result;self.failure=None;self.pending_warning=None
            # Re-reading a point verifies content but cannot settle a previous
            # directory-sync or retention warning. A manual point does not run
            # automatic retention either. Only a relevant successful operation
            # clears the corresponding warning.
            if previous and self.last.status in ("not-due","unchanged"):
                self.pending_warning=previous
            elif previous and self.last.status=="created" and job.manual:
                retention=[part for part in previous.split(" · ") if part.startswith(("retention incomplete","retention deferred"))]
                self.pending_warning=" · ".join(retention) or None
            self.record_worker_result(self.last)
        job.deleteLater()
        self.notify()
        # Catch an edit made while the first empty/unchanged snapshot was in flight.
        if not self.closed and self.last and self.last.status in ("empty","unchanged") and self.store.db.total_changes!=self.job_changes:
            self.debounce.start()
    def record_worker_result(self,result):
        if not result.path or not result.signature or not result.verified_at:return
        old=self.verifications.get(result.path)
        if old is None or (old[0]!="failed" and old[2]<result.verified_at):
            self.verifications[result.path]=("verified",result.signature,result.verified_at)

    def warning(self):
        warnings=[self.failure,self.last.warning if self.last else None,self.pending_warning]
        parts=(part for warning in warnings if warning for part in warning.split(" · "))
        return " · ".join(dict.fromkeys(parts)) or None
    def notify(self):
        warning=self.warning()
        self.window.backup_alert.setVisible(bool(warning))
        prefix="Backup failed: " if self.failure else "Backup verified with warning: " if self.last and self.last.status=="created" else "Backup warning: "
        self.window.backup_alert.setToolTip(prefix+warning if warning else "")
        self.updated.emit()
    def set_policy(self,policy,*,check_now=False):
        if self.busy:raise BackupError("Wait for the active backup to finish")
        policy.save(self.settings)
        same_destination=(self.policy.external==policy.external and
                          self.policy.invalid_destination==policy.invalid_destination)
        previous=self.warning() if same_destination else None
        self.debounce.stop()
        self.policy=policy;self.last=None;self.failure=None
        self.pending_warning=previous if policy.frequency!="off" or check_now else None
        if check_now:
            # Apply is a real check, not a warning reset. Retry a failing
            # policy even if an earlier verified point is not due. Off only
            # validates directory access; it never creates/prunes a point.
            self.start(False,retry=bool(previous),check_only=policy.frequency=="off")
        else:
            self.notify()
            if policy.frequency!="off":self.debounce.start()
    def stop_job(self):
        # Stop only at cooperative boundaries. No GUI connection is used by worker.
        self.debounce.stop()
        job=self.job
        if job is not None:
            job.cancel.set()
            self.stopping=True
            try:
                if job.isRunning():wait_for_job(self.window,job,"Waiting for backup to stop safely…")
            finally:self.stopping=False
            self.finished()
    def close(self):
        self.closed=True;self.periodic.stop();self.debounce.stop()
        self.stop_job()

    def start(self,manual=False,*,retry=False,check_only=False):
        if self.closed or self.busy or (not manual and not check_only and self.policy.frequency=="off"):return False
        self.debounce.stop()
        self.job_changes=self.store.db.total_changes
        self.job=BackupJob(self.store.path,self.policy,manual,self.db_identity,self,retry=retry,check_only=check_only)
        self.job.finished.connect(self.finished)
        self.job.start();self.notify()
        return True

def read_selected(path):
    return read_backup_file(path)

class BackupManager(W.QDialog):
    def __init__(self,window):
        super().__init__(window)
        self.window=window;self.controller=window.backups
        self.profile=window.store.path.parent
        self.policy=self.controller.policy;self.entries=[];self.verified=self.controller.verifications;self.owner=None;self.reading=False
        self.setWindowTitle("Backup Manager");self.resize(760,490)
        root=W.QVBoxLayout(self)
        policy_box=W.QGroupBox("Automatic backups")
        form=W.QFormLayout(policy_box)
        self.frequency=W.QComboBox()
        for key,label in FREQUENCIES.items():self.frequency.addItem(label,key)
        self.frequency.setCurrentIndex(self.frequency.findData(self.policy.frequency));form.addRow("Frequency",self.frequency)
        self.retention=W.QComboBox()
        for n in RETENTIONS:self.retention.addItem(str(n) if n else "Unlimited",n)
        self.retention.setCurrentIndex(self.retention.findData(self.policy.retention));form.addRow("Keep automatic points",self.retention)
        self.location=W.QLineEdit(self.policy.path_label(self.profile));self.location.setReadOnly(True)
        row=W.QHBoxLayout();row.addWidget(self.location,1)
        self.choose=W.QPushButton("Choose…");self.choose.clicked.connect(self.choose_folder);row.addWidget(self.choose)
        self.reset=W.QPushButton("Default");self.reset.clicked.connect(self.reset_folder);row.addWidget(self.reset)
        form.addRow("Destination",row)
        self.apply=W.QPushButton("Apply policy");self.apply.clicked.connect(self.apply_policy);form.addRow(self.apply)
        root.addWidget(policy_box)
        self.status=W.QLabel();self.status.setTextFormat(q("TextFormat","PlainText"));self.status.setWordWrap(True);root.addWidget(self.status)
        self.table=W.QTableWidget(0,6)
        self.table.setHorizontalHeaderLabels(["Created (local)","Type","Notes","Size","Integrity","Location"])
        self.table.setSelectionBehavior(enum(W.QAbstractItemView,"SelectionBehavior","SelectRows"))
        self.table.setSelectionMode(enum(W.QAbstractItemView,"SelectionMode","SingleSelection"))
        self.table.setEditTriggers(enum(W.QAbstractItemView,"EditTrigger","NoEditTriggers"))
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemSelectionChanged.connect(self.update_buttons)
        root.addWidget(self.table,1)
        self.buttons={}
        # Two compact rows, remain usable at small desktop dimensions.
        for groups in ((("now","Backup Now",self.backup_now),("verify","Verify",self.verify),("restore","Restore…",self.restore),
                        ("recover","Recover to New Folder…",self.recover)),
                       (("export","Export Copy…",self.export),("folder","Open Backup Folder",self.open_folder),
                        ("delete","Delete…",self.delete),("refresh","Refresh",self.refresh))):
            row=W.QHBoxLayout()
            for key,label,slot in groups:
                b=W.QPushButton(label);b.clicked.connect(slot);row.addWidget(b);self.buttons[key]=b
            root.addLayout(row)
        footer=W.QHBoxLayout();hint=W.QLabel("Same-disk backups do not protect against disk loss. Notes and backups are not encrypted. Verification checks structure and checksum, not authenticity.")
        hint.setWordWrap(True);footer.addWidget(hint,1)
        close=W.QPushButton("Close");close.clicked.connect(self.accept);footer.addWidget(close);root.addLayout(footer)
        self.controller.updated.connect(self.on_update)
        self.finished.connect(self.disconnect_controller)
        self.refresh()
    def disconnect_controller(self,*args):
        try:self.controller.updated.disconnect(self.on_update)
        except (TypeError,RuntimeError):pass
    def on_update(self):
        if not self.reading:self.refresh()
    def confirm(self,title,text):
        from .app import confirm
        return confirm(self,title,text)
    def error(self,title,exc):
        W.QMessageBox.warning(self,title,message_for(exc))
    def choose_folder(self):
        path=W.QFileDialog.getExistingDirectory(self,"Choose local backup location",str(self.profile.parent))
        if not path:return
        try:
            selected=path_dir(path)
            if selected==self.profile.resolve() or self.profile.resolve() in selected.parents or any(p.name==EXTERNAL_NAME or BUNDLE.fullmatch(p.name) for p in (selected,*selected.parents)):
                raise BackupError("Choose a location outside the current profile and recovery directories")
            if not self.confirm("Local backup location","A Mosayq-Pad-Backups folder will be used here. Backups are unencrypted; a removable filesystem may not support private file permissions. Use a trusted local drive."):
                return
            dest=choose_destination(selected)
            self.policy=Policy(self.policy.frequency,self.policy.retention,dest)
            self.location.setText(str(dest.path))
        except Exception as exc:self.error("Backup location unavailable",exc)
    def reset_folder(self):
        self.policy=Policy(self.policy.frequency,self.policy.retention)
        self.location.setText(self.policy.path_label(self.profile))
    def apply_policy(self):
        try:
            if self.policy.external:
                with self.policy.external.open():pass
            self.policy=Policy(self.frequency.currentData(),self.retention.currentData(),self.policy.external,self.policy.invalid_destination)
            self.controller.set_policy(self.policy,check_now=True)
        except Exception as exc:self.error("Cannot change backup policy",exc)
    def repos(self):
        self.owner=profile_id(self.profile)
        local=default_destination(self.profile)
        result=[Repository(local,self.owner)]
        policy=self.controller.policy
        if policy.external and policy.external.path!=local.path:result.insert(0,Repository(policy.external,self.owner))
        return result
    def refresh(self):
        selected=self.selected()
        if self.controller.last:self.controller.record_worker_result(self.controller.last)
        self.entries=[];error=None
        try:
            for repo in self.repos():
                try:self.entries.extend(repo.catalogue())
                except Exception as exc:error=message_for(exc)
            for path in self.profile.glob("before-restore-*.json"):
                if not path.is_symlink() and path.is_file():self.entries.append(Entry(path,None,"Unchecked","JSON safety copy",file_signature(path.lstat())))
            for path in self.profile.glob("before-schema*-*.sqlite3"):
                if not path.is_symlink() and path.is_file():self.entries.append(Entry(path,None,"Prior schema · read-only","Migration snapshot"))
        except Exception as exc:error=message_for(exc)
        self.entries.sort(key=lambda e:e.meta["created"] if e.meta else "",reverse=True)
        self.table.blockSignals(True);self.table.clearSelection();self.table.setRowCount(len(self.entries))
        for i,e in enumerate(self.entries):
            m=e.meta
            location="Local" if e.path.parent==self.profile/"backups" or e.legacy in ("Migration snapshot","JSON safety copy") else "Selected drive"
            status=self.integrity_label(e)
            if m and utc(m["created"])>clock():status+=" · future clock"
            values=(as_local(m["created"]) if m else e.path.name,
                    m["origin"].replace("-"," ").title() if m else e.legacy or "Unknown",
                    str(m["count"]) if m else "—",
                    f'{m["length"]/1024:.1f} KiB' if m else "—",status,location)
            for col,value in enumerate(values):
                item=W.QTableWidgetItem(value);item.setToolTip(str(e.path)+("\n"+e.detail if e.detail and col==4 else ""));self.table.setItem(i,col,item)
            if selected and selected.path==e.path:self.table.selectRow(i)
        self.table.blockSignals(False)
        self.table.resizeColumnsToContents()
        # Bound catalogue columns with long legacy filenames; horizontal scroll remains available.
        self.table.setColumnWidth(0,min(220,self.table.columnWidth(0)))
        self.table.setColumnWidth(4,min(210,self.table.columnWidth(4)))
        c=self.controller;last=c.last
        parts=["Checking backup…" if c.busy else ("Backup failed: "+c.failure) if c.failure else (last.message if last else "Not checked yet")]
        if error:parts.append("Catalogue: "+error)
        if c.busy and c.warning():parts.append("Previous warning (retry pending): "+c.warning())
        elif c.pending_warning and c.pending_warning!=c.failure:parts.append("Unresolved warning: "+c.pending_warning)
        if last:
            seen=next((e for e in self.entries if e.path==last.path),None)
            if seen:
                integrity=self.integrity_label(seen)
                if not c.busy and not c.failure and not error and integrity.startswith(("Failed","Changed")):
                    parts[0]="Previously checked point needs verification"
                parts.append("Latest checked point: "+integrity)
            parts.append("Last checked: "+as_local(last.checked))
            if last.latest:
                length=last.latest["length"];parts.append(f"Recorded snapshot: {length:,} / {MAX_IMPORT:,} bytes"+(" · near full-backup limit" if length>=0.9*MAX_IMPORT else ""))
            if c.policy.frequency!="off" and last.next_due:
                parts.append("Due: "+as_local(last.next_due))
        if not last:
            known=next((e for e in self.entries if e.meta and e.meta["profile"]==self.owner),None)
            if known:parts.append("Latest recorded (unchecked): "+as_local(known.meta["created"]))
        if c.policy.frequency=="off":parts.append("Automatic backups off")
        self.status.setText(" · ".join(parts))
        self.update_buttons()
    def integrity_label(self,e):
        if e.legacy=="Schema 6":return e.status
        record=self.verified.get(e.path)
        if record is None:return e.status
        state,signature,when=record
        if state=="failed":return "Failed · reverify"
        if not e.signature or signature!=e.signature:return "Changed · reverify"
        label="Last verified "+as_local(when)
        if e.legacy:label="Last validated "+as_local(when)
        if e.meta and e.meta["profile"]!=self.owner:label="Foreign · "+label
        if e.meta and e.meta["schema"]!=SCHEMA:label=f"Prior schema {e.meta['schema']} · "+label
        return label

    def selected(self):
        indexes=self.table.selectionModel().selectedRows()
        row=indexes[0].row() if indexes else -1
        return self.entries[row] if 0<=row<len(self.entries) else None
    def update_buttons(self):
        if not self.buttons:return
        e=self.selected();busy=self.controller.busy or self.reading
        usable=bool(e and e.legacy!="Migration snapshot" and (e.meta or e.legacy=="JSON safety copy"))
        for key in ("verify","restore","recover","export"):self.buttons[key].setEnabled(usable and not busy)
        self.buttons["delete"].setEnabled(bool(e and e.meta and e.meta["schema"]==SCHEMA and e.meta["profile"]==self.owner and not busy))
        self.buttons["now"].setEnabled(not busy)
        self.apply.setEnabled(not busy)
        self.choose.setEnabled(not busy);self.reset.setEnabled(not busy)
    def backup_now(self):
        if not self.window.flush() or self.window.journal_blocked:
            self.error("Backup unavailable",BackupError("Resolve the unsaved edit before creating a manual backup"));return
        self.controller.start(True)
    def verified_selection(self):
        e=self.selected()
        if not e or e.legacy in ("Migration snapshot","Schema 6") or not (e.meta or e.legacy=="JSON safety copy"):raise BackupError("Select a compatible JSON recovery point")
        self.reading=True;self.update_buttons()
        try:
            if e.legacy:
                def read_legacy():
                    before=file_signature(e.path.lstat())
                    result=read_selected(e.path)
                    if before!=file_signature(e.path.lstat()):raise BackupError("Recovery point changed")
                    return result,before,clock()
                (notes,created,payload),signature,when=wait_for_read(self,read_legacy,"Validating backup…")
            else:
                repo=next((r for r in self.repos() if r.destination.path==e.path.parent),None)
                if repo is None:raise BackupError("Recovery point is outside the current catalogue")
                (meta,notes,payload),signature,when=wait_for_read(self,lambda:repo.verify_observed(e),"Checking backup structure and checksum…")
                if meta!=e.meta:raise BackupError("Recovery point changed; refresh the catalogue")
                created=meta["created"]
            self.verified[e.path]=("verified",signature,when)
            return e,notes,created,payload
        except Exception:
            self.verified[e.path]=("failed",e.signature,clock())
            raise
        finally:
            self.reading=False;self.update_buttons()
    def verify(self):
        try:
            self.verified_selection();self.refresh()
        except Exception as exc:
            e=self.selected()
            if e:self.verified[e.path]=("failed",e.signature,clock())
            self.error("Verification failed",exc);self.refresh()
    def restore(self):
        try:
            e,notes,created,_=self.verified_selection()
            if self.window.restore_validated(notes,created):
                self.refresh()
        except Exception as exc:self.error("Restore failed",exc);self.refresh()
    def recover(self):
        try:
            _,notes,created,_=self.verified_selection()
            parent=W.QFileDialog.getExistingDirectory(self,"Choose parent folder for recovered profile",str(self.profile.parent))
            if not parent:return
            name,ok=W.QInputDialog.getText(self,"Recovered profile","New folder name:",text="mosayq-pad-recovered")
            name=name.strip()
            if not ok:return
            if not name or name in (".","..") or any(c in name for c in '/\\\0<>:"|?*'):
                raise BackupError("Choose a simple unused folder name")
            destination=Path(parent)/name
            if not self.confirm("Recover to New Folder",f"Recover {len(notes)} notes to {destination}? The current collection is unchanged."):return
            count=wait_for_read(self,lambda:recover_notes(notes,destination,self.profile),"Recovering new profile; waiting for safe completion…")
            W.QMessageBox.information(self,"Recovery complete",f"Recovered {count} notes. Open the new profile with --data-dir {destination}")
        except Exception as exc:self.error("Recovery failed",exc);self.refresh()
    def export(self):
        try:
            _,_,_,payload=self.verified_selection()
            path,_=W.QFileDialog.getSaveFileName(self,"Export verified backup copy","mosayq-pad-backup.json","Mosayq Pad backup (*.json)")
            if path:atomic_text(path,lambda stream:stream.write(payload.decode("utf-8")),self.window.store.path)
        except Exception as exc:self.error("Export failed",exc);self.refresh()
    def open_folder(self):
        e=self.selected()
        path=e.path.parent if e else Path(self.controller.policy.path_label(self.profile))
        if path.is_dir():G.QDesktopServices.openUrl(C.QUrl.fromLocalFile(str(path)))
        else:self.error("Backup folder unavailable",BackupError("Backup destination unavailable"))
    def delete(self):
        e=self.selected()
        if not e or not e.meta or e.meta["schema"]!=SCHEMA or e.meta["profile"]!=self.owner:return
        if not self.confirm("Delete recovery point","Permanently delete this recovery point? It will be verified before deletion and may be your last usable backup. Other files will not be deleted."):return
        try:
            repo=next(repo for repo in self.repos() if repo.destination.path==e.path.parent)
            repo.delete(e);self.verified.pop(e.path,None);self.refresh()
        except Exception as exc:
            self.verified[e.path]=("failed",e.signature,clock());self.error("Recovery point not deleted",exc);self.refresh()
