"""Independent, local SQLite note storage. No GUI or network dependencies."""
from __future__ import annotations

import json
import os
import sqlite3
import uuid
import tempfile
import shutil
import re
import unicodedata
from .safety import create_private_dir, private_empty_file, private_existing_file, validate_internal_file, atomic_text, guard_export
from dataclasses import asdict, dataclass, field, replace
from datetime import date, datetime, timezone, timedelta
from .recurrence import effective_title, REPEATS, repeat_value, valid_nominal, validate_rule_structure, reminder_problem, next_alarm, instant, stamp, canonical_repeat, canonical_alarm, validate_repeat, repeat_label, alarm_label, legacy_repeat, legacy_alarm, nominal_slot, next_alarm_pair, with_exclusion, SNOOZE_MINUTES, slots
from pathlib import Path
from .knowledge import normalized, note_links, reconciled, uuid_valid, palette_document, validate_palette, strict_json

COLORS = {
    "neutral": ("Neutral", "#8996a7"),
    "yellow": ("Butter", "#e4bd49"),
    "orange": ("Apricot", "#dc8a4e"),
    "red": ("Coral", "#d96d72"),
    "pink": ("Rose", "#cb7da8"),
    "purple": ("Lavender", "#9d81d2"),
    "blue": ("Sky", "#6597d0"),
    "teal": ("Lagoon", "#42aaa7"),
    "green": ("Sage", "#77a66d"),
}
SCHEMA = 11
LEGACY_SCHEMAS = (1,2,3,4,5,7,8,9,10)
FOLDER_SCHEMAS = (7,8,9,10,SCHEMA)
PLANNING_VIEWS = {"my_day":"My Day","important":"Important","due_today":"Due today","planned":"Planned","overdue":"Overdue"}
APP_ID = 0x4D535951
BACKUP_FORMAT = "mosayq-pad-backup"
LEGACY_FORMAT = "mosaic-pad-backup"
MAX_IMPORT = 100 * 1024 * 1024

def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")

def parse_time(value):
    if not isinstance(value, str):
        raise ValueError("Invalid timestamp")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Timestamp must include timezone")
    return result.astimezone(timezone.utc).isoformat(timespec="microseconds")

def normalize_tags(tags):
    seen = set()
    result = []
    for tag in tags:
        if not isinstance(tag, str):
            raise ValueError("Tags must be text")
        tag = tag.strip()
        if tag and tag.casefold() not in seen:
            seen.add(tag.casefold())
            result.append(tag)
    return result

def new_item(text, done=False):
    return {"id": str(uuid.uuid4()), "text": text, "done": done}

def validate_calendar_date(value):
    """Civil day only, never a timezone-dependent timestamp."""
    if value is None:
        return None
    if not isinstance(value,str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",value):
        raise ValueError("Invalid calendar date; expected YYYY-MM-DD")
    try:
        if date.fromisoformat(value).isoformat()!=value: raise ValueError("Invalid calendar date")
    except ValueError as exc:
        raise ValueError("Invalid calendar date") from exc
    return value

def local_day():
    """One local civil date; no implicit reminder or calendar conversion."""
    return date.today().isoformat()

def validate_due_date(value):
    try:return validate_calendar_date(value)
    except ValueError as exc:raise ValueError("Invalid due date; expected YYYY-MM-DD") from exc

def validate_my_day(value):
    try:return validate_calendar_date(value)
    except ValueError as exc:raise ValueError("Invalid My Day date; expected YYYY-MM-DD") from exc

def planning_match(note,view,day,include_due=False):
    if note.state!="active" or note.completed:return False
    if view=="my_day":return note.my_day_date==day or (include_due and note.due_date==day)
    if view=="important":return note.important
    if view=="planned":return note.due_date is not None
    if view=="due_today":return note.due_date==day
    if view=="overdue":return note.due_date is not None and note.due_date<day
    return False

def validate_due_repeat(value,due,completed=False):
    if value is None:return None
    if completed or due is None or not isinstance(value,dict) or set(value)!={"anchor","recurrence"} or value["recurrence"] is None:
        raise ValueError("Invalid recurring deadline")
    anchor=validate_due_date(value["anchor"])
    if anchor is None:raise ValueError("Missing recurrence anchor")
    rule=validate_repeat(value["recurrence"],anchor)
    from .recurrence import occurs_on
    if not occurs_on(date.fromisoformat(anchor),rule,date.fromisoformat(due)):
        raise ValueError("Deadline is not an eligible occurrence")
    return value

def next_task_date(note,day):
    if not note.due_repeat:return None
    after=max(date.fromisoformat(note.due_date),date.fromisoformat(validate_due_date(day)))
    if after==date.max:return None
    r=note.due_repeat
    following=next(slots(date.fromisoformat(r["anchor"]),r["recurrence"],after+timedelta(days=1),1),None)
    return following.isoformat() if following else None

def item_id_valid(value):
    try:
        return isinstance(value,str) and str(uuid.UUID(value)) == value
    except (ValueError, TypeError, AttributeError):
        return False

def folder_key(name):
    return unicodedata.normalize("NFC",name.strip()).casefold()

def folder_name(name):
    if not isinstance(name,str) or any(unicodedata.category(c) in ("Cc","Cf","Cs") for c in name):
        raise ValueError("Invalid folder name")
    name=name.strip()
    if not name or len(name)>200 or folder_key(name)=="unfiled":
        raise ValueError("Enter a unique folder name, 1–200 characters; Unfiled is reserved")
    return name

def folder_document(folders):
    return [{"id":key,"name":folders[key]} for key in sorted(folders)]

def validate_folders(rows):
    if not isinstance(rows,list):raise ValueError("Invalid folder catalogue")
    result={};names=set()
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"id","name"} or not item_id_valid(row["id"]):
            raise ValueError("Invalid folder definition")
        name=folder_name(row["name"]);key=folder_key(name)
        if name!=row["name"] or row["id"] in result or key in names:
            raise ValueError("Duplicate or noncanonical folder")
        result[row["id"]]=name;names.add(key)
    return dict(sorted(result.items()))

FOLDER_ICONS=("folder","document","tasks","home","work","book","calendar","star")
def validate_catalogue(folders, groups, attributes):
    groups=validate_folders(groups)
    if any(folder_key(n) in {"ungrouped","folders","tags"} for n in groups.values()):
        raise ValueError("Reserved group name")
    if not isinstance(attributes,dict) or set(attributes)!=set(folders):
        raise ValueError("Incomplete folder attributes")
    result={}
    for ident,a in attributes.items():
        if not isinstance(a,dict) or set(a)!={"group_id","icon"} or a["icon"] not in FOLDER_ICONS or (a["group_id"] is not None and a["group_id"] not in groups):
            raise ValueError("Invalid folder attributes")
        result[ident]=dict(a)
    return groups,result

def default_attributes(folders):
    return {key:{"group_id":None,"icon":"folder"} for key in folders}

def catalogue_document(folders,groups,attributes):
    return {"folder_groups":folder_document(groups),
            "folders":[{"id":k,"name":folders[k],**attributes[k]} for k in sorted(folders)]}

EDIT_FIELDS = ("title","body","items","color","tags","completed","completed_at")

def editable_fields(note):
    return {key: getattr(note,key) for key in EDIT_FIELDS}

def completion_fields(note, completed):
    return {"completed": completed, "completed_at": (note.completed_at if note.completed else now()) if completed else None}

