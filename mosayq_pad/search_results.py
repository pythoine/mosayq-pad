"""Transient match presentation for Store.query's existing literal AND search."""
from dataclasses import dataclass
from itertools import islice
import heapq

TYPES={"all":"All matches","title":"Title","body":"Text","item":"Checklist items","tag":"Tags"}

def terms(query):
    return tuple(dict.fromkeys(query.casefold().split()))

@dataclass(frozen=True)
class Hit:
    kind: str
    ident: str | None
    start: int
    end: int
    term: str
    source: str
    status: bool=False

    @property
    def label(self):
        return "Checklist status" if self.status else TYPES[self.kind]

@dataclass(frozen=True)
class Snippet:
    text: str
    spans: tuple
    label: str

@dataclass(frozen=True)
class Summary:
    kinds: tuple
    snippets: dict
    first: dict
    title: Snippet | None
    compact: dict

    def excerpt(self,group="all",compact=False):
        for kind in ((group,) if group!="all" else ("body","item","tag","title")):
            if kind in self.snippets:return (self.compact if compact else self.snippets)[kind]
        return None

def folded_ranges(text,term,folded=None):
    """Yield exact original spans without allocating a per-character offset table."""
    if not term:return
    folded=text.casefold() if folded is None else folded
    same=len(folded)==len(text)
    # Unicode full casefold never contracts a single code point. Walk expansion
    # boundaries only when needed, preserving memory on large ASCII notes.
    pos=0;i=0;offset=0;prev=None
    while True:
        hit=folded.find(term,pos)
        if hit<0:return
        end=hit+len(term);pos=hit+1
        if same:a,b=hit,end
        else:
            while i<len(text) and offset+len(text[i].casefold())<=hit:
                offset+=len(text[i].casefold());i+=1
            a=i;j=i;o=offset
            while j<len(text) and o<end:
                o+=len(text[j].casefold());j+=1
            b=j
        if (a,b)!=prev:
            prev=(a,b);yield a,b

def text_hits(source,words,kind,ident=None,status=False):
    if not source or not words:return
    folded=source.casefold()
    def stream(word):
        for a,b in folded_ranges(source,word,folded):
            yield (a,b,word)
    last=None
    for a,b,w in heapq.merge(*(stream(w) for w in words)):
        if (a,b)==last:continue
        last=(a,b)
        yield Hit(kind,ident,a,b,w,source,status)

def fields(note):
    title=note.effective_title
    if title:yield "title",None,title,False
    if note.body:yield "body",None,note.body,False
    for item in note.items if note.kind=="checklist" else ():
        yield "item",item["id"],item["text"],False
        yield "item",item["id"],"☑" if item["done"] else "☐",True
    for i,tag in enumerate(note.tags):
        yield "tag",str(i),tag,False

def iter_hits(note,query,group="all"):
    words=terms(query)
    if not words:return
    for kind,ident,source,status in fields(note):
        if group!="all" and kind!=group:continue
        yield from text_hits(source,words,kind,ident,status)

def snippet(hit,words,limit=180,context=48):
    source=hit.source
    lo=max(0,hit.start-context)
    hi=min(len(source),max(hit.end,lo+limit))
    # A gigantic query term must not create a gigantic preview.
    hi=min(hi,lo+limit)
    prefix="…" if lo else ""
    suffix="…" if hi<len(source) else ""
    body=source[lo:hi]
    spans=[]
    # All actual spans in bounded context, including first match clipped at
    # a real truncation boundary. No fictitious matches in ellipsis.
    for m in text_hits(body,words,hit.kind):
        spans.append((len(prefix)+m.start,len(prefix)+m.end))
    a=max(lo,hit.start);b=min(hi,hit.end)
    if a<b:spans.append((a-lo+len(prefix),b-lo+len(prefix)))
    return Snippet(prefix+body+suffix,merge_spans(spans),hit.label)

def merge_spans(spans):
    out=[]
    for a,b in sorted(spans):
        if out and a<=out[-1][1]:out[-1]=(out[-1][0],max(b,out[-1][1]))
        else:out.append((a,b))
    return tuple(out)

def summarize(note,query):
    words=terms(query);first={};snippets={};compact={}
    if words:
        for kind,ident,source,status in fields(note):
            if kind in first:continue
            hit=next(text_hits(source,words,kind,ident,status),None)
            if hit is not None:
                first[kind]=hit;snippets[kind]=snippet(hit,words,context=24)
                compact[kind]=snippet(hit,words,limit=100,context=8)
    return Summary(tuple(first),snippets,first,compact.get("title"),compact)

def choices(note,query,group="all",offset=0,page=60):
    """Only materialize one selected-note page; never build a full hits list."""
    hits=list(islice(iter_hits(note,query,group),offset,offset+page+1))
    return hits[:page],len(hits)>page
