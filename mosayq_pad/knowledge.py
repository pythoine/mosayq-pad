"""Pure local reference, catalogue and history validation."""
import re
import json
import unicodedata
import uuid

def normalized(value):
    return unicodedata.normalize("NFC",value.strip()).casefold()

def links(text):
    """Return (start, end, literal title, normalized key); malformed/nested pairs are literal."""
    base=0
    for line in text.splitlines(keepends=True):
        depth=0; start=0; valid=False
        for m in re.finditer(r"\[\[|\]\]",line):
            if m.group()=="[[":
                if not depth:
                    start=m.start(); valid=not (start and line[start-1]=="\\")
                else: valid=False
                depth+=1
            elif depth:
                depth-=1
                if depth==0 and valid:
                    label=line[start+2:m.start()]
                    if label.strip() and not any(c in label for c in "[]\r\n"):
                        yield base+start,base+m.end(),label.strip(),normalized(label)
        base+=len(line)

def note_links(note):
    result={}
    for text in ([note.body] if note.kind=="text" else (i["text"] for i in note.items)):
        for _,_,label,key in links(text):
            result.setdefault(key,label)
    return result

def reconciled(note,bindings=None):
    keys=note_links(note)
    return {k:v for k,v in (note.link_bindings if bindings is None else bindings).items() if k in keys}

def uuid_valid(value):
    try: return isinstance(value,str) and str(uuid.UUID(value))==value
    except (ValueError,TypeError,AttributeError): return False

def palette_document(palette):
    return [{"id":k,"name":v[0],"swatch":v[1]} for k,v in palette.items()]

def validate_palette(records,builtins):
    if not isinstance(records,list) or not 1<=len(records)<=4096:
        raise ValueError("Invalid colour catalogue")
    result={}; names=set()
    for row in records:
        if not isinstance(row,dict) or set(row)!={"id","name","swatch"}:
            raise ValueError("Invalid colour entry")
        k,name,swatch=row["id"],row["name"],row["swatch"]
        if not isinstance(k,str) or k in result or (k not in builtins and not uuid_valid(k)):
            raise ValueError("Invalid or duplicate colour identifier")
        if not isinstance(name,str) or not name.strip() or len(name)>200 or any(c in name for c in "\r\n\0"):
            raise ValueError("Colour needs a valid name")
        key=normalized(name)
        if key in names: raise ValueError("Duplicate colour name")
        if not isinstance(swatch,str) or not re.fullmatch("#[0-9a-fA-F]{6}",swatch):
            raise ValueError("Colour must be opaque RGB")
        names.add(key); result[k]=(name.strip(),swatch.lower())
    if "neutral" not in result: raise ValueError("Neutral colour cannot be removed")
    return result

def history_values(values):
    if not isinstance(values,(list,tuple)): return []
    result=[]; seen=set()
    for value in values:
        if not isinstance(value,str) or not value.strip() or len(value)>4096 or "\0" in value: continue
        key=normalized(value)
        if key not in seen:
            result.append(value.strip()); seen.add(key)
            if len(result)==20: break
    return result


INVALID_UNICODE = re.compile(r"[\ud800-\udfff]")

def strict_json(data):
    def pairs(items):
        result={}
        for key,value in items:
            if key in result:raise ValueError("Duplicate JSON member")
            result[key]=value
        return result
    value=json.loads(data,object_pairs_hook=pairs)
    # JSON escapes can create lone surrogate code points even when the file
    # bytes themselves were valid UTF-8. Such strings are not Unicode scalar
    # text and cannot round-trip through SQLite UTF-8. Refuse before exposing
    # a supposedly validated import, journal or backup to the application.
    # Ordinary UTF-8/Unicode JSON cannot contain an escaped surrogate
    # unless an escape marker is present. Avoid walking every decoded
    # record on the ordinary SQLite/search path. NUL bytes also select
    # the full check for UTF-16/32 JSON input accepted by json.loads.
    if isinstance(data,str):
        needs_check="\\u" in data
        if not needs_check and not data.isascii():
            try:
                data.encode("utf-8")
            except UnicodeEncodeError:
                needs_check=True
    else:
        needs_check=b"\\u" in data or b"\0" in data
    if not needs_check:
        return value
    def check(node):
        if isinstance(node,str):
            if not node.isascii() and INVALID_UNICODE.search(node):
                raise ValueError("Invalid Unicode surrogate in JSON")
        elif isinstance(node,dict):
            for key,item in node.items():
                check(key);check(item)
        elif isinstance(node,list):
            for item in node:check(item)
    check(value)
    return value