@dataclass
class Note:
    id: str
    title: str = ""
    kind: str = "text"
    body: str = ""
    items: list = field(default_factory=list)
    color: str = "neutral"
    tags: list = field(default_factory=list)
    pinned: bool = False
    state: str = "active"
    created: str = field(default_factory=now)
    modified: str = field(default_factory=now)
    reminder: str | None = None
    reminded: bool = False
    trashed_from: str = "active"
    completed: bool = False
    completed_at: str | None = None
    link_bindings: dict = field(default_factory=dict)
    calendar_date: str | None = None
    calendar_repeat: dict | None = None
    reminder_rule: dict | None = None
    reminder_snoozed_until: str | None = None
    reminder_generation: str | None = None
    folder_id: str | None = None
    important: bool = False
    due_date: str | None = None
    my_day_date: str | None = None
    due_repeat: dict | None = None

    def __post_init__(self):
        # Convenience for newly constructed in-memory items only. Persisted v2
        # objects are checked strictly before constructing the dataclass.
        # Compatibility for in-memory legacy-style constructors, not persisted schema 10.
        if isinstance(self.calendar_repeat,str):
            try:self.calendar_repeat=canonical_repeat(self.calendar_repeat,self.calendar_date)
            except (ValueError,TypeError,AttributeError):pass
        if isinstance(self.reminder_rule,dict) and "repeat" in self.reminder_rule:
            try:self.reminder_rule=canonical_alarm(self.reminder_rule)
            except (ValueError,TypeError,AttributeError):pass
        self.items = [dict(item, id=str(uuid.uuid4())) if isinstance(item,dict) and "id" not in item
                      else dict(item) if isinstance(item,dict) else item for item in self.items]

    @classmethod
    def new(cls, kind="text"):
        if kind not in ("text", "checklist"):
            raise ValueError("Invalid kind")
        return cls(id=str(uuid.uuid4()), kind=kind)

    @property
    def effective_title(self):
        return effective_title(self.title,self.body,self.items,self.kind)

    @property
    def display_title(self):
        return self.effective_title or "Untitled"

    @property
    def reminder_effective(self):
        return self.reminder_snoozed_until or self.reminder

    @property
    def reminder_token(self):
        return (self.id,self.reminder_generation,self.reminder,self.reminded,
                self.reminder_snoozed_until,json.dumps(self.reminder_rule,sort_keys=True,separators=(",",":")) if self.reminder_rule else None)

    @property
    def reminder_problem(self):
        return reminder_problem(self.reminder_rule,self.reminder,self.reminded)

    def is_due(self,moment=None):
        return bool(self.state=="active" and self.reminder and not self.reminded and not self.reminder_problem and
                    instant(self.reminder_effective)<=instant(moment or now()))

    @property
    def preview(self):
        if self.kind == "checklist":
            return "\n".join(("☑ " if item["done"] else "☐ ") + item["text"] for item in self.items)
        return self.body

    @property
    def progress(self):
        return sum(item["done"] for item in self.items), len(self.items)

    @classmethod
    def from_dict(cls, data, schema=SCHEMA, palette=None, *, stored=False, folders=None):
        if not isinstance(data, dict):
            raise ValueError("Not a note object")
        if set(data)-set(cls.__dataclass_fields__):raise ValueError("Unknown note fields for this schema")
        values = dict(data)
        fields=set(cls.__dataclass_fields__)
        if schema<11:
            if "due_repeat" in values:raise ValueError("Legacy record contains task repetition")
            fields.remove("due_repeat")
        elif "due_repeat" not in values:raise ValueError("Missing task repetition field")
        if schema in (1,2,3,4,5,7):
            if any(k in values for k in ("important","due_date","my_day_date")):raise ValueError("Legacy record contains planning fields")
            if schema==7 and set(values)!=fields-{"important","due_date","my_day_date"}:
                raise ValueError("Missing schema-7 note field")
            values.update(important=False,due_date=None,my_day_date=None)
        elif schema==8:
            if set(values)!=fields-{"my_day_date"}:
                raise ValueError("Invalid schema-8 note field set")
            values["my_day_date"]=None
        elif schema in (9,10,SCHEMA):
            if set(values)!=fields:raise ValueError("Missing current note field")
        else:raise ValueError("Unsupported note schema")
        if type(values["important"]) is not bool:raise ValueError("Invalid importance")
        values["due_date"]=validate_due_date(values["due_date"])
        values["my_day_date"]=validate_my_day(values["my_day_date"])
        if schema in (1,2,3,4,5):
            if "folder_id" in values:raise ValueError("Legacy record contains folder field")
            values["folder_id"]=None
        elif schema in FOLDER_SCHEMAS:
            ident=values["folder_id"]
            if ident is not None and (not item_id_valid(ident) or (folders is not None and ident not in folders)):
                raise ValueError("Invalid or unknown folder identity")
        else:raise ValueError("Unsupported note schema")
        for key in ("id", "title", "kind", "body", "color", "state"):
            if not isinstance(values.get(key), str):
                raise ValueError(f"Missing or invalid {key}")
        if not values["id"].strip():
            raise ValueError("Empty identifier")
        if values["kind"] not in ("text", "checklist") or values["state"] not in ("active", "archived", "trashed"):
            raise ValueError("Unknown note kind/state")
        values.setdefault("trashed_from", "active")
        if values["trashed_from"] not in ("active", "archived"):
            raise ValueError("Invalid restore state")
        color=values["color"]
        if (schema in (1,2) and color not in COLORS) or (schema in (3,4,5,7,8,9,10,SCHEMA) and
                (color not in palette if palette is not None else color not in COLORS and not uuid_valid(color))):
            raise ValueError("Unknown colour")
        for key in ("pinned", "reminded"):
            if type(values.get(key)) is not bool:
                raise ValueError(f"Invalid {key}")
        items = values.get("items")
        if not isinstance(items, list) or any(
            not isinstance(item, dict) or not isinstance(item.get("text"), str)
            or type(item.get("done")) is not bool for item in items
        ):
            raise ValueError("Invalid checklist items")
        if schema == 1:
            if "completed" in values or "completed_at" in values or any("id" in item for item in items):
                raise ValueError("Schema 1 record contains schema 2 fields")
            values["completed"], values["completed_at"] = False, None
            values["items"] = [{"id": str(uuid.uuid5(uuid.NAMESPACE_URL,
                                  "mosayq-pad:item:" + values["id"] + ":" + str(i))),
                                "text": item["text"], "done": item["done"]} for i,item in enumerate(items)]
        elif schema in (2,3,4,5,7,8,9,10,SCHEMA):
            if type(values.get("completed")) is not bool or "completed_at" not in values:
                raise ValueError("Missing or invalid completion state")
            if values["completed"]:
                values["completed_at"] = parse_time(values["completed_at"])
            elif values["completed_at"] is not None:
                raise ValueError("Incomplete note has a completion timestamp")
            if schema in FOLDER_SCHEMAS and any(set(item)!={"id","text","done"} for item in items):
                raise ValueError("Unexpected or missing checklist item fields")
            if any(not item_id_valid(item.get("id")) for item in items):
                raise ValueError("Invalid checklist item identity")
            if len({item["id"] for item in items}) != len(items):
                raise ValueError("Duplicate checklist item identifiers")
            values["items"] = [{"id": item["id"], "text": item["text"], "done": item["done"]} for item in items]
        else:
            raise ValueError("Unsupported note schema")
        if values["kind"] == "text" and items:
            raise ValueError("Text note contains hidden checklist items")
        if values["kind"] == "checklist" and values["body"]:
            raise ValueError("Checklist contains hidden text content")
        tags = values.get("tags")
        if not isinstance(tags, list):
            raise ValueError("Invalid tags")
        values["tags"] = normalize_tags(tags)
        for key in ("created", "modified"):
            values[key] = parse_time(values.get(key))
        if values.get("reminder") is not None:
            values["reminder"] = parse_time(values["reminder"])
        else:
            values["reminder"] = None
        if schema in (1,2):
            if "link_bindings" in values: raise ValueError("Legacy record contains schema 3 fields")
            values["link_bindings"]={}
        bindings=values.get("link_bindings")
        if not isinstance(bindings,dict) or any(not isinstance(k,str) or not k or normalized(k)!=k
                or not isinstance(v,str) or not v.strip() for k,v in bindings.items()):
            raise ValueError("Invalid link bindings")
        if schema<4:
            if "calendar_date" in values: raise ValueError("Legacy record contains schema 4 field")
            values["calendar_date"]=None
        elif "calendar_date" not in values:
            raise ValueError("Missing calendar date field")
        values["calendar_date"]=validate_calendar_date(values["calendar_date"])
        defaults={"calendar_repeat":None,"reminder_rule":None,"reminder_snoozed_until":None,"reminder_generation":None}
        if schema<5:
            if any(k in values for k in defaults):raise ValueError("Legacy record contains schema 5 fields")
            values.update(defaults)
        elif any(k not in values for k in defaults):raise ValueError("Missing schema 5 field")
        if 5<=schema<10:
            repeat_value(values["calendar_repeat"])
            if values["reminder_rule"] is not None:
                if not isinstance(values["reminder_rule"],dict) or set(values["reminder_rule"])!={"repeat","anchor","zone"} or values["reminded"]:
                    raise ValueError("Invalid historical reminder rule")
                values["reminder_rule"]=canonical_alarm(values["reminder_rule"])
            values["calendar_repeat"]=canonical_repeat(values["calendar_repeat"],values["calendar_date"])
        if not values["calendar_date"] and values["calendar_repeat"] is not None:raise ValueError("Repeat without calendar date")
        validate_repeat(values["calendar_repeat"],values["calendar_date"])
        nominal=values["reminder"];rule=values["reminder_rule"];snooze=values["reminder_snoozed_until"];generation=values["reminder_generation"]
        if generation is not None and (not item_id_valid(generation) or nominal is None):raise ValueError("Invalid reminder generation")
        if rule is not None and (nominal is None or generation is None):
            raise ValueError("Invalid recurring reminder")
        if rule is not None:
            wall=validate_rule_structure(rule)
            # Terminal records retain their rule. Infinite series can end only
            # at the Gregorian representational boundary.
            if values["reminded"] and rule["recurrence"] and rule["recurrence"]["end"]["kind"]=="never":
                try:
                    if next_alarm(rule,nominal) is not None:raise ValueError("Infinite reminder cannot be finished")
                except ValueError:
                    # For unavailable zone data, preserve stored records for review.
                    if not stored or not reminder_problem(rule,nominal,True):raise
            if not stored and not valid_nominal(rule,nominal,values["reminded"]):raise ValueError("Invalid nominal reminder")
            if not values["reminded"] and rule["slot"] is not None and rule["recurrence"] and rule["slot"] in rule["recurrence"]["excluded"]:raise ValueError("Pending excluded occurrence")
        if snooze is not None:
            snooze=values["reminder_snoozed_until"]=parse_time(snooze)
            if not nominal or values["reminded"] or snooze<=nominal:raise ValueError("Invalid snooze")
        values.setdefault("due_repeat",None)
        validate_due_repeat(values["due_repeat"],values["due_date"],values["completed"])
        note=cls(**{key: values[key] for key in cls.__dataclass_fields__})
        if reconciled(note)!=bindings: raise ValueError("Binding has no corresponding literal link")
        return note

def historical_record10(note):
    row=asdict(note)
    if row.pop("due_repeat") is not None:raise ValueError("Historical record contains task recurrence")
    return row

def historical_schedule_record(note):
    row=historical_record10(note)
    row["calendar_repeat"]=legacy_repeat(note.calendar_repeat,note.calendar_date)
    if note.reminder_rule and note.reminded:raise ValueError("Finished extended alarm cannot be projected")
    row["reminder_rule"]=legacy_alarm(note.reminder_rule)
    return row

