"""Private, bounded edit recovery, separate from committed notes and their backups."""
from dataclasses import asdict, replace
from pathlib import Path
import json
import uuid
from .storage import Note, SCHEMA, MAX_IMPORT, editable_fields
from .knowledge import reconciled, strict_json
from .safety import validate_internal_file, private_existing_file, atomic_text

class DraftJournal:
    def __init__(self, directory):
        self.path=Path(directory)/"edit-draft.json"

    def write(self, baseline, draft, pending="", raw_tags=None):
        validate_internal_file(self.path)
        draft=replace(draft,link_bindings=reconciled(draft))
        payload=json.dumps({"schema":SCHEMA,"baseline":asdict(baseline) if baseline else None,
                            "draft":asdict(draft),"pending":pending,"raw_tags":raw_tags}, ensure_ascii=False)
        if len(payload.encode("utf-8"))>MAX_IMPORT:
            raise ValueError("Recovery draft exceeds 100 MiB")
        atomic_text(self.path,lambda out:out.write(payload),private_internal=True)
        private_existing_file(self.path)

    def read(self):
        validate_internal_file(self.path)
        if not self.path.exists():
            return None
        private_existing_file(self.path)
        with self.path.open("rb") as stream:
            raw=stream.read(MAX_IMPORT+1)
        if len(raw)>MAX_IMPORT:
            raise ValueError("Recovery draft exceeds 100 MiB")
        data=strict_json(raw)
        if not isinstance(data,dict) or type(data.get("schema")) is not int or data.get("schema") not in (1,2,3,4,5,7,8,9,10,SCHEMA) or not isinstance(data.get("pending"),str):
            raise ValueError("Invalid recovery draft")
        base=Note.from_dict(data["baseline"],data["schema"],stored=True) if data.get("baseline") is not None else None
        draft=Note.from_dict(data["draft"],data["schema"],stored=True)
        if (base is None and draft.state!="active") or draft.state=="trashed" or (base and (base.id!=draft.id or base.kind!=draft.kind or base.state!=draft.state)):
            raise ValueError("Invalid recovery target")
        raw_tags=data.get("raw_tags")
        if raw_tags is not None and not isinstance(raw_tags,str):
            raise ValueError("Invalid draft tags")
        return base,draft,data["pending"],raw_tags

    @staticmethod
    def classify(store, base, draft, pending=""):
        if draft.color not in store.palette or (base and base.color not in store.palette):
            return "conflict"
        saved=store.get(draft.id)
        # A newly materialised draft with a different date cannot be identified
        # as the same committed creation. Existing-note dates are independent.
        if base is None and saved and (saved.calendar_date,saved.calendar_repeat,saved.folder_id,saved.important,saved.due_date,saved.my_day_date,saved.due_repeat)!=(draft.calendar_date,draft.calendar_repeat,draft.folder_id,draft.important,draft.due_date,draft.my_day_date,draft.due_repeat):
            return "conflict"
        if saved and saved.kind==draft.kind and saved.state==draft.state and editable_fields(saved)==editable_fields(draft):
            return "resume" if pending.strip() else "committed"
        if base is None:
            if draft.folder_id is not None and draft.folder_id not in store.folders:return "missing_folder"
            return "resume" if saved is None else "conflict"
        if saved and saved.kind==base.kind and saved.state==base.state and editable_fields(saved)==editable_fields(base):
            return "resume"
        return "conflict"

    def clear(self):
        validate_internal_file(self.path)
        self.path.unlink(missing_ok=True)

    def retain(self):
        """Preserve invalid or conflicted recovery bytes instead of overwriting them."""
        validate_internal_file(self.path)
        target=self.path.parent/("retained-draft-"+str(uuid.uuid4())+".json")
        if target.exists():
            raise FileExistsError(target)
        self.path.rename(target)
        return target
