"""One-time, non-decrypting schema-6 boundary; never an active storage engine."""
from dataclasses import asdict
from pathlib import Path
import os
import sqlite3
import struct
import tempfile
import shutil

from .storage import APP_ID, BACKUP_FORMAT, COLORS, SCHEMA, Note, BackupNotes, Store, parse_time, historical_schedule_record
from .knowledge import strict_json, palette_document, validate_palette
from .backups import (BackupError, RecoveryPublicationWarning, BUNDLE, MANIFEST, MANIFEST_LIMIT, PAYLOAD, MAX_IMPORT,
                      Directory, path_dir, metadata, bundle_name, digest, encode, point_signature,
                      file_signature, read_standalone_payload, recover_notes)

class ConversionError(BackupError):
    """Safe, user-facing refusal without record contents or source paths."""

FIELDS=set(Note.__dataclass_fields__)-{"folder_id","important","due_date","my_day_date","due_repeat"}

def refuse(message):
    raise ConversionError(message)

def validate_records(records, palette):
    if not isinstance(records,list):refuse("Invalid note collection")
    if any(not isinstance(row,dict) or set(row)!=FIELDS|{"protection"} for row in records):
        refuse("Missing or unknown schema-6 note fields; no conversion performed")
    count=sum(row["protection"] is not None for row in records)
    if count:
        refuse(f"{count} record(s) still have non-null protection. Permanently remove protection on an isolated 0.1.3 copy with the original passphrase, resolve drafts, and export again. Original retained.")
    result=[]
    for row in records:
        common={k:v for k,v in row.items() if k!="protection"}
        try:
            note=Note.from_dict(common,5,palette,stored=True)
            if encode({k:v for k,v in historical_schedule_record(note).items() if k in FIELDS})!=encode(common):
                refuse("Noncanonical or lossy note record")
        except (ValueError,TypeError,KeyError,OverflowError) as exc:
            raise ConversionError("Invalid or noncanonical schema-6 record; no conversion performed") from None
        result.append(note)
    if len({n.id for n in result})!=len(result):refuse("Duplicate note identifiers")
    return BackupNotes(result,palette)

def document(raw):
    try:
        doc=strict_json(raw.decode("utf-8"))
        if (not isinstance(doc,dict) or set(doc)!={"format","schema","exported","palette","notes"}
                or doc["format"]!=BACKUP_FORMAT or type(doc["schema"]) is not int or doc["schema"]!=6
                or parse_time(doc["exported"])!=doc["exported"]):
            refuse("Expected a complete canonical schema-6 JSON export")
        palette=validate_palette(doc["palette"],COLORS)
        if encode(palette_document(palette))!=encode(doc["palette"]):refuse("Noncanonical palette")
        return doc,palette
    except ConversionError:raise
    except (ValueError,TypeError,KeyError,OverflowError,UnicodeError):
        refuse("Invalid schema-6 JSON or palette")

def managed(path):
    with Directory(path.parent) as root:
        with root.child(path.name) as point:
            before=point_signature(point)
            meta=metadata(point.read(MANIFEST,MANIFEST_LIMIT),allow_schema6=True)
            if meta["schema"]!=6 or bundle_name(meta)!=path.name:refuse("Not a canonical schema-6 recovery point")
            raw=point.read(PAYLOAD,MAX_IMPORT)
            if len(raw)!=meta["length"] or digest(raw)!=meta["sha256"]:refuse("Recovery checksum mismatch")
            doc,palette=document(raw)
            records=doc["notes"]
            if not isinstance(records,list) or any(not isinstance(row,dict) or not isinstance(row.get("id"),str) for row in records):
                refuse("Invalid managed note collection")
            # Historical fingerprint includes the explicit protection field. Check
            # exact original records before the mapping or any field stripping.
            historical=digest(encode({"schema":6,"palette":doc["palette"],"notes":sorted(records,key=lambda n:n["id"])}))
            if doc["exported"]!=meta["created"] or len(records)!=meta["count"] or historical!=meta["fingerprint"]:
                refuse("Schema-6 recovery manifest or fingerprint mismatch")
            notes=validate_records(records,palette)
            if before!=point_signature(point):refuse("Recovery point changed during reading")
            return notes

def copy_signatures(root):
    names=set(root.names())
    if names & {"mosayq-pad.lock","mosaic-pad.lock","edit-draft.json"}:
        refuse("Profile has an instance lock or unresolved edit journal. Close legacy app and resolve drafts before copying/exporting.")
    if "notes.sqlite3-journal" in names:
        refuse("Rollback journal present; use a clean closed copy or export")
    if "notes.sqlite3" not in names:refuse("Database not found")
    if "notes.sqlite3-shm" in names and "notes.sqlite3-wal" not in names:
        refuse("Ambiguous SQLite sidecars; use a clean closed copy or export")
    return {n:file_signature(root.stat(n)) for n in ("notes.sqlite3","notes.sqlite3-wal","notes.sqlite3-shm") if n in names}

def copy_file(root,name,target,signature):
    n,kw=root.args(name)
    fd=os.open(n,os.O_RDONLY|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0),**kw)
    with os.fdopen(fd,"rb") as src:
        if file_signature(os.fstat(src.fileno()))!=signature:refuse("Source changed during copying")
        with target.open("xb") as out:shutil.copyfileobj(src,out,1024*1024)
        if file_signature(os.fstat(src.fileno()))!=signature or target.stat().st_size!=signature[2]:
            refuse("Source changed during copying")