def readable_format(value):
    if value not in ("txt","md"):
        raise ValueError("Readable export format must be txt or md")
    return value

def markdown_inline(value):
    """Escape literal metadata, keeping Markdown headings and task markers structural."""
    return re.sub(r'([\\`*_{}\[\]()#+\-.!|<>~&])',r'\\\1',value.replace("\r"," ").replace("\n"," "))

def readable_note(note, format="txt", heading_level=1):
    format=readable_format(format)
    tags=json.dumps(note.tags,ensure_ascii=False)
    status={"active":"Active","archived":"Archived","trashed":"Trash"}[note.state]
    if format=="md":
        heading="#"*heading_level+" "+markdown_inline(note.display_title)
        metadata="**Tags:** "+markdown_inline(tags)+"\n\n**State:** "+status
        metadata += "\n\n**Completion:** " + ("Completed" if note.completed else "Incomplete")
        if note.kind=="checklist":
            items=[]
            for item in note.items:
                # Indent additional lines as part of the same Markdown task.
                text=item["text"].replace("\r\n","\n").replace("\r","\n")
                parts=text.split("\n")
                items.append(("- [x] " if item["done"] else "- [ ] ")+parts[0]+
                             "".join("\n  "+part for part in parts[1:]))
            body="\n".join(items)
        else:
            body=note.body
    else:
        heading=note.display_title
        metadata="Tags: "+tags+"\nState: "+status+"\nCompletion: "+("Completed" if note.completed else "Incomplete")
        body=note.preview
    if note.due_repeat:
        metadata+=("\n\n**Recurring deadline:** " if format=="md" else "\nRecurring deadline: ")+note.due_date+" · "+repeat_label(note.due_repeat["recurrence"])+" · anchor "+note.due_repeat["anchor"]
    if note.calendar_date:
        metadata += ("\n\n**Calendar date:** " if format=="md" else "\nCalendar date: ")+note.calendar_date
        if note.calendar_repeat is not None:metadata+=" ("+repeat_label(note.calendar_repeat)+")"
    if note.reminder:
        detail=note.reminder+(" · "+alarm_label(note.reminder_rule) if note.reminder_rule else "")
        if note.reminder_rule:detail+=" · "+note.reminder_rule["zone"]+" · anchor "+note.reminder_rule["anchor"]
        if note.reminded:detail+=" · acknowledged/finished"
        if note.reminder_snoozed_until:detail+=" · snoozed until "+note.reminder_snoozed_until
        metadata+=("\n\n**Reminder:** "+markdown_inline(detail) if format=="md" else "\nReminder: "+detail)
    return heading+"\n\n"+metadata+"\n\n"+body+"\n"

def export_filename(note,index,format):
    """Predictable unique, portable filenames; full original title stays in the document."""
    format=readable_format(format)
    title=unicodedata.normalize("NFC",note.display_title)
    title=re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]',"_",title).strip(" .")
    # Bound UTF-8 byte length for filesystem limits; do not split a code point.
    title=title.encode("utf-8","replace")[:120].decode("utf-8","ignore").strip(" .")
    return f"{index:04d} - {title or 'Untitled'}.{format}"

def default_data_dir():
    if os.name == "nt":
        base = Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "brunonlinespace" / "mosayq-pad"

def legacy_data_dir():
    return default_data_dir().with_name("mosaic-pad")

class BackupNotes(list):
    """List-compatible validated backup carrying its authoritative palette and folder catalogue."""
    def __init__(self,notes,palette,folders=None,groups=None,attributes=None):
        super().__init__(notes)
        self.palette=dict(palette)
        self.folders=dict(folders or {})
        self.groups=dict(groups or {})
        self.attributes=dict(attributes if attributes is not None else default_attributes(self.folders))

class LegacySchema6Error(ValueError):
    pass

def schema6_header(header):
    return (header[:16]==b"SQLite format 3\0" and
            int.from_bytes(header[60:64],"big")==6 and
            int.from_bytes(header[68:72],"big")==APP_ID)

def schema6_preflight(path):
    """Detect retired schema even when page 1 is only in a committed WAL.
    Read-only conservative rejection: SQLite remains the authoritative validator
    of all supported profiles. Do not create a WAL index on a retired profile.
    """
    with path.open("rb") as stream:
        if schema6_header(stream.read(100)):return True
    wal=Path(str(path)+"-wal")
    if not wal.exists():return False
    with wal.open("rb") as stream:
        header=stream.read(32)
        if len(header)!=32 or header[:4] not in (b"7\x7f\x06\x82",b"7\x7f\x06\x83"):return False
        page=int.from_bytes(header[8:12],"big")
        if page<512 or page>65536 or page&(page-1):return False
        pending=False
        while True:
            frame=stream.read(24)
            if len(frame)!=24 or frame[8:16]!=header[16:24]:break
            if int.from_bytes(frame[:4],"big")==1:
                data=stream.read(page)
                if len(data)!=page:break
                pending=schema6_header(data)
            else:
                # Read, rather than seek, so truncated frames are never
                # mistaken for committed page-1 updates.
                if len(stream.read(page))!=page:break
            if frame[4:8]!=b"\0"*4 and pending:return True
    return False

_UNSET=object()

