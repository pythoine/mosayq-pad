"""Local immutable recovery points. No Qt, network, or live database copying."""
from __future__ import annotations
from dataclasses import dataclass, asdict
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from pathlib import Path
import ctypes
import errno
import hashlib
import json
import os
import re
import sqlite3
import stat
import tempfile
import uuid
import shutil

from . import VERSION
from .knowledge import palette_document, strict_json
from .storage import Store, SCHEMA, BACKUP_FORMAT, MAX_IMPORT, APP_ID, folder_document, historical_schedule_record, historical_record10, catalogue_document, default_attributes
from .safety import validate_internal_file, guard_export

MANIFEST = "manifest.json"
PAYLOAD = "notes.json"
PROFILE_ID = "backup-profile.json"
EXTERNAL_NAME = "Mosayq-Pad-Backups"
MANIFEST_LIMIT = 16384
BUNDLE = re.compile(r"^[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
ORIGINS = ("automatic","manual","before-restore","before-delete")
INTERVALS = {"off":0,"hourly":3600,"six-hourly":21600,"daily":86400,"weekly":604800}
RETENTIONS = (5,10,14,30,60,0)

class BackupError(ValueError):
    pass

class Cancelled(BackupError):
    pass

class CapacityError(BackupError):
    pass

class RecoveryPublicationWarning(BackupError):
    pass

def capacity_error(size,exact=False):
    detail="Serialized backup" if exact else "Stored payload lower-bound estimate"
    return CapacityError(f"{detail}: {size:,} bytes; full backup exceeds {MAX_IMPORT:,}-byte limit (100 MiB normally). Full recovery and irreversible actions are unavailable until capacity is resolved. Partial exports are not full recovery points.")

def check_cancel(cancel=None):
    if cancel is not None and cancel.is_set():
        raise Cancelled("Backup cancelled before publication")

def clock():
    return datetime.now(timezone.utc)

def utc(value):
    if isinstance(value,str):
        value=datetime.fromisoformat(value.replace("Z","+00:00"))
    if not isinstance(value,datetime) or value.tzinfo is None:
        raise BackupError("Invalid UTC backup time")
    return value.astimezone(timezone.utc)

def time_text(value):
    return utc(value).isoformat(timespec="microseconds")

def identity(st):
    return (st.st_dev,st.st_ino)

def uuid_string(value):
    return isinstance(value,str) and str(uuid.UUID(value))==value

def digest(data):
    return hashlib.sha256(data).hexdigest()

def encode(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")

def fingerprint(notes,schema=SCHEMA):
    records=[asdict(n) if schema==SCHEMA else historical_record10(n) if schema==10 else historical_schedule_record(n) for n in notes]
    if schema in (5,7,8):
        for row in records:
            if row.pop("my_day_date") is not None:raise BackupError("Historical record contains My Day metadata")
    elif schema not in (9,10,SCHEMA):raise BackupError("Unsupported fingerprint schema")
    if schema in (5,7):
        for row in records:
            if row.pop("important") is not False or row.pop("due_date") is not None:
                raise BackupError("Historical record contains planning metadata")
            if schema==5 and row.pop("folder_id") is not None:
                raise BackupError("Historical record contains folder assignment")
        if schema==5 and notes.folders:raise BackupError("Historical point contains folders")
    doc={"schema":schema,"palette":palette_document(notes.palette),
         "notes":sorted(records,key=lambda n:n["id"])}
    if schema==SCHEMA:doc.update(catalogue_document(notes.folders,notes.groups,notes.attributes))
    else:
        if notes.groups or notes.attributes!=default_attributes(notes.folders):raise BackupError("Historical point contains folder metadata")
        if schema in (7,8,9,10):doc["folders"]=folder_document(notes.folders)
    return digest(encode(doc))

def path_dir(path):
    """Never follow a selected directory or ancestor symlink."""
    path=Path(os.path.abspath(path))
    for part in (path,*path.parents):
        info=part.lstat()
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise BackupError("Unsafe backup directory or ancestor")
    return path

def owned(info):
    if os.name=="posix" and info.st_uid!=os.getuid():
        raise BackupError("Backup entry is not owned by the current user")

def regular(info):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:
        raise BackupError("Unsafe backup file (not a private regular file)")
    owned(info)

def sync_dir(path,fd=None):
    """True = confirmed; None = unsupported OS/filesystem; False = failed sync."""
    if os.name!="posix":return None
    own=fd is None
    try:
        if own:fd=os.open(path,os.O_RDONLY|getattr(os,"O_DIRECTORY",0)|getattr(os,"O_NOFOLLOW",0))
        os.fsync(fd)
        return True
    except OSError as exc:
        unsupported={errno.EINVAL,errno.ENOSYS,getattr(errno,"ENOTSUP",errno.EINVAL),getattr(errno,"EOPNOTSUPP",errno.EINVAL)}
        return None if exc.errno in unsupported else False
    finally:
        if own and fd is not None:os.close(fd)

def rename_unique(src,dst,src_fd=None,dst_fd=None):
    """Atomic no-clobber directory publication. Fail closed if unavailable."""
    if os.name=="nt":
        os.rename(src,dst)
        return
    if os.name=="posix":
        libc=ctypes.CDLL(None,use_errno=True)
        if not hasattr(libc,"renameat2"):
            raise BackupError("Atomic no-clobber directory publication unavailable on this platform")
        fn=libc.renameat2
        fn.argtypes=(ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint)
        fn.restype=ctypes.c_int
        if fn(-100 if src_fd is None else src_fd,os.fsencode(src),
              -100 if dst_fd is None else dst_fd,os.fsencode(dst),1):
            err=ctypes.get_errno()
            raise OSError(err,os.strerror(err))
        return
    raise BackupError("Atomic no-clobber directory publication unavailable")

class Directory:
    """Pinned directory handle on POSIX; path-and-identity checks elsewhere."""
    def __init__(self,path,expected=None):
        self.path=path_dir(path)
        self.fd=None
        info=self.path.lstat();owned(info)
        self.id=identity(info)
        if expected is not None and tuple(expected)!=self.id:
            raise BackupError("Backup destination has changed; reselect the intended directory")
        if os.name=="posix":
            self.fd=os.open(self.path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            if identity(os.fstat(self.fd))!=self.id:
                os.close(self.fd);self.fd=None
                raise BackupError("Backup directory changed")
    def __enter__(self):return self
    def __exit__(self,*args):
        if self.fd is not None:os.close(self.fd);self.fd=None
    def check(self):
        if identity(path_dir(self.path).lstat())!=self.id:
            raise BackupError("Backup directory is unavailable or has changed")
    def args(self,name):
        if not isinstance(name,str) or name in ("",".","..") or "/" in name or "\\" in name:
            raise BackupError("Unsafe recovery entry name")
        self.check()
        return (name,{"dir_fd":self.fd}) if self.fd is not None else (self.path/name,{})
    def names(self):
        self.check()
        if self.fd is None:
            # Windows uses a path plus pre/post identity checks.
            names=os.listdir(self.path)
        else:
            # A dup shares its open-file description (including the directory
            # cursor). Open a new description of the pinned directory instead,
            # so every scan starts independently, even on unusual filesystems.
            fd=os.open(".",os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=self.fd)
            try:
                info=os.fstat(fd);owned(info)
                if identity(info)!=self.id or not stat.S_ISDIR(info.st_mode):
                    raise BackupError("Backup directory changed during enumeration")
                names=os.listdir(fd)
            finally:os.close(fd)
        self.check()
        return names
    def stat(self,name):
        n,kw=self.args(name);return os.stat(n,follow_symlinks=False,**kw)
    def child(self,name):
        info=self.stat(name)
        if not stat.S_ISDIR(info.st_mode):raise BackupError("Unsafe backup point directory")
        return Directory(self.path/name,identity(info))
    def mkdir(self,name):
        n,kw=self.args(name);os.mkdir(n,0o700,**kw)
        return self.child(name)
    def read(self,name,limit):
        before=self.stat(name);regular(before)
        if before.st_size>limit:raise BackupError("Backup file exceeds supported size")
        n,kw=self.args(name)
        fd=os.open(n,os.O_RDONLY|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0),**kw)
        with os.fdopen(fd,"rb") as stream:
            info=os.fstat(stream.fileno());regular(info)
            if identity(info)!=identity(before):raise BackupError("Backup file changed")
            data=stream.read(limit+1)
            after=os.fstat(stream.fileno())
        if len(data)>limit or len(data)!=before.st_size or identity(after)!=identity(before) or file_signature(after)!=file_signature(before) or file_signature(self.stat(name))!=file_signature(before):
            raise BackupError("Backup file changed or exceeds supported size")
        if identity(self.stat(name))!=identity(before):raise BackupError("Backup file replaced during read")
        return data
    def write(self,name,data):
        n,kw=self.args(name)
        fd=os.open(n,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600,**kw)
        with os.fdopen(fd,"wb") as stream:
            stream.write(data);stream.flush();os.fsync(stream.fileno())
    def unlink(self,name):
        n,kw=self.args(name);regular(self.stat(name));os.unlink(n,**kw)
    def rmdir(self,name):
        n,kw=self.args(name);os.rmdir(n,**kw)
    def publish(self,stage,name):
        src,kw=self.args(stage);dst,_=self.args(name)
        rename_unique(src,dst,self.fd,self.fd)
    def sync(self):
        return sync_dir(self.path,self.fd)

@dataclass(frozen=True)
class Destination:
    path: Path
    device: int
    inode: int
    @property
    def id(self):return self.device,self.inode
    @classmethod
    def at(cls,path):
        with Directory(path) as d:return cls(d.path,*d.id)
    def open(self):
        return Directory(self.path,self.id)

def default_destination(profile):
    profile=path_dir(profile)
    with Directory(profile) as parent:
        try:
            with parent.mkdir("backups"):pass
        except FileExistsError:pass
        with parent.child("backups") as root:
            if os.name=="posix" and root.path.stat().st_mode & 0o077:
                raise BackupError("Default recovery directory is not private; check its permissions")
            return Destination(root.path,*root.id)

def choose_destination(folder):
    # A dedicated child; never change the chosen folder's permissions.
    with Directory(folder) as parent:
        try:
            with parent.mkdir(EXTERNAL_NAME):pass
        except FileExistsError:pass
        with parent.child(EXTERNAL_NAME) as root:
            return Destination(root.path,*root.id)

def profile_id(profile):
    with Directory(profile) as directory:
        try:
            raw=directory.read(PROFILE_ID,1024)
        except FileNotFoundError:
            value=str(uuid.uuid4())
            try:directory.write(PROFILE_ID,encode({"id":value}));directory.sync()
            except FileExistsError:pass
            raw=directory.read(PROFILE_ID,1024)
        data=strict_json(raw.decode("utf-8"))
        if not isinstance(data,dict) or set(data)!={"id"} or not uuid_string(data["id"]):
            raise BackupError("Invalid backup profile identity; existing backups retained")
        return data["id"]

def capture(connection,moment=None,cancel=None):
    """Caller holds a consistent read or pre-destructive write reservation."""
    check_cancel(cancel)
    if connection.execute("PRAGMA user_version").fetchone()[0]!=SCHEMA or connection.execute("PRAGMA application_id").fetchone()[0]!=APP_ID:
        raise BackupError("Unsupported live database schema or identity")
    palette=Store._read_palette(connection)
    folders=Store._read_folders(connection)
    groups,attributes=Store._read_folder_details(connection,folders)
    catalogue=catalogue_document(folders,groups,attributes)
    rows=[];size=len(encode(catalogue))
    if size>MAX_IMPORT:raise capacity_error(size)
    for row in connection.execute("SELECT id,payload FROM notes ORDER BY id"):
        check_cancel(cancel)
        record=asdict(Store._decode(row,palette=palette,folders=folders))
        size+=len(encode(record))
        if size>MAX_IMPORT:raise capacity_error(size)
        rows.append(record)
    doc={"format":BACKUP_FORMAT,"schema":SCHEMA,"exported":time_text(moment or clock()),
         "palette":palette_document(palette),**catalogue,"notes":rows}
    payload=encode(doc)
    if len(payload)>MAX_IMPORT:raise capacity_error(len(payload),True)
    notes=Store.validate_document(doc)
    return payload,notes

def snapshot(db_path,moment=None,cancel=None,expected_db=None):
    db_path=Path(db_path)
    validate_internal_file(db_path)
    before=identity(db_path.stat())
    if expected_db is not None and before!=tuple(expected_db):raise BackupError("Live database file changed; restart before backing up")
    for suffix in ("-wal","-shm","-journal"):validate_internal_file(Path(str(db_path)+suffix))
    connection=sqlite3.connect(db_path.absolute().as_uri()+"?mode=ro",uri=True,timeout=2)
    try:
        connection.execute("PRAGMA query_only=ON")
        if cancel is not None:connection.set_progress_handler(lambda:int(cancel.is_set()),1000)
        connection.execute("BEGIN")
        captured=capture(connection,moment,cancel)
        validate_internal_file(db_path)
        if identity(db_path.stat())!=before:raise BackupError("Live database file changed during backup")
        return captured
    finally:connection.close()

def metadata(raw, *, allow_schema6=False):
    result=strict_json(raw.decode("utf-8"))
    fields={"format","version","id","profile","origin","created","app_version","schema","count","fingerprint","length","sha256"}
    if not isinstance(result,dict) or set(result)!=fields or result["format"]!="mosayq-pad-recovery" or type(result["version"]) is not int or result["version"]!=1:
        raise BackupError("Unsupported recovery manifest")
    if not uuid_string(result["id"]) or not uuid_string(result["profile"]) or result["origin"] not in ORIGINS:
        raise BackupError("Invalid recovery manifest identity")
    if result["schema"]==6 and not allow_schema6:raise BackupError("Schema 6 recovery point is read-only; use explicit --convert-schema6")
    if type(result["schema"]) is not int or result["schema"] not in ((5,7,8,9,10,SCHEMA,6) if allow_schema6 else (5,7,8,9,10,SCHEMA)) or not isinstance(result["app_version"],str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+",result["app_version"]):
        raise BackupError("Unsupported recovery schema or version")
    if not isinstance(result["created"],str) or time_text(result["created"])!=result["created"]:
        raise BackupError("Noncanonical recovery creation time")
    if type(result["count"]) is not int or result["count"]<0 or type(result["length"]) is not int or not 0<result["length"]<=MAX_IMPORT:
        raise BackupError("Invalid recovery size or count")
    for key in ("fingerprint","sha256"):
        if not isinstance(result[key],str) or not re.fullmatch(r"[0-9a-f]{64}",result[key]):
            raise BackupError("Invalid recovery digest")
    return result

def bundle_name(meta):
    return utc(meta["created"]).strftime("%Y%m%dT%H%M%SZ")+"-"+meta["id"]

def require_point_files(directory):
    expected={MANIFEST,PAYLOAD}
    observed=set(directory.names())
    if observed!=expected:
        # Filenames only, escaped and bounded; never include payload contents.
        def describe(names):
            ordered=sorted(names)
            shown=", ".join(ascii(n[:120])+("…" if len(n)>120 else "") for n in ordered[:8])
            return shown+(f", +{len(ordered)-8} more" if len(ordered)>8 else "") if ordered else "none"
        phase="staging" if directory.path.name.startswith(".staging-") else "published recovery point"
        raise BackupError("Recovery point has missing or unexpected files ("+phase+
                          "): missing: "+describe(expected-observed)+
                          "; unexpected: "+describe(observed-expected))

def verify_inside(directory,name=None,cancel=None):
    check_cancel(cancel)
    require_point_files(directory)
    meta=metadata(directory.read(MANIFEST,MANIFEST_LIMIT))
    if name is not None and bundle_name(meta)!=name:raise BackupError("Recovery point name does not match manifest")
    payload=directory.read(PAYLOAD,MAX_IMPORT)
    if len(payload)!=meta["length"] or digest(payload)!=meta["sha256"]:
        raise BackupError("Recovery checksum mismatch")
    doc=strict_json(payload.decode("utf-8"))
    if not isinstance(doc,dict) or doc.get("schema")!=meta["schema"] or doc.get("format")!=BACKUP_FORMAT or doc.get("exported")!=meta["created"]:
        raise BackupError("Recovery payload does not match manifest")
    notes=Store.validate_document(doc)
    if len(notes)!=meta["count"] or fingerprint(notes,meta["schema"])!=meta["fingerprint"]:
        raise BackupError("Recovery data does not match manifest")
    check_cancel(cancel)
    return meta,notes,payload

def verify_bundle(path,cancel=None):
    path=Path(path)
    if not BUNDLE.fullmatch(path.name):raise BackupError("Not a managed recovery point")
    with Directory(path.parent) as root:
        with root.child(path.name) as point:
            return verify_inside(point,path.name,cancel)

def read_backup_file(path):
    """One validated byte sequence; reject special files and managed aliases."""
    path=Path(path)
    resolved=path.resolve()
    managed=((resolved.name==PAYLOAD and BUNDLE.fullmatch(resolved.parent.name)) or (path.name==PAYLOAD and BUNDLE.fullmatch(path.parent.name)))
    if managed:
        if path.absolute()!=resolved:raise BackupError("Use the original managed recovery point, not an alias")
        meta,notes,payload=verify_bundle(resolved.parent)
        return notes,meta["created"],payload
    payload=read_standalone_payload(path)
    doc=strict_json(payload.decode("utf-8"))
    notes=Store.validate_document(doc)
    try:created=utc(doc.get("exported"))
    except (ValueError,TypeError,OverflowError):created=None
    return notes,created,payload

def read_standalone_payload(path):
    path=Path(path)
    before=path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1:
        raise BackupError("Select a regular standalone JSON backup, not a link or special file")
    fd=os.open(path,os.O_RDONLY|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0))
    with os.fdopen(fd,"rb") as stream:
        opened=os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or opened.st_nlink!=1 or identity(opened)!=identity(before):
            raise BackupError("Backup file changed")
        payload=stream.read(MAX_IMPORT+1)
        after=os.fstat(stream.fileno())
    if len(payload)>MAX_IMPORT:raise BackupError("Backup exceeds 100 MiB")
    def stamp_info(info):
        if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:raise BackupError("Unsafe standalone backup file")
        return (*identity(info),info.st_size,info.st_mtime_ns,info.st_ctime_ns)
    if len(payload)!=before.st_size or stamp_info(after)!=stamp_info(before) or stamp_info(path.lstat())!=stamp_info(before):
        raise BackupError("Backup file changed during read")
    return payload

@dataclass
class Entry:
    path: Path
    meta: dict | None
    status: str
    legacy: str | None = None
    signature: tuple | None = None
    detail: str | None = None

@dataclass
class Result:
    status: str
    message: str
    checked: datetime
    latest: dict | None = None
    next_due: datetime | None = None
    path: Path | None = None
    signature: tuple | None = None
    verified_at: datetime | None = None
    warning: str | None = None

def file_signature(info):
    regular(info)
    return (*identity(info),info.st_size,info.st_mtime_ns,info.st_ctime_ns)

def point_signature(point):
    require_point_files(point)
    return (point.id,*(file_signature(point.stat(n)) for n in (MANIFEST,PAYLOAD)))

class Repository:
    def __init__(self,destination,owner):
        self.destination=destination
        self.owner=owner
    def catalogue(self):
        rows=[]
        with self.destination.open() as root:
            for name in root.names():
                if not BUNDLE.fullmatch(name):continue
                try:
                    with root.child(name) as point:
                        require_point_files(point)
                        meta=metadata(point.read(MANIFEST,MANIFEST_LIMIT),allow_schema6=True)
                        if bundle_name(meta)!=name:
                            raise BackupError("Recovery point name does not match manifest")
                        signature=point_signature(point)
                    if meta["schema"]==6:
                        rows.append(Entry(root.path/name,None,"Schema 6 · read-only; convert explicitly","Schema 6",signature))
                        continue
                    rows.append(Entry(root.path/name,meta,(f"Prior schema {meta['schema']} · " if meta["schema"]!=SCHEMA else "")+("Foreign · unchecked" if meta["profile"]!=self.owner else "Unchecked"),signature=signature))
                except Exception as exc:
                    detail=str(exc) if isinstance(exc,BackupError) else (
                        f"Recovery point I/O failure (errno {exc.errno})" if isinstance(exc,OSError) else
                        "Recovery point metadata could not be validated")
                    rows.append(Entry(root.path/name,None,"Invalid / unsupported",detail=detail))
        return sorted(rows,key=lambda e:(e.meta["created"] if e.meta else "",e.path.name),reverse=True)
    def verify_observed(self,entry,cancel=None):
        if entry.path.parent!=self.destination.path:raise BackupError("Point is outside this backup directory")
        with self.destination.open() as root:
            with root.child(entry.path.name) as point:
                before=point_signature(point)
                result=verify_inside(point,entry.path.name,cancel)
                if point_signature(point)!=before:raise BackupError("Recovery point changed during verification")
                return result,before,clock()
    def verify(self,entry,cancel=None):
        return self.verify_observed(entry,cancel)[0]
    def create(self,payload,notes,origin,moment,cancel=None):
        created=time_text(moment)
        meta={"format":"mosayq-pad-recovery","version":1,"id":str(uuid.uuid4()),"profile":self.owner,
              "origin":origin,"created":created,"app_version":VERSION,"schema":SCHEMA,"count":len(notes),
              "fingerprint":fingerprint(notes),"length":len(payload),"sha256":digest(payload)}
        metadata(encode(meta))
        name=bundle_name(meta);stage=".staging-"+str(uuid.uuid4())
        with self.destination.open() as root:
            check_cancel(cancel)
            point=root.mkdir(stage);published=False
            try:
                with point:
                    point.write(PAYLOAD,payload);check_cancel(cancel)
                    point.write(MANIFEST,encode(meta))
                    actual,_,_=verify_inside(point,cancel=cancel)
                    if actual!=meta:raise BackupError("Recovery verification failed")
                    durable=point.sync()
                    check_cancel(cancel);point.check();root.check()
                    root.publish(stage,name);published=True
                    root_durable=root.sync()
                    durable=False if durable is False or root_durable is False else None if durable is None or root_durable is None else True
                with root.child(name) as final:
                    before=point_signature(final)
                    actual,_,_=verify_inside(final,name,cancel=None)
                    if actual!=meta or point_signature(final)!=before:raise BackupError("Published recovery verification failed")
                    self.created_signature=before;self.created_verified_at=clock()
                return root.path/name,meta,durable
            finally:
                if not published:
                    # Remove only our own staging directory and known files.
                    try:
                        with root.child(stage) as pending:
                            if pending.id==point.id:
                                for n in pending.names():
                                    if n in (PAYLOAD,MANIFEST):pending.unlink(n)
                                if not pending.names():root.rmdir(stage)
                    except Exception:pass
    def delete(self,entry):
        """Verify first; quarantine atomically, then unlink only the two known files."""
        if entry.path.parent!=self.destination.path or not BUNDLE.fullmatch(entry.path.name):
            raise BackupError("Not a managed recovery point")
        with self.destination.open() as root:
            name=entry.path.name; quarantine=".deleted-"+str(uuid.uuid4())
            with root.child(name) as point:
                meta,_,_=verify_inside(point,name)
                if meta["schema"]!=SCHEMA:raise BackupError("Historical recovery points cannot be deleted")
                if meta["profile"]!=self.owner:raise BackupError("Foreign recovery points cannot be deleted")
                if entry.meta!=meta:raise BackupError("Recovery point changed; refresh the catalogue")
                point.check();root.publish(name,quarantine)
                expected=point.id
            try:
                with root.child(quarantine) as point:
                    if point.id!=expected or set(point.names())!={MANIFEST,PAYLOAD}:
                        raise BackupError("Recovery point changed during deletion")
                    point.unlink(PAYLOAD);point.unlink(MANIFEST)
                root.rmdir(quarantine);root.sync()
            except Exception:
                # If both files remain, put it back without overwriting anything.
                try:
                    with root.child(quarantine) as point:
                        if point.id==expected and set(point.names())=={MANIFEST,PAYLOAD}:
                            root.publish(quarantine,name)
                except Exception:pass
                raise
    def retention(self,limit,cancel=None,new_point=None):
        if limit==0:return []
        if limit not in RETENTIONS:limit=14
        good=[]
        for entry in self.catalogue():
            check_cancel(cancel)
            if not entry.meta or entry.meta["schema"]!=SCHEMA or entry.meta["profile"]!=self.owner or entry.meta["origin"]!="automatic":continue
            try:
                meta,_,_=self.verify(entry,cancel)
                good.append((meta["created"],entry))
            except Cancelled:raise
            except Exception:continue
        good.sort(key=lambda item:(item[1].path==new_point,item[0]),reverse=True)
        errors=[]
        for _,entry in good[max(1,limit):]:
            check_cancel(cancel)
            try:self.delete(entry)
            except Exception:errors.append(entry.path.name)
        return errors
    def run(self,db_path,frequency="daily",retention=14,manual=False,moment=None,cancel=None,expected_db=None,retry=False):
        moment=utc(moment or clock())
        if not manual and frequency=="off":return Result("off","Automatic backups are off",moment)
        elapsed=INTERVALS.get(frequency,INTERVALS["daily"])
        latest=None;latest_path=None;signature=None;verified_at=None
        for entry in self.catalogue():
            check_cancel(cancel)
            if not entry.meta or entry.meta["schema"]!=SCHEMA or entry.meta["profile"]!=self.owner:continue
            try:
                (latest,_,_),signature,verified_at=self.verify_observed(entry,cancel);latest_path=entry.path;break
            except Cancelled:raise
            except Exception:continue
        due=utc(latest["created"])+timedelta(seconds=elapsed) if latest else moment
        if not manual and not retry and latest and utc(latest["created"])<=moment<due:
            return Result("not-due","Backup up to date",moment,latest,due,latest_path,signature,verified_at)
        payload,notes=snapshot(db_path,moment,cancel,expected_db)
        if not manual and not retry and latest and fingerprint(notes)==latest["fingerprint"]:
            return Result("unchanged","No changes since verified backup",moment,latest,moment,latest_path,signature,verified_at)
        if not manual and not latest and not notes and not notes.folders and not notes.groups:
            # Empty but previously used: local safety catalogue supplies evidence.
            local=Path(db_path).parent/"backups"
            if local==self.destination.path or not local.exists():
                return Result("empty","Waiting for first saved note or folder",moment,None,moment)
            if not any(e.meta and e.meta["profile"]==self.owner and (e.meta["count"] or e.meta["schema"] in (7,8,9,10,SCHEMA)) for e in Repository(Destination.at(local),self.owner).catalogue()):
                return Result("empty","Waiting for first saved note or folder",moment,None,moment)
        path,meta,durable=self.create(payload,notes,"manual" if manual else "automatic",moment,cancel)
        warning="" if durable is True else " · directory durability not confirmed ("+("unsupported" if durable is None else "sync failed")+")"
        if not manual and durable is not True and retention:
            warning+=" · retention deferred; earlier recovery points retained"
        if not manual and durable is True:
            try:
                failures=self.retention(retention,cancel,path)
                if failures:warning+=" · retention incomplete"
            except Cancelled:warning+=" · retention deferred"
            except Exception:warning+=" · retention incomplete"
        return Result("created","Verified backup created"+warning,moment,meta,moment+timedelta(seconds=elapsed),path,self.created_signature,self.created_verified_at,warning.removeprefix(" · ") or None)

def safety_point(store,origin):
    """Within caller's BEGIN IMMEDIATE, before any destructive operation."""
    moment=clock()
    owner=profile_id(store.path.parent)
    repo=Repository(default_destination(store.path.parent),owner)
    payload,notes=capture(store.db,moment)
    path,_,durable=repo.create(payload,notes,origin,moment)
    if durable is False or (durable is None and os.name=="posix"):
        raise BackupError("Recovery point created but directory durability could not be confirmed; action cancelled")
    return path

def recover_notes(notes,destination,current=None):
    """Build and validate a fresh profile before a no-clobber publication."""
    destination=Path(os.path.abspath(destination))
    if destination.exists() or destination.is_symlink():raise FileExistsError("Recovery destination already exists")
    if current is not None:
        current=Path(current).resolve()
        if destination==current or current in destination.parents:
            raise BackupError("Recovery destination must be outside current profile")
    for parent in destination.parents:
        if parent.name in ("backups",EXTERNAL_NAME) or BUNDLE.fullmatch(parent.name) or (parent/"notes.sqlite3").exists():
            raise BackupError("Recovery destination is inside a protected profile or backup directory")
    if destination.name in ("backups",EXTERNAL_NAME) or BUNDLE.fullmatch(destination.name):
        raise BackupError("Recovery destination uses a protected name")
    nearest=destination.parent
    while not nearest.exists():
        if nearest.is_symlink():raise BackupError("Unsafe recovery parent")
        nearest=nearest.parent
    path_dir(nearest)
    destination.parent.mkdir(parents=True,exist_ok=True)
    parent=path_dir(destination.parent)
    stage=Path(tempfile.mkdtemp(prefix=".mosayq-recover-",dir=parent))
    staged_id=identity(stage.lstat());published=False
    store=None
    try:
        store=Store(stage/"notes.sqlite3")
        count=store.import_notes(notes,restore=True,_new_profile=True)
        if sorted(store.all(),key=lambda n:n.id)!=sorted(notes,key=lambda n:n.id) or list(store.palette.items())!=list(notes.palette.items()) or store.folders!=notes.folders or store.folder_details!=(notes.groups,notes.attributes):
            raise BackupError("Recovered profile verification failed")
        store.close();store=None
        # Reopen the independently written database, not just its in-memory state.
        store=Store(stage/"notes.sqlite3")
        if sorted(store.all(),key=lambda n:n.id)!=sorted(notes,key=lambda n:n.id) or list(store.palette.items())!=list(notes.palette.items()) or store.folders!=notes.folders or store.folder_details!=(notes.groups,notes.attributes):
            raise BackupError("Recovered profile reopen verification failed")
        store.close();store=None
        # Use a write-capable, non-truncating handle for Windows _commit.
        with (stage/"notes.sqlite3").open("r+b") as stream:os.fsync(stream.fileno())
        if sync_dir(stage) is False:raise BackupError("Recovery staging directory sync failed")
        with Directory(parent) as root:
            if identity(root.stat(stage.name))!=staged_id:raise BackupError("Recovery staging directory changed")
            if root.sync() is False:raise BackupError("Recovery parent directory sync failed before publication")
            root.publish(stage.name,destination.name);published=True
            if root.sync() is False:
                # Complete and reopened profile, but rename durability is uncertain.
                # Preserve the new folder and original; do not claim durable success.
                raise RecoveryPublicationWarning("Complete verified profile published, but final directory sync failed. Preserve the original and new profile; do not rely on this copy until storage is checked.")
        return count
    finally:
        if store is not None:store.close()
        if not published and stage.exists() and not stage.is_symlink() and identity(stage.lstat())==staged_id:
            shutil.rmtree(stage)