def wal_check(path):
    """Validate complete coherent WAL frames; refuse ambiguous/torn/reset tails.
    SQLite itself applies committed frames to the isolated read-only snapshot.
    """
    if not path.exists() or path.stat().st_size==0:return
    def sums(raw,state,order):
        a,b=state
        for x,y in struct.iter_unpack(order+"II",raw):
            a=(a+x+b)&0xffffffff;b=(b+y+a)&0xffffffff
        return a,b
    with path.open("rb") as f:
        h=f.read(32)
        if len(h)!=32:refuse("Incomplete SQLite WAL header; cleanly close/export legacy profile")
        magic,version,page,_,salt1,salt2,c1,c2=struct.unpack(">8I",h)
        if magic not in (0x377f0682,0x377f0683) or version!=3007000 or page<512 or page>65536 or page&(page-1):
            refuse("Unsupported SQLite WAL header; use a clean legacy export")
        order="<" if magic==0x377f0682 else ">"
        state=sums(h[:24],(0,0),order)
        if state!=(c1,c2):refuse("SQLite WAL header checksum mismatch")
        frame_size=24+page
        if (path.stat().st_size-32)%frame_size:refuse("Incomplete SQLite WAL frame; use a clean legacy export")
        while True:
            frame=f.read(frame_size)
            if not frame:break
            number,commit,s1,s2,c1,c2=struct.unpack(">6I",frame[:24])
            if not number or (s1,s2)!=(salt1,salt2):refuse("Ambiguous SQLite WAL frame; use a clean legacy export")
            state=sums(frame[:8]+frame[24:],state,order)
            if state!=(c1,c2):refuse("SQLite WAL frame checksum mismatch; use a clean legacy export")

def database(path):
    # The supplied source must itself be an isolated, closed copy. Never
    # open SQLite against it: even read-only WAL access can create sidecars.
    with Directory(path.parent) as root, tempfile.TemporaryDirectory(prefix="mosayq-convert-") as tmp:
        before=copy_signatures(root)
        stage=Path(tmp)/"notes.sqlite3"
        for name in before:
            if name.endswith("-shm"):
                if before[name][2]<32768 or before[name][2]%32768:refuse("Ambiguous SQLite shared-memory sidecar")
                continue # derived index, rebuilt by SQLite in private staging
            copy_file(root,name,Path(tmp)/name,before[name])
        if copy_signatures(root)!=before:refuse("Profile changed during snapshot")
        wal_check(Path(str(stage)+"-wal"))
        db=sqlite3.connect(stage.as_uri()+"?mode=ro",uri=True,timeout=1)
        try:
            db.execute("BEGIN")
            if db.execute("PRAGMA user_version").fetchone()[0]!=6 or db.execute("PRAGMA application_id").fetchone()[0]!=APP_ID:
                refuse("Expected a schema-6 Mosayq Pad database")
            if set(db.execute("SELECT type,name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"))!={("table","notes"),("table","palette")}:
                refuse("Unexpected database tables or objects")
            if [(r[1],r[2].upper(),r[3],r[5]) for r in db.execute("PRAGMA table_info(notes)")]!=[("id","TEXT",0,1),("payload","TEXT",1,0)]:
                refuse("Unsupported notes table layout")
            if db.execute("PRAGMA integrity_check").fetchall()!=[("ok",)]:refuse("SQLite integrity check failed")
            palette=Store._read_palette(db)
            raw_palette=strict_json(db.execute("SELECT payload FROM palette WHERE id=1").fetchone()[0])
            if encode(palette_document(palette))!=encode(raw_palette):refuse("Noncanonical palette")
            records=[]
            for key,payload in db.execute("SELECT id,payload FROM notes ORDER BY id"):
                row=strict_json(payload)
                if not isinstance(row,dict) or row.get("id")!=key:refuse("Database primary key does not match note identifier")
                records.append(row)
            notes=validate_records(records,palette)
        finally:db.close()
        if copy_signatures(root)!=before:refuse("Profile changed during validation")
        return notes

def convert(source,destination):
    """Validate the entire input before creating any destination."""
    try:
        source=Path(os.path.abspath(source));destination=Path(os.path.abspath(destination))
        if source.is_symlink() or source.resolve()!=source:refuse("Source aliases or symbolic links are not supported")
        if destination.exists() or destination.is_symlink():refuse("Conversion destination already exists")
        current=None
        if source.is_dir():
            if not BUNDLE.fullmatch(source.name):refuse("Select a managed recovery point or a copied notes.sqlite3 file")
            current=source
            notes=managed(source)
        elif source.name==PAYLOAD and BUNDLE.fullmatch(source.parent.name):
            current=source.parent
            notes=managed(current)
        elif source.name=="notes.sqlite3":
            current=source.parent
            notes=database(source)
        else:
            if any(BUNDLE.fullmatch(p.name) for p in source.parents):refuse("Select the canonical managed notes.json or point directory")
            path_dir(source.parent)
            doc,palette=document(read_standalone_payload(source))
            notes=validate_records(doc["notes"],palette)
        if destination in source.parents or destination==source or (current is not None and (destination==current or current in destination.parents)):
            refuse("Destination must be an unused directory outside the source")
        return recover_notes(notes,destination,current)
    except ConversionError:raise
    except RecoveryPublicationWarning as exc:raise ConversionError(str(exc)) from None
    except (OSError,sqlite3.Error,ValueError,TypeError,KeyError,OverflowError,RecursionError) as exc:
        code=getattr(exc,"errno",None) or getattr(exc,"sqlite_errorcode",None)
        raise ConversionError(f"Conversion refused: {type(exc).__name__}"+(f" (code {code})" if isinstance(code,int) else "")+". Check input integrity, access and destination; use a complete clean legacy export if necessary.") from None