class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.last_safety_point = None
        self.migration_snapshot = None
        self.migration_source_version = None
        create_private_dir(self.path.parent)
        existed = self.path.exists()
        if self.path.is_symlink():
            raise ValueError("Unsafe database link")
        if existed:
            validate_internal_file(self.path)
            for suffix in ("-wal","-shm","-journal"):
                validate_internal_file(Path(str(self.path)+suffix))
            info = self.path.stat()
            if not self.path.is_file() or info.st_nlink != 1:
                raise ValueError("Unsafe database path")
            # Direct header preflight avoids SQLite sidecar bookkeeping on
            # ordinary closed schema-6 databases. The subsequent SQLite check
            # also rejects schema 6 when its header version is in the WAL.
            if schema6_preflight(self.path):
                raise LegacySchema6Error("Schema 6 belongs to the retired 0.1.1–0.1.3 line; use --convert-schema6 SOURCE --data-dir NEW_DIRECTORY")
            # Inspect using a read-only connection before altering schema, permissions or journal.
            check = sqlite3.connect(self.path.resolve().as_uri()+"?mode=ro",uri=True,timeout=10)
            try:
                self._verify(check)
            finally:
                check.close()
            private_existing_file(self.path)
            for suffix in ("-wal","-shm","-journal"):
                private_existing_file(Path(str(self.path)+suffix))
        else:
            if not private_empty_file(self.path):
                raise FileExistsError("Database appeared during creation; retry")
        self.db = sqlite3.connect(self.path, timeout=10)
        try:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA busy_timeout=10000")
            if not existed:
                with self.db:
                    self.db.execute("CREATE TABLE notes (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
                    self._create_palette()
                    self._create_folders()
                    self._create_folder_details({})
                    self.db.execute(f"PRAGMA user_version={SCHEMA}")
                    self.db.execute(f"PRAGMA application_id={APP_ID}")
            else:
                version = self._verify(self.db)
                if version in LEGACY_SCHEMAS:
                    self._migrate_legacy(version)
                else:
                    with self.db:
                        self.db.execute(f"PRAGMA application_id={APP_ID}")
        except Exception:
            self.db.close()
            raise

    @staticmethod
    def _decode(row, schema=SCHEMA, palette=None, folders=None):
        try:
            note=Note.from_dict(strict_json(row[1]), schema, palette, stored=True, folders=folders)
            if note.id != row[0]:
                raise ValueError("Record identifier differs from its primary key")
            return note
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError(f"Invalid note record {row[0]!r}: {exc}") from exc

    @classmethod
    def _verify(cls,db):
        version=db.execute("PRAGMA user_version").fetchone()[0]
        identity=db.execute("PRAGMA application_id").fetchone()[0]
        if version==6 and identity==APP_ID:
            raise LegacySchema6Error("Schema 6 belongs to the retired 0.1.1–0.1.3 line; use --convert-schema6 SOURCE --data-dir NEW_DIRECTORY")
        if version not in (*LEGACY_SCHEMAS,SCHEMA) or identity not in (0,APP_ID):
            raise ValueError("Not a supported Mosayq/Mosaic Pad database")
        objects=db.execute("SELECT type,name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()
        expected={("table","notes")} if version in (1,2) else {("table","notes"),("table","palette")}
        if version in FOLDER_SCHEMAS:expected.add(("table","folders"))
        if version==SCHEMA:expected.add(("table","folder_details"))
        if set(objects)!=expected:
            raise ValueError("Unexpected database tables or objects")
        info=db.execute("PRAGMA table_info(notes)").fetchall()
        if [(r[1],r[2].upper(),r[3],r[5]) for r in info] != [
            ("id","TEXT",0,1),("payload","TEXT",1,0)]:
            raise ValueError("Unsupported notes table layout")
        if db.execute("PRAGMA quick_check").fetchall()!=[("ok",)]:
            raise ValueError("SQLite integrity check failed")
        palette=cls._read_palette(db) if version>=3 else COLORS
        folders=cls._read_folders(db) if version in FOLDER_SCHEMAS else {}
        if version==SCHEMA:cls._read_folder_details(db,folders)
        for row in db.execute("SELECT id,payload FROM notes"):
            cls._decode(row, version,palette,folders)
        return version

    @staticmethod
    def _read_palette(db):
        info=db.execute("PRAGMA table_info(palette)").fetchall()
        if [(r[1],r[2].upper(),r[3],r[5]) for r in info]!=[("id","INTEGER",0,1),("payload","TEXT",1,0)]:
            raise ValueError("Unsupported palette table layout")
        rows=db.execute("SELECT id,payload FROM palette").fetchall()
        if len(rows)!=1 or rows[0][0]!=1: raise ValueError("Invalid palette table")
        return validate_palette(strict_json(rows[0][1]),COLORS)

    @property
    def palette(self):
        return self._read_palette(self.db)

    def _write_palette(self,palette):
        self.db.execute("INSERT INTO palette(id,payload) VALUES (1,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",
                        (json.dumps(palette_document(palette),ensure_ascii=False),))

    def _create_palette(self):
        self.db.execute("CREATE TABLE palette (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        self._write_palette(COLORS)

    @staticmethod
    def _read_folders(db):
        info=db.execute("PRAGMA table_info(folders)").fetchall()
        if [(r[1],r[2].upper(),r[3],r[5]) for r in info]!=[("id","TEXT",0,1),("name","TEXT",1,0)]:
            raise ValueError("Unsupported folder table layout")
        return validate_folders([{"id":k,"name":v} for k,v in db.execute("SELECT id,name FROM folders")])

    @property
    def folders(self):
        return self._read_folders(self.db)

    def _create_folders(self):
        self.db.execute("CREATE TABLE folders (id TEXT PRIMARY KEY, name TEXT NOT NULL)")

    @staticmethod
    def _read_folder_details(db,folders):
        info=db.execute("PRAGMA table_info(folder_details)").fetchall()
        if [(r[1],r[2].upper(),r[3],r[5]) for r in info]!=[("id","INTEGER",0,1),("payload","TEXT",1,0)]:
            raise ValueError("Invalid folder details table")
        rows=db.execute("SELECT id,payload FROM folder_details").fetchall()
        if len(rows)!=1 or rows[0][0]!=1:raise ValueError("Invalid folder details")
        d=strict_json(rows[0][1])
        if not isinstance(d,dict) or set(d)!={"groups","attributes"}:raise ValueError("Invalid folder details")
        return validate_catalogue(folders,d["groups"],d["attributes"])

    @property
    def folder_details(self):
        return self._read_folder_details(self.db,self.folders)

    def _write_folder_details(self,groups,attributes):
        groups,attributes=validate_catalogue(self.folders,folder_document(groups),attributes)
        self.db.execute("INSERT INTO folder_details VALUES (1,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",
                        (json.dumps({"groups":folder_document(groups),"attributes":attributes},ensure_ascii=False),))

    def _create_folder_details(self,folders):
        self.db.execute("CREATE TABLE folder_details (id INTEGER PRIMARY KEY,payload TEXT NOT NULL)")
        self._write_folder_details({},default_attributes(folders))

    def change_group(self,action,ident=None,name=None,*,expected=None):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            groups,attributes=self.folder_details
            if expected is not None and (groups,attributes)!=expected:raise ValueError("Folder groups changed; reopen the action")
            if action=="new":
                ident=str(uuid.uuid4());groups[ident]=folder_name(name)
            elif ident not in groups:raise ValueError("Group unavailable")
            elif action=="rename":groups[ident]=folder_name(name)
            elif action=="remove":
                self._recovery_point("before-delete")
                del groups[ident]
                for a in attributes.values():
                    if a["group_id"]==ident:a["group_id"]=None
            else:raise ValueError("Invalid group action")
            self._write_folder_details(groups,attributes)
            return ident

    def change_folder_details(self,ident,*,group_id=_UNSET,icon=_UNSET,expected,expected_name=None):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            groups,attributes=self.folder_details
            if (groups,attributes)!=expected or ident not in attributes or (expected_name is not None and self.folders.get(ident)!=expected_name):raise ValueError("Folder details changed")
            if group_id is not _UNSET:attributes[ident]["group_id"]=group_id
            if icon is not _UNSET:attributes[ident]["icon"]=icon
            self._write_folder_details(groups,attributes)

    def create_folder(self,name,group_id=None):
        name=folder_name(name)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            folders=self.folders
            if folder_key(name) in {folder_key(v) for v in folders.values()}:raise ValueError("Folder name already exists")
            groups,attributes=self.folder_details
            ident=str(uuid.uuid4())
            self.db.execute("INSERT INTO folders VALUES (?,?)",(ident,name))
            attributes[ident]={"group_id":group_id,"icon":"folder"}
            self._write_folder_details(groups,attributes)
            return ident

    def rename_folder(self,ident,name,expected):
        name=folder_name(name)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            folders=self.folders
            if ident not in folders or folders[ident]!=expected:raise ValueError("Folder changed; reopen rename")
            if name==expected:return False
            if any(k!=ident and folder_key(v)==folder_key(name) for k,v in folders.items()):
                raise ValueError("Folder name already exists")
            self.db.execute("UPDATE folders SET name=? WHERE id=?",(name,ident))
            return True

    def move_to_folder(self,ids,destination,*,expected,expected_name):
        ids=self._selection_ids(ids)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            folders=self.folders
            if destination is not None and (destination not in folders or folders[destination]!=expected_name):
                raise ValueError("Destination folder changed; reopen move")
            selected=self.selected(ids)
            if any(n.state not in ("active","archived") for n in selected):
                raise ValueError("Only active or archived notes can be moved")
            if {n.id:(n.state,n.folder_id) for n in selected}!={n.id:(n.state,n.folder_id) for n in expected}:
                raise ValueError("Selection or membership changed; reopen move")
            changed=0
            for n in selected:
                if n.folder_id!=destination:
                    self._put(replace(n,folder_id=destination,modified=now()));changed+=1
            return changed

    def remove_folder(self,ident,*,expected_name,expected_members,expected_details=None):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            folders=self.folders
            if ident not in folders or folders[ident]!=expected_name:raise ValueError("Folder changed; reopen removal")
            if expected_details is not None and self.folder_details!=expected_details:raise ValueError("Folder details changed; reopen removal")
            members=[n for n in self.all() if n.folder_id==ident]
            if {n.id:n for n in members}!={n.id:n for n in expected_members}:
                raise ValueError("Folder contents changed; reopen removal")
            self._recovery_point("before-delete")
            for n in members:self._put(replace(n,folder_id=None,modified=now()))
            groups,attributes=self.folder_details
            self.db.execute("DELETE FROM folders WHERE id=?",(ident,))
            del attributes[ident]
            self._write_folder_details(groups,attributes)
            return len(members)

    def _migrate_legacy(self,version):
        """Hold the write reservation while verifying a separate legacy snapshot."""
        self.db.execute("BEGIN IMMEDIATE")
        snapshot = None
        try:
            if self._verify(self.db) != version:
                raise ValueError("Database changed during migration")
            rows = self.db.execute("SELECT id,payload FROM notes ORDER BY id").fetchall()
            palette_rows=self.db.execute("SELECT id,payload FROM palette ORDER BY id").fetchall() if version>=3 else None
            palette=self._read_palette(self.db) if version>=3 else COLORS
            folder_rows=self.db.execute("SELECT id,name FROM folders ORDER BY id").fetchall() if version in FOLDER_SCHEMAS else None
            folders=self._read_folders(self.db) if version in FOLDER_SCHEMAS else {}
            snapshot = self.path.parent / ("before-schema11-" + str(uuid.uuid4()) + ".sqlite3")
            if not private_empty_file(snapshot):
                raise FileExistsError(snapshot)
            try:
                src = sqlite3.connect(self.path.resolve().as_uri()+"?mode=ro", uri=True)
                dst = sqlite3.connect(snapshot)
                try:
                    src.backup(dst)
                    if self._verify(dst) != version or dst.execute("SELECT id,payload FROM notes ORDER BY id").fetchall() != rows:
                        raise ValueError("Migration recovery snapshot failed verification")
                    if palette_rows is not None and dst.execute("SELECT id,payload FROM palette ORDER BY id").fetchall()!=palette_rows:
                        raise ValueError("Migration recovery palette failed verification")
                    if folder_rows is not None and dst.execute("SELECT id,name FROM folders ORDER BY id").fetchall()!=folder_rows:
                        raise ValueError("Migration recovery folders failed verification")
                finally:
                    dst.close()
                    src.close()
                private_existing_file(snapshot)
                with snapshot.open("r+b") as stream:
                    os.fsync(stream.fileno())
                if os.name=="posix":
                    fd=os.open(snapshot.parent,os.O_RDONLY|getattr(os,"O_DIRECTORY",0))
                    try: os.fsync(fd)
                    finally: os.close(fd)
            except Exception:
                snapshot.unlink(missing_ok=True)
                raise
            self.migration_snapshot = snapshot
            self.migration_source_version=version
            if version<3:self._create_palette()
            if version not in FOLDER_SCHEMAS:self._create_folders()
            self._create_folder_details(folders)
            for row in rows:
                self._put(self._decode(row, version,palette,folders))
            self.db.execute(f"PRAGMA user_version={SCHEMA}")
            self.db.execute(f"PRAGMA application_id={APP_ID}")
            self._verify(self.db)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def close(self):
        self.db.close()

    def _put(self, note):
        if note.folder_id is not None and (not item_id_valid(note.folder_id) or
                self.db.execute("SELECT 1 FROM folders WHERE id=?",(note.folder_id,)).fetchone() is None):
            raise ValueError("Folder unavailable")
        self.db.execute("INSERT INTO notes(id,payload) VALUES (?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",
                        (note.id, json.dumps(asdict(note), ensure_ascii=False)))

    def save(self, note):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            note=Note.from_dict(asdict(replace(note,link_bindings=reconciled(note))),palette=self.palette,stored=True)
            prior=self.get(note.id)
            if note.reminder_rule and (prior is None or prior.reminder_token!=note.reminder_token) and note.reminder_problem:
                raise ValueError(note.reminder_problem)
            if prior is not None:
                note.created=prior.created
                note.modified=prior.modified
                if note==prior:return prior
            note.modified=now()
            self._put(note)
            return note

    def commit_draft(self, baseline, candidate):
        """Compare editable fields, merge with latest independent metadata, commit once."""
        candidate = Note.from_dict(asdict(replace(candidate,link_bindings=reconciled(candidate))),palette=self.palette,stored=True)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            latest = self.get(candidate.id)
            if baseline is None:
                if latest is not None:
                    raise ValueError("Draft identifier already exists")
                if candidate.state != "active":
                    raise ValueError("New draft must be active")
                if candidate.reminder_problem:raise ValueError(candidate.reminder_problem)
                result = replace(candidate, modified=now())
            else:
                if (candidate.id,candidate.kind,candidate.state)!=(baseline.id,baseline.kind,baseline.state):
                    raise ValueError("Draft identity or kind changed")
                if not latest or latest.id != baseline.id or latest.kind != baseline.kind or latest.state != baseline.state or latest.state == "trashed":
                    raise ValueError("The saved note was moved, removed or changed; draft retained")
                if editable_fields(latest) != editable_fields(baseline):
                    raise ValueError("The saved note's editable content changed; draft retained")
                result = replace(latest, **editable_fields(candidate))
                result = replace(result,link_bindings=reconciled(result))
                if result == latest:
                    return latest
                result.modified = now()
            result=Note.from_dict(asdict(result),palette=self.palette,stored=True)
            self._put(result)
            return result

    def set_planning(self,ids,field,value,*,expected,day=None):
        """One reserved transaction; compare only relevant independent metadata."""
        if field=="important":
            if type(value) is not bool:raise ValueError("Invalid importance")
        elif field=="due_date":value=validate_due_date(value)
        elif field=="my_day_date":
            day=validate_my_day(day)
            value=validate_my_day(value)
            if day is None or (value is not None and value!=day):raise ValueError("My Day requires the captured local day")
        else:raise ValueError("Unknown planning field")
        ids=self._selection_ids(ids)
        expected=list(expected)
        if len(expected)!=len(ids) or {n.id for n in expected}!=set(ids):
            raise ValueError("Invalid expected selection")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            selected=self.selected(ids)
            if field=="due_date" and any(n.due_repeat for n in selected):
                raise ValueError("Edit recurring deadlines individually")
            if field=="my_day_date":
                if local_day()!=day:raise ValueError("The local day changed; reopen the action")
                if any(n.state!="active" or n.completed for n in selected):
                    raise ValueError("My Day requires active, incomplete notes")
            elif any(n.state not in ("active","archived") for n in selected):
                raise ValueError("Selection contains notes ineligible for this action")
            def identity(n):
                return (n.state,getattr(n,field),n.completed if field=="my_day_date" else None)
            if {n.id:identity(n) for n in selected}!={n.id:identity(n) for n in expected}:
                raise ValueError("Selected notes changed; reopen the action")
            changed=0
            for n in selected:
                if field=="my_day_date" and value is None and n.my_day_date!=day:continue
                if getattr(n,field)!=value:
                    self._put(Note.from_dict(asdict(replace(n,**{field:value,"modified":now()})),palette=self.palette,stored=True))
                    changed+=1
            if field=="my_day_date" and local_day()!=day:raise ValueError("The local day changed; reopen the action")
            return changed

    def set_task_schedule(self,expected,due,rule):
        validate_due_repeat(rule,validate_due_date(due),expected.completed)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            latest=self.get(expected.id)
            if latest is None or latest.state not in ("active","archived") or (latest.state,latest.due_date,latest.due_repeat,latest.completed)!=(expected.state,expected.due_date,expected.due_repeat,expected.completed):
                raise ValueError("Task schedule changed; reopen")
            if (due,rule)==(latest.due_date,latest.due_repeat):return latest
            result=replace(latest,due_date=due,due_repeat=rule,modified=now())
            self._put(Note.from_dict(asdict(result),palette=self.palette,stored=True))
            return result

    def complete_task(self,expected,day,stop=False):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            latest=self.get(expected.id)
            if latest!=expected or latest is None or not latest.due_repeat or latest.completed or latest.state not in ("active","archived") or (latest.state!="active" and not stop) or local_day()!=day:
                raise ValueError("Task changed or local day changed; reopen completion")
            next_date=None if stop else next_task_date(latest,day)
            done=replace(latest,**completion_fields(latest,True),due_repeat=None,modified=now())
            successor=None
            if next_date:
                successor=replace(latest,id=str(uuid.uuid4()),items=[new_item(i["text"]) for i in latest.items],
                    state="active",trashed_from="active",completed=False,completed_at=None,pinned=False,
                    my_day_date=None,calendar_date=None,calendar_repeat=None,reminder=None,reminded=False,
                    reminder_rule=None,reminder_snoozed_until=None,reminder_generation=None,
                    due_date=next_date,created=now(),modified=now())
                successor=replace(successor,link_bindings={k:successor.id if v==latest.id else v for k,v in reconciled(successor).items()})
                successor=Note.from_dict(asdict(successor),palette=self.palette,stored=True)
            self._put(Note.from_dict(asdict(done),palette=self.palette,stored=True))
            if successor:self._put(successor)
            if local_day()!=day:raise ValueError("Local day changed")
            return done,successor

    def set_calendar_date(self,note_id,expected_state,expected_date,value,repeat=_UNSET,expected_repeat=_UNSET):
        """Compare date/state, merge against current record in a reserved transaction."""
        value=validate_calendar_date(value)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            latest=self.get(note_id)
            if latest is None or latest.state=="trashed" or latest.state!=expected_state or latest.calendar_date!=expected_date:
                raise ValueError("Note or calendar date changed; reopen the date picker")
            if expected_repeat is not _UNSET and canonical_repeat(expected_repeat,expected_date)!=latest.calendar_repeat:raise ValueError("Calendar repetition changed; reopen the date picker")
            repeat=canonical_repeat(latest.calendar_repeat if repeat is _UNSET else repeat,value) if value else None
            if value==latest.calendar_date and repeat==latest.calendar_repeat:return latest
            if repeat is not None:
                validate_repeat(repeat,value)
                exceptions_only=(value==latest.calendar_date and latest.calendar_repeat is not None and
                                 {**repeat,"excluded":[]}=={**latest.calendar_repeat,"excluded":[]})
                if not exceptions_only and not list(slots(date.fromisoformat(value),repeat,date.fromisoformat(value),1)):
                    raise ValueError("No eligible occurrence remains")
            result=Note.from_dict(asdict(replace(latest,calendar_date=value,calendar_repeat=repeat,modified=now())),palette=self.palette,stored=True)
            self._put(result)
            return result

    def copy_item_to_note(self, note_id, item_id, title):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            source = self.get(note_id)
            if not source or source.kind != "checklist" or source.state == "trashed":
                raise ValueError("Checklist is not available")
            item = next((i for i in source.items if i["id"] == item_id), None)
            if item is None:
                raise ValueError("Checklist item is no longer available")
            result = replace(Note.new(), title=title, body=item["text"],
                             color=source.color, tags=list(source.tags),folder_id=source.folder_id)
            result=replace(result,link_bindings=reconciled(result,source.link_bindings))
            result=Note.from_dict(asdict(result),palette=self.palette,stored=True)
            self._put(result)
            return result

    def get(self, note_id):
        row = self.db.execute("SELECT id,payload FROM notes WHERE id=?", (note_id,)).fetchone()
        return self._decode(row,palette=self.palette,folders=self.folders) if row else None

    def all(self):
        palette=self.palette
        folders=self.folders
        return [self._decode(row,palette=palette,folders=folders) for row in self.db.execute("SELECT id,payload FROM notes")]

    def _recovery_point(self, origin):
        from .backups import safety_point
        self.last_safety_point=None
        self.last_safety_point=safety_point(self,origin)
        return self.last_safety_point

    def delete(self, note_id, expected=None):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            note=self.get(note_id)
            if note is None or note.state!="trashed" or (expected is not None and note!=expected):
                raise ValueError("Only unchanged trashed notes can be permanently deleted")
            self._recovery_point("before-delete")
            self.db.execute("DELETE FROM notes WHERE id=?", (note_id,))

    def empty_trash(self, expected=None):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            notes=[note for note in self.all() if note.state=="trashed"]
            if expected is not None and {n.id:n for n in notes}!={n.id:n for n in expected}:
                raise ValueError("Trash changed; reopen the confirmation")
            if notes:
                self._recovery_point("before-delete")
                self.db.executemany("DELETE FROM notes WHERE id=?",[(n.id,) for n in notes])
        return len(notes)

    def duplicate(self, note, keep_checked=True, keep_completed=False):
        copy = replace(note, id=str(uuid.uuid4()), title=note.display_title + " (copy)",
                       items=[new_item(i["text"], i["done"] if keep_checked else False) for i in note.items],
                       completed=bool(keep_completed and note.completed),
                       completed_at=now() if keep_completed and note.completed else None,
                       state="active", pinned=False, my_day_date=None, due_repeat=None, reminder=None, reminded=False, reminder_rule=None, reminder_snoozed_until=None, reminder_generation=None, trashed_from="active",
                       created=now(), modified=now())
        copy=replace(copy,link_bindings={k:copy.id if v==note.id else v for k,v in reconciled(copy).items()})
        return self.save(copy)

    def link_candidates(self,key,notes=None):
        notes=self.all() if notes is None else notes
        candidates=[n for n in notes if n.state!="trashed" and n.effective_title and normalized(n.effective_title)==key]
        return sorted(candidates,key=lambda n:(n.state,n.display_title.casefold(),n.modified,n.id))

    def link_state(self, source, key, notes=None):
        notes=self.all() if notes is None else notes
        if key in source.link_bindings:
            target=next((n for n in notes if n.id==source.link_bindings[key]),None)
            if target and target.state!="trashed": return "bound",[target]
            return "unavailable",self.link_candidates(key,notes)
        candidates=self.link_candidates(key,notes)
        return ("unique" if len(candidates)==1 else "ambiguous" if candidates else "missing"),candidates

    def bind_link(self,source,key,target_id=None,*,new_kind=None,title=None,color="neutral",expected=None,force=False):
        """One transaction for explicit link resolution and optional target creation."""
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            latest=self.get(source.id)
            if not latest or latest.state=="trashed" or latest!=source or key not in note_links(latest):
                raise ValueError("Source changed; reopen the link")
            state,candidates=self.link_state(latest,key)
            signature=(state,tuple(n.id for n in candidates),tuple(n.id for n in self.link_candidates(key)))
            if expected is not None and signature!=expected:
                raise ValueError("Link candidates changed; reopen the resolver")
            if new_kind is not None:
                if not isinstance(title,str) or not title.strip(): raise ValueError("Enter a title")
                target=replace(Note.new(new_kind),title=title.strip(),color=color,folder_id=latest.folder_id)
                target=Note.from_dict(asdict(target),palette=self.palette,stored=True)
                self._put(target)
            else:
                target=self.get(target_id)
                if not target or target.state=="trashed": raise ValueError("Target is unavailable")
                if not force and target.id not in {n.id for n in candidates}:
                    raise ValueError("Target is no longer a match")
            if latest.link_bindings.get(key)!=target.id:
                latest=replace(latest,link_bindings={**latest.link_bindings,key:target.id})
                self._put(Note.from_dict(asdict(latest),palette=self.palette,stored=True))
            return latest,target

    def update_palette(self,baseline,desired,replacement,expected_notes=None):
        """Administrative change, all states, preserving content timestamps."""
        desired=validate_palette(palette_document(desired),COLORS)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            current=self.palette
            if list(current.items())!=list(baseline.items()): raise ValueError("Colours changed; reopen settings")
            removed=set(current)-set(desired)
            notes=self.all()
            if expected_notes is not None and {n.id:n.color for n in notes}!=expected_notes:
                raise ValueError("Notes changed; review colour reassignment again")
            if any(k not in removed or v not in desired for k,v in replacement.items()):
                raise ValueError("Invalid replacement colour")
            if any(n.color in removed and n.color not in replacement for n in notes):
                raise ValueError("Select a replacement for every used colour")
            self._write_palette(desired)
            for n in notes:
                if n.color in removed:
                    self._put(Note.from_dict(asdict(replace(n,color=replacement[n.color])),palette=desired,stored=True))
        return desired

    def tags(self, notes=None):
        return sorted(normalize_tags(tag for n in (self.all() if notes is None else notes) if n.state == "active" for tag in n.tags), key=str.casefold)

    def query(self, view="all", search="", tag=None, sort=None, color=None, notes=None, secondary="modified", include_archived=False, day=None, include_due=False, hide_completed=False, reverse=False):
        day=validate_due_date(day or local_day())
        notes = self.all() if notes is None else notes
        words = search.casefold().split()
        filtered = []
        for note in notes:
            if view == "calendar":
                match = bool(note.calendar_date) and (note.state=="active" or (include_archived and note.state=="archived"))
            elif view == "archive":
                match = note.state == "archived"
            elif view == "trash":
                match = note.state == "trashed"
            else:
                match = note.state == "active"
                if view in PLANNING_VIEWS:
                    match &= planning_match(note,view,day,include_due)
                if view == "pinned":
                    match &= note.pinned
                if view == "completed":
                    match &= note.completed
                if view == "checklists":
                    match &= note.kind == "checklist"
                if view == "reminders":
                    match &= bool(note.reminder and not note.reminded)
                if view == "folder":
                    match &= note.folder_id==tag and tag is not None
                if view == "unfiled":
                    match &= note.folder_id is None
                if view == "tag":
                    match &= any(t.casefold() == (tag or "").casefold() for t in note.tags)
            if hide_completed and view in ("all","pinned","checklists","folder","unfiled","tag") and note.completed:match=False
            searchable = "\n".join((note.title, note.effective_title, note.body, note.preview, *note.tags)).casefold()
            if match and (color is None or color == note.color) and all(word in searchable for word in words):
                filtered.append(note)
        # Stable UUID tie-break is independent of sort direction.
        filtered.sort(key=lambda n: n.id)
        if sort is None:sort="reminder" if view=="reminders" else "modified"
        if sort == "title" or (sort == "color" and secondary == "title"):
            filtered.sort(key=lambda n: n.display_title.casefold(),reverse=reverse)
        elif sort == "created":
            filtered.sort(key=lambda n: parse_time(n.created), reverse=not reverse)
        else:
            filtered.sort(key=lambda n: parse_time(n.modified), reverse=(not reverse if sort=="modified" else True))
        if sort == "color":
            order = {key: index for index, key in enumerate(self.palette)}
            filtered.sort(key=lambda n: order[n.color],reverse=reverse)
        elif sort == "due_date":
            filtered.sort(key=lambda n: n.due_date or "",reverse=reverse)
            filtered.sort(key=lambda n:n.due_date is None)
        elif sort=="calendar_date":
            filtered.sort(key=lambda n:n.calendar_date or "",reverse=reverse)
            filtered.sort(key=lambda n:n.calendar_date is None)
        elif sort=="importance":filtered.sort(key=lambda n:not n.important,reverse=reverse)
        elif sort=="completion":filtered.sort(key=lambda n:n.completed,reverse=reverse)
        elif sort=="completed_at":
            filtered.sort(key=lambda n:n.completed_at or "",reverse=not reverse)
            filtered.sort(key=lambda n:n.completed_at is None)
        elif sort == "reminder":
            filtered.sort(key=lambda n: parse_time(n.reminder_effective) if n.reminder and not n.reminded else "",reverse=reverse)
            filtered.sort(key=lambda n:not (n.reminder and not n.reminded))
        if view not in ("archive", "trash") and not (view=="reminders" and sort=="reminder"):
            filtered.sort(key=lambda n: not n.pinned)
        return filtered

    def color_counts(self,notes):
        """Count the collection/search/tag result before applying its colour filter."""
        result = dict.fromkeys(self.palette, 0)
        for note in notes:
            result[note.color] += 1
        return result

    @staticmethod
    def _selection_ids(ids):
        if isinstance(ids, (str, bytes)):
            raise ValueError("Selection must contain note identifiers")
        ids = list(ids)
        if not ids or any(not isinstance(i, str) or not i.strip() for i in ids):
            raise ValueError("Select at least one valid note")
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate selected note identifiers")
        return ids

    def selected(self, ids):
        """Resolve the exact ordered selection in a single read snapshot."""
        ids = self._selection_ids(ids)
        notes = {n.id: n for n in self.all()}
        if any(i not in notes for i in ids):
            raise ValueError("A selected note no longer exists")
        return [notes[i] for i in ids]

    def batch(self, ids, action, *, color=None, tags=None, expected=None):
        """Validate the whole selection before writes, then commit once or roll back."""
        ids = self._selection_ids(ids)
        allowed = {"archive": {"active"}, "unarchive": {"archived"},
                   "trash": {"active", "archived"}, "restore": {"trashed"},
                   "color": {"active", "archived"}, "add_tags": {"active", "archived"},
                   "remove_tags": {"active", "archived"}, "complete": {"active","archived"},
                   "uncomplete": {"active","archived"}, "delete": {"trashed"}}
        if action not in allowed:
            raise ValueError("Unknown batch action")
        if action == "color" and color not in self.palette:
            raise ValueError("Unknown colour")
        if action in ("add_tags", "remove_tags"):
            if not isinstance(tags, (list, tuple)):
                raise ValueError("Tags must be a list")
            tags = normalize_tags(tags)
            if not tags:
                raise ValueError("Enter at least one tag")
        changed = 0
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            notes = self.selected(ids)
            if any(n.state not in allowed[action] for n in notes):
                raise ValueError("Selection contains notes ineligible for this action")
            if action in ("complete","uncomplete") and any(n.due_repeat for n in notes):raise ValueError("Complete recurring tasks individually")
            if action=="delete" and notes:
                if expected is not None and {n.id:n for n in notes}!={n.id:n for n in expected}:
                    raise ValueError("Selected notes changed; reopen the confirmation")
                self._recovery_point("before-delete")
            for n in notes:
                if action == "delete":
                    self.db.execute("DELETE FROM notes WHERE id=?", (n.id,))
                    changed += 1
                    continue
                if action == "archive":
                    updated = replace(n, state="archived")
                elif action == "unarchive":
                    updated = replace(n, state="active")
                elif action == "trash":
                    updated = replace(n, state="trashed", trashed_from=n.state)
                elif action == "restore":
                    updated = replace(n, state=n.trashed_from)
                elif action == "color":
                    updated = replace(n, color=color)
                elif action in ("complete","uncomplete"):
                    updated = replace(n, **completion_fields(n, action=="complete"))
                elif action == "add_tags":
                    updated = replace(n, tags=normalize_tags(n.tags + tags))
                else:
                    remove = {tag.casefold() for tag in tags}
                    updated = replace(n, tags=[tag for tag in n.tags if tag.casefold() not in remove])
                if updated != n:
                    updated.modified = now()
                    self._put(Note.from_dict(asdict(updated),palette=self.palette,stored=True))
                    changed += 1
        return changed

    def due(self,moment=None,notes=None):
        moment=parse_time(moment or now())
        return [n for n in (self.all() if notes is None else notes) if n.is_due(moment)]

    def change_reminder(self,note_id,token,action,*,value=None,rule=None,moment=None,minutes=None):
        """CAS on one occurrence, not on editable content. All writes atomic."""
        moment=parse_time(moment or now())
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            latest=self.get(note_id)
            if not latest or latest.state!="active" or latest.reminder_token!=token:
                raise ValueError("Reminder changed; reopen the note")
            if action=="unchanged":return latest
            if action=="schedule":
                rule=canonical_alarm(rule)
                if rule is not None and (not value or not valid_nominal(rule,value)):
                    raise ValueError("Invalid new recurring reminder")
                if rule is not None:rule={**rule,"slot":nominal_slot(rule,value).isoformat()}
                result=replace(latest,reminder=parse_time(value) if value else None,reminded=False,
                               reminder_rule=rule,reminder_snoozed_until=None,
                               reminder_generation=str(uuid.uuid4()) if value else None,modified=now())
            elif action=="exceptions":
                prior=latest.reminder_rule
                if not prior or not prior["recurrence"] or not rule or latest.reminder_problem:
                    raise ValueError("Recurring reminder unavailable")
                rule=canonical_alarm(rule)
                validate_rule_structure(rule)
                if not rule["recurrence"]:raise ValueError("Not a recurring rule")
                def base(r):
                    return {**r,"slot":None,"recurrence":{**r["recurrence"],"excluded":[]}}
                if base(prior)!=base(rule):raise ValueError("Schedule changed; use Reschedule")
                rule={**rule,"slot":prior["slot"]}
                if latest.reminded:
                    # Exception management cannot reactivate an ended series.
                    result=replace(latest,reminder_rule=rule,modified=now())
                else:
                    slot=nominal_slot(prior,latest.reminder)
                    if slot is None:raise ValueError("Occurrence needs review")
                    if slot.isoformat() in rule["recurrence"]["excluded"]:
                        following=next_alarm_pair(rule,max(instant(moment),instant(latest.reminder)))
                        result=replace(latest,reminder=stamp(following[1]) if following else latest.reminder,
                                       reminded=following is None,reminder_snoozed_until=None,
                                       reminder_rule={**rule,"slot":(following[0] if following else slot).isoformat()},modified=now())
                    else:result=replace(latest,reminder_rule={**rule,"slot":slot.isoformat()},modified=now())
            elif action in ("ack","snooze","skip"):
                if not latest.reminder or latest.reminded or latest.reminder_problem or (action!="skip" and instant(latest.reminder)>instant(moment)):
                    raise ValueError("No pending due reminder")
                if action=="snooze":
                    if minutes is not None:
                        if type(minutes) is not int or minutes not in SNOOZE_MINUTES:raise ValueError("Invalid snooze duration")
                        target=stamp(instant(moment)+timedelta(minutes=minutes))
                    else:target=parse_time(value)
                    if instant(target)<=max(instant(moment),instant(latest.reminder)):raise ValueError("Snooze must be in the future")
                    result=replace(latest,reminder_snoozed_until=target)
                elif latest.reminder_rule:
                    rule=latest.reminder_rule
                    current_slot=nominal_slot(rule,latest.reminder)
                    if current_slot is None:raise ValueError("Occurrence needs review")
                    if action=="skip":
                        if not rule["recurrence"]:raise ValueError("Not a recurring reminder")
                        wall=validate_rule_structure(rule)
                        rule={**rule,"recurrence":with_exclusion(wall.date(),rule["recurrence"],current_slot)}
                    following=next_alarm_pair(rule,max(instant(moment),instant(latest.reminder)))
                    result=replace(latest,reminder=stamp(following[1]) if following else latest.reminder,
                                   reminded=following is None,reminder_snoozed_until=None,
                                   reminder_rule={**rule,"slot":(following[0] if following else current_slot).isoformat()})
                else:
                    if action=="skip":raise ValueError("Not a recurring reminder")
                    result=replace(latest,reminded=True,reminder_snoozed_until=None)
            else:raise ValueError("Invalid reminder action")
            result=Note.from_dict(asdict(result),palette=self.palette,stored=True)
            self._put(result)
            return result

    def document(self, notes=None):
        folders=self.folders
        groups,attributes=self.folder_details
        records=self.all() if notes is None else list(notes)
        if notes is not None:
            references={n.folder_id for n in records if n.folder_id is not None}
            if not references<=set(folders):raise ValueError("Unavailable folder in export")
            folders={k:v for k,v in folders.items() if k in references}
            attributes={k:v for k,v in attributes.items() if k in references}
            groups={k:v for k,v in groups.items() if k in {a["group_id"] for a in attributes.values()}}
        return {"format": BACKUP_FORMAT, "schema": SCHEMA, "exported": now(),
                "palette":palette_document(self.palette),**catalogue_document(folders,groups,attributes),
                "notes":[asdict(n) for n in records]}

    @staticmethod
    def read_document(path):
        from .backups import read_backup_file
        return read_backup_file(path)[0]

    @staticmethod
    def validate_document(doc):
        if isinstance(doc,dict) and doc.get("schema")==6:
            raise LegacySchema6Error("Schema 6 requires explicit --convert-schema6 SOURCE --data-dir NEW_DIRECTORY")
        if not isinstance(doc, dict) or doc.get("format") not in (BACKUP_FORMAT, LEGACY_FORMAT) or type(doc.get("schema")) is not int or doc.get("schema") not in (*LEGACY_SCHEMAS,SCHEMA) or not isinstance(doc.get("notes"), list):
            raise ValueError("Not a supported Mosayq Pad backup")
        schema=doc["schema"]
        groups={};attributes={}
        if schema==SCHEMA:
            if set(doc)!={"format","schema","exported","palette","folders","folder_groups","notes"} or doc["format"]!=BACKUP_FORMAT or parse_time(doc["exported"])!=doc["exported"]:raise ValueError("Invalid schema-11 document")
            if not isinstance(doc["folders"],list) or any(not isinstance(f,dict) or set(f)!={"id","name","group_id","icon"} for f in doc["folders"]):raise ValueError("Invalid folder definitions")
            folders=validate_folders([{"id":f["id"],"name":f["name"]} for f in doc["folders"]])
            groups,attributes=validate_catalogue(folders,doc["folder_groups"],{f["id"]:{"group_id":f["group_id"],"icon":f["icon"]} for f in doc["folders"]})
        elif schema in FOLDER_SCHEMAS:
            if set(doc)!={"format","schema","exported","palette","folders","notes"} or doc["format"]!=BACKUP_FORMAT:
                raise ValueError(f"Invalid schema-{schema} document fields")
            if parse_time(doc["exported"])!=doc["exported"]:raise ValueError("Noncanonical export time")
            folders=validate_folders(doc["folders"]);attributes=default_attributes(folders)
        else:
            if "folders" in doc or "folder_groups" in doc:raise ValueError("Legacy backup contains folder catalogue")
            folders={}
        palette=validate_palette(doc.get("palette"),COLORS) if schema>=3 else dict(COLORS)
        if schema<3 and "palette" in doc: raise ValueError("Legacy backup contains schema 3 palette")
        notes=[Note.from_dict(n,schema,palette,stored=True,folders=folders) for n in doc["notes"]]
        if len({n.id for n in notes})!=len(notes):raise ValueError("Duplicate note IDs in backup")
        return BackupNotes(notes,palette,folders,groups,attributes)

    def export(self, path, notes=None):
        document = self.document(notes)
        # Match the import limit; never produce an unrecoverable oversized backup.
        payload = json.dumps(document, ensure_ascii=False, indent=2)
        if len(payload.encode("utf-8")) > MAX_IMPORT:
            from .backups import capacity_error
            raise capacity_error(len(payload.encode("utf-8")),True)
        atomic_text(path,lambda stream:stream.write(payload),self.path)

    def export_text(self,path,note,format=None):
        format=readable_format(format or ("md" if Path(path).suffix.lower()==".md" else "txt"))
        atomic_text(path,lambda stream:stream.write(readable_note(note,format)),self.path)

    def export_scope(self,include_archived=True,include_trashed=False):
        states={"active"}
        if include_archived:
            states.add("archived")
        if include_trashed:
            states.add("trashed")
        notes=[note for note in self.all() if note.state in states]
        order={"active":0,"archived":1,"trashed":2}
        notes.sort(key=lambda note:(order[note.state],note.display_title.casefold(),note.id))
        return notes

    def export_all_document(self,path,format="txt",include_archived=True,include_trashed=False):
        format=readable_format(format)
        return self._export_document(path, self.export_scope(include_archived,include_trashed), format)

    def export_selected_document(self, path, ids, format="txt"):
        return self._export_document(path, self.selected(ids), readable_format(format))

    def _export_document(self, path, notes, format):
        if not notes:
            raise ValueError("No notes in the selected export scope")
        def write(stream):
            stream.write(("# " if format=="md" else "")+"Mosayq Pad — notes\n\n")
            for index,note in enumerate(notes):
                if index:
                    stream.write("\n---\n\n")
                stream.write(readable_note(note,format,heading_level=2))
        atomic_text(path,write,self.path)
        return len(notes)

    def export_all_files(self,directory,format="txt",include_archived=True,include_trashed=False):
        format=readable_format(format)
        return self._export_files(directory, self.export_scope(include_archived,include_trashed), format)

    def export_selected_files(self, directory, ids, format="txt"):
        directory = Path(directory)
        if directory.is_symlink():
            raise ValueError("Export directory must not be a symbolic link")
        return self._export_files(directory, self.selected(ids), readable_format(format))

    def _export_files(self, directory, notes, format):
        if not notes:
            raise ValueError("No notes in the selected export scope")
        directory=Path(directory)
        if not directory.is_dir():
            raise ValueError("Select an existing destination directory")
        # Exclusive new directory: never overwrite pre-existing files, even on a
        # case-insensitive filesystem or where note titles are identical.
        destination=Path(tempfile.mkdtemp(prefix="Mosayq-Pad-notes-"+datetime.now().strftime("%Y%m%d-%H%M%S-"),dir=directory))
        written=[]
        try:
            for index,note in enumerate(notes,1):
                target=destination/export_filename(note,index,format)
                self.export_text(target,note,format)
                written.append(target)
        except Exception:
            # Only remove files created by this operation. Never recursively remove a user directory.
            for target in written:
                target.unlink(missing_ok=True)
            try:
                destination.rmdir()
            except OSError:
                pass
            raise
        return destination,len(notes)

    def import_notes(self, notes, restore=False, *, _new_profile=False):
        incoming=getattr(notes,"palette",self.palette)
        incoming=validate_palette(palette_document(incoming),COLORS)
        raw_folders=getattr(notes,"folders",None)
        if raw_folders is None:
            references={n.folder_id for n in notes if n.folder_id is not None}
            raw_folders={k:v for k,v in self.folders.items() if k in references} if not restore else {}
        incoming_folders=validate_folders(folder_document(raw_folders))
        incoming_groups,incoming_attrs=validate_catalogue(incoming_folders,folder_document(getattr(notes,"groups",{})),getattr(notes,"attributes",default_attributes(incoming_folders)))
        validated=[Note.from_dict(asdict(n),palette=incoming,stored=True,folders=incoming_folders) for n in notes]
        if len({n.id for n in validated})!=len(validated): raise ValueError("Duplicate note IDs")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            existing={n.id for n in self.all()}
            reserved=existing | {n.id for n in validated}
            idmap={}
            for n in validated:
                new_id=n.id
                if not restore and n.id in existing:
                    new_id=str(uuid.uuid4())
                    while new_id in reserved: new_id=str(uuid.uuid4())
                    reserved.add(new_id)
                idmap[n.id]=new_id
            if restore:
                if _new_profile:
                    if existing or self.palette!=COLORS or self.folders or self.folder_details[0]:raise ValueError("Recovery target is not a new empty profile")
                else:self._recovery_point("before-restore")
                palette=incoming
                cmap={k:k for k in incoming}
                self.db.execute("DELETE FROM notes")
                self.db.execute("DELETE FROM folders")
                folders=dict(incoming_folders)
                groups=dict(incoming_groups);attributes=dict(incoming_attrs)
                fmap={k:k for k in folders}
                reused=0
            else:
                palette=dict(self.palette); cmap={}
                names={normalized(v[0]) for v in palette.values()}
                for k,v in incoming.items():
                    if k in palette and palette[k]==v:
                        cmap[k]=k; continue
                    dest=k if k not in palette else str(uuid.uuid4())
                    while dest in palette or (dest in incoming and dest!=k): dest=str(uuid.uuid4())
                    name,swatch=v; i=1
                    while normalized(name) in names:
                        suffix=f" (imported {i})"; name=v[0][:200-len(suffix)]+suffix; i+=1
                    palette[dest]=(name,swatch); names.add(normalized(name)); cmap[k]=dest
                folders=self.folders;fmap={};reused=0
                groups,attributes=self.folder_details
                gmap={}
                gnames={folder_key(v) for v in groups.values()}
                for k,v in incoming_groups.items():
                    dest=k if k not in groups else str(uuid.uuid4())
                    while dest in groups or (dest in incoming_groups and dest!=k):dest=str(uuid.uuid4())
                    name=v;i=1
                    while folder_key(name) in gnames:
                        suffix=f" (imported {i})";name=v[:200-len(suffix)]+suffix;i+=1
                    groups[dest]=name;gnames.add(folder_key(name));gmap[k]=dest
                names={folder_key(v) for v in folders.values()}
                for k,v in incoming_folders.items():
                    a=incoming_attrs[k]
                    mapped_attr={"group_id":gmap[a["group_id"]] if a["group_id"] else None,"icon":a["icon"]}
                    if k in folders and folder_key(folders[k])==folder_key(v) and attributes[k]==mapped_attr:
                        fmap[k]=k;reused+=1;continue
                    dest=k if k not in folders else str(uuid.uuid4())
                    while dest in folders or (dest in incoming_folders and dest!=k):dest=str(uuid.uuid4())
                    name=v;i=1
                    while folder_key(name) in names:
                        suffix=f" (imported {i})";name=v[:200-len(suffix)]+suffix;i+=1
                    folders[dest]=name;names.add(folder_key(name));fmap[k]=dest;attributes[dest]=mapped_attr
            folders=validate_folders(folder_document(folders))
            self.db.executemany("INSERT INTO folders VALUES (?,?) ON CONFLICT(id) DO NOTHING",folders.items())
            self._write_folder_details(groups,attributes)
            palette=validate_palette(palette_document(palette),COLORS)
            self._write_palette(palette)
            for n in validated:
                mapped=replace(n,id=idmap[n.id],color=cmap[n.color],folder_id=fmap[n.folder_id] if n.folder_id else None,
                               link_bindings={k:idmap.get(v,v) for k,v in n.link_bindings.items()})
                self._put(Note.from_dict(asdict(mapped),palette=palette,stored=True))
        self.last_import_summary={"notes_remapped":sum(k!=v for k,v in idmap.items()),
                                  "colours_remapped":sum(k!=v for k,v in cmap.items()),
                                  "colours_renamed":sum(incoming[k][0]!=palette[v][0] for k,v in cmap.items()),
                                  "folders_created":len(fmap)-reused,"folders_reused":reused,
                                  "folders_remapped":sum(k!=v for k,v in fmap.items()),
                                  "folders_renamed":sum(folder_key(incoming_folders[k])!=folder_key(folders[v]) for k,v in fmap.items())}
        return len(validated)

    def import_text(self, paths,folder_id=None):
        if folder_id is not None and folder_id not in self.folders:raise ValueError("Folder unavailable")
        notes = []
        total = 0
        for file in map(Path, paths):
            with file.open("rb") as stream:
                payload=stream.read(MAX_IMPORT-total+1)
            total+=len(payload)
            if total > MAX_IMPORT:
                raise ValueError("Combined text imports exceed 100 MiB")
            n = replace(Note.new(),folder_id=folder_id)
            n.title = file.stem
            n.body = payload.decode("utf-8-sig")
            notes.append(n)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if folder_id is not None and folder_id not in self.folders:
                raise ValueError("Folder unavailable; reopen import")
            for n in notes:
                if self.get(n.id) is not None:raise ValueError("Imported note identifier collision; retry import")
                self._put(Note.from_dict(asdict(n),palette=self.palette,stored=True))
        return len(notes)


def recover_to_new_dir(backup, destination):
    from .backups import recover_notes
    return recover_notes(Store.read_document(backup),destination)

def migrate_legacy_database(old_dir,new_dir):
    """Caller must hold both process locks. Retains the old directory unchanged."""
    old_dir,new_dir=Path(old_dir),Path(new_dir)
    source=old_dir/"notes.sqlite3"
    target=new_dir/"notes.sqlite3"
    if target.exists() or target.is_symlink() or (new_dir/"settings.ini").exists():
        raise FileExistsError("New data directory already contains data or preferences; migration refused")
    if not source.is_file() or source.is_symlink():
        raise ValueError("Legacy database missing or unsafe")
    validate_internal_file(source)
    for suffix in ("-wal","-shm","-journal"):
        validate_internal_file(Path(str(source)+suffix))
    with tempfile.TemporaryDirectory(prefix=".mosayq-migrate-",dir=new_dir) as directory:
        staged=Path(directory)/"notes.sqlite3"
        private_empty_file(staged)
        src=sqlite3.connect(source.resolve().as_uri()+"?mode=ro",uri=True)
        dst=sqlite3.connect(staged)
        try:
            Store._verify(src)
            src.backup(dst)
        finally:
            src.close()
            dst.close()
        check=Store(staged)
        try:
            count=len(check.all())
        finally:
            check.close()
        settings=old_dir/"settings.ini"
        if settings.is_file() and not settings.is_symlink():
            atomic_text(new_dir/"settings.ini",lambda stream:stream.write(settings.read_text(encoding="utf-8")))
        # Destination is still unused and caller holds exclusive lock.
        os.replace(staged,target)
        # Marker is not authoritative data; the existing target database prevents re-migration.
        try:
            atomic_text(new_dir/".legacy-migration-complete",lambda stream:stream.write("Mosaic Pad 0.01 data copied; original retained.\n"))
        except OSError:
            pass
        return count
