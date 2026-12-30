"""Private application files and safe export boundaries."""
from __future__ import annotations

import os
import re
import stat
import tempfile
from pathlib import Path

INTERNAL_NAMES = ("notes.sqlite3", "notes.sqlite3-wal", "notes.sqlite3-shm",
                  "notes.sqlite3-journal", "mosaic-pad.lock", "mosayq-pad.lock",
                  "settings.ini", ".legacy-migration-complete", "edit-draft.json", "backup-profile.json")

def create_private_dir(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path

def validate_internal_file(path):
    """Validate a protected path without writing anything."""
    path = Path(path)
    if path.is_symlink():
        raise ValueError(f"Unsafe symbolic link: {path}")
    if path.exists():
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError(f"Unsafe internal file: {path}")
        if os.name == "posix":
            if info.st_uid != os.getuid():
                raise PermissionError(f"Internal file is not owned by the current user: {path}")
            
def private_existing_file(path):
    """Only tighten known regular, singly-linked app-owned files."""
    path=Path(path)
    validate_internal_file(path)
    if path.exists() and os.name=="posix":
        path.chmod(0o600)

def private_empty_file(path):
    path = Path(path)
    if path.is_symlink():
        raise ValueError(f"Unsafe symbolic link: {path}")
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return False
    os.close(fd)
    return True

def guard_export(path, database):
    path = Path(path)
    database = Path(database)
    if path.is_symlink():
        raise ValueError("Export destination must not be a symbolic link")
    targets = {database, *(database.parent / name for name in INTERNAL_NAMES),
               *(Path(str(database)+suffix) for suffix in ("-wal","-shm","-journal"))}
    targets.update(database.parent.glob("before-schema*-*.sqlite3"))
    targets.update(database.parent.glob("before-restore-*.json"))
    targets.update(database.parent.glob("before-delete-*.json"))
    targets.update(database.parent.glob("retained-draft-*.json"))
    resolved = path.resolve()
    # Protect managed directories even after switching backup destinations.
    # All aliases of existing regular protected files with hard links fail closed.
    if path.exists() and path.stat().st_nlink>1:
        raise ValueError("Cannot overwrite a hard-linked file")
    if any(p.name=="Mosayq-Pad-Backups" or re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f-]{36}",p.name) for p in (resolved,*resolved.parents)) or (
        resolved==database.parent.resolve()/"backups" or database.parent.resolve()/"backups" in resolved.parents):
        raise ValueError("Cannot export into a managed recovery directory")
    if resolved.parent==database.parent.resolve() and re.fullmatch(r"(?:before-schema[0-9]+-.*\.sqlite3|before-(?:restore|delete)-.*\.json|retained-draft-.*\.json)",resolved.name):
        raise ValueError("Cannot overwrite a protected recovery file")
    for target in targets:
        if resolved == target.resolve():
            raise ValueError("Cannot overwrite application runtime files")
        if path.exists() and target.exists() and os.path.samefile(path,target):
            raise ValueError("Cannot overwrite an alias of an application runtime file")
    if path.exists() and not path.is_file():
        raise ValueError("Export destination must be a regular file")
    return path

def atomic_text(path, writer, database=None, *, private_internal=False):
    path = guard_export(path,database) if database is not None else Path(path)
    if private_internal:
        validate_internal_file(path)
    fd, name = tempfile.mkstemp(prefix="."+path.name+".",suffix=".tmp",dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="") as stream:
            writer(stream)
            stream.flush()
            os.fsync(stream.fileno())
        if database is not None:
            guard_export(path,database)
        if private_internal:
            validate_internal_file(path)
        os.replace(temp,path)
        if os.name=="posix":
            # Best effort directory sync; the committed replacement cannot be rolled back here.
            try:
                dirfd=os.open(path.parent,os.O_RDONLY | getattr(os,"O_DIRECTORY",0))
                try: os.fsync(dirfd)
                finally: os.close(dirfd)
            except OSError:
                pass
    finally:
        temp.unlink(missing_ok=True)
