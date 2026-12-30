"""Bounded, local civil-date and timezone-aware reminder recurrence."""
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import re

REPEATS = {"none":"One time","daily":"Daily","weekly":"Weekly","monthly":"Monthly","yearly":"Yearly"}

def repeat_value(value):
    if not isinstance(value,str) or value not in REPEATS:
        raise ValueError("Invalid repetition")
    return value

def effective_title(title, body, items, kind):
    if title.strip(): return title.strip()
    texts = (item["text"] for item in items) if kind == "checklist" else (body,)
    for text in texts:
        for line in text.splitlines():
            if line.strip(): return line.strip()
    return ""

# Canonical recurrence: one object or None (one time). Weekdays are ISO 1..7.
PRESETS = {**REPEATS, "weekdays":"Weekdays","biweekly":"Every two weeks","custom":"Custom"}
SNOOZE_MINUTES = (5,10,15,20,25,30,45,60,120,180,360,720,1440)
RULE_KEYS = {"frequency","interval","weekdays","month_mode","ordinal","weekday","end","excluded"}

def civil(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",value):
        raise ValueError("Invalid civil date")
    return date.fromisoformat(value)

def make_rule(frequency,anchor,interval=1,weekdays=None,month_mode="date",ordinal=None,weekday=None,end=None,excluded=None):
    if frequency in ("none",None):return None
    if isinstance(anchor,str):anchor=civil(anchor)
    if not isinstance(anchor,date):raise ValueError("Recurring rule requires a date")
    if frequency=="weekdays":frequency,weekdays="weekly",[1,2,3,4,5]
    if frequency=="biweekly":frequency,interval="weekly",2
    return {"frequency":frequency,"interval":interval,
            "weekdays":sorted(set(weekdays if weekdays is not None else [anchor.isoweekday()])) if frequency=="weekly" else [],
            "month_mode":month_mode if frequency=="monthly" else None,
            "ordinal":ordinal if frequency=="monthly" and month_mode=="ordinal" else None,
            "weekday":weekday if frequency=="monthly" and month_mode=="ordinal" else None,
            "end":end or {"kind":"never","value":None},"excluded":sorted(set(excluded or []))}

def canonical_repeat(value,anchor):
    if isinstance(value,str):
        repeat_value(value)
        return make_rule(value,anchor)
    return value

def _month(anchor,r,k):
    total=(anchor.year-1)*12+anchor.month-1+k*r["interval"]
    y,m=divmod(total,12);y+=1;m+=1
    if not 1<=y<=9999:return None
    last=monthrange(y,m)[1]
    if r["month_mode"]=="ordinal":
        weekday=r["weekday"];ordinal=r["ordinal"]
        if ordinal==-1:day=last-(date(y,m,last).isoweekday()-weekday)%7
        else:day=1+(weekday-date(y,m,1).isoweekday())%7+7*(ordinal-1)
    else:day=min(anchor.day,last)
    return date(y,m,day)

def _first_week(anchor,r):
    return [d for d in r["weekdays"] if d>=anchor.isoweekday()]

def raw_occurrence(anchor,r,index):
    if index<0:return None
    if r is None:return anchor if index==0 else None
    f,n=r["frequency"],r["interval"]
    try:
        if f=="daily":return anchor+timedelta(days=index*n)
        if f=="weekly":
            first=_first_week(anchor,r)
            if index<len(first):return anchor+timedelta(days=first[index]-anchor.isoweekday())
            cycle,j=divmod(index-len(first),len(r["weekdays"]))
            return anchor+timedelta(days=(cycle+1)*n*7+r["weekdays"][j]-anchor.isoweekday())
        if f=="monthly":
            first=_month(anchor,r,0)
            return _month(anchor,r,index+(first<anchor))
        y=anchor.year+index*n
        if y>9999:return None
        return date(y,anchor.month,min(anchor.day,monthrange(y,anchor.month)[1]))
    except (ValueError,OverflowError):return None

def index_near(anchor,day,repeat):
    r=canonical_repeat(repeat,anchor)
    if r is None:return 0
    f,n=r["frequency"],r["interval"]
    if f=="daily":return max(0,(day-anchor).days//n)
    if f=="weekly":
        week=((day.toordinal()-day.isoweekday())-(anchor.toordinal()-anchor.isoweekday()))//7
        cycle=max(0,week//n)
        if cycle==0:return 0
        return len(_first_week(anchor,r))+(cycle-1)*len(r["weekdays"])
    if f=="monthly":
        first=_month(anchor,r,0)
        return max(0,((day.year-anchor.year)*12+day.month-anchor.month)//n-int(first<anchor))
    return max(0,(day.year-anchor.year)//n)

def eligible_slot(anchor,r,index):
    day=raw_occurrence(anchor,r,index)
    if not day or r is None:return day
    end=r["end"]
    if end["kind"]=="count" and index>=end["value"]:return None
    if end["kind"]=="date" and day.isoformat()>end["value"]:return None
    return day

def occurrence(anchor,repeat,index):
    """Scheduled slot by ordinal (exclusions do not renumber)."""
    r=canonical_repeat(repeat,anchor);day=eligible_slot(anchor,r,index)
    return day if not day or r is None or day.isoformat() not in r["excluded"] else None

def slot_index(anchor,r,day,include_excluded=False):
    if day<anchor:return None
    for i in range(index_near(anchor,day,r),index_near(anchor,day,r)+8):
        d=eligible_slot(anchor,r,i)
        if d is None or d>day:return None
        if d==day:
            return i if include_excluded or r is None or day.isoformat() not in r["excluded"] else None
    return None

def occurs_on(anchor,repeat,day):
    return slot_index(anchor,canonical_repeat(repeat,anchor),day) is not None

def slots(anchor,r,from_day,limit=5):
    """Bounded iterator; jump to the applicable cycle, not through history."""
    r=canonical_repeat(r,anchor)
    start=index_near(anchor,from_day,r)
    excluded=set(r["excluded"] if r else ())
    produced=0
    for i in range(start,start+limit+len(excluded)+16):
        d=eligible_slot(anchor,r,i)
        if d is None:return
        if d<from_day or d.isoformat() in excluded:continue
        yield d
        produced+=1
        if produced>=limit:return

def validate_repeat(r,anchor):
    if r is None:return None
    if isinstance(anchor,str):anchor=civil(anchor)
    if not isinstance(anchor,date) or not isinstance(r,dict) or set(r)!=RULE_KEYS:raise ValueError("Invalid recurrence rule")
    f=r["frequency"];n=r["interval"]
    if f not in ("daily","weekly","monthly","yearly") or type(n) is not int or not 1<=n<=999:raise ValueError("Invalid frequency or interval")
    days=r["weekdays"]
    if not isinstance(days,list) or any(type(d) is not int or not 1<=d<=7 for d in days) or days!=sorted(set(days)) or bool(days)!=(f=="weekly"):raise ValueError("Invalid weekdays")
    mode=r["month_mode"];ordinal=r["ordinal"];weekday=r["weekday"]
    if f=="monthly":
        if mode not in ("date","ordinal"):raise ValueError("Invalid monthly mode")
        if mode=="ordinal":
            if type(ordinal) is not int or ordinal not in (-1,1,2,3,4) or type(weekday) is not int or not 1<=weekday<=7:raise ValueError("Invalid ordinal weekday")
        elif ordinal is not None or weekday is not None:raise ValueError("Unexpected ordinal")
    elif any(v is not None for v in (mode,ordinal,weekday)):raise ValueError("Unexpected monthly fields")
    end=r["end"]
    if not isinstance(end,dict) or set(end)!={"kind","value"}:raise ValueError("Invalid recurrence end")
    if end["kind"]=="never":
        if end["value"] is not None:raise ValueError("Invalid recurrence end")
    elif end["kind"]=="count":
        if type(end["value"]) is not int or not 1<=end["value"]<=10000:raise ValueError("Invalid occurrence count")
    elif end["kind"]=="date":
        civil(end["value"])
    else:raise ValueError("Invalid recurrence end")
    if eligible_slot(anchor,r,0) is None:raise ValueError("End precedes first occurrence")
    exc=r["excluded"]
    if not isinstance(exc,list) or len(exc)>512 or any(not isinstance(x,str) for x in exc) or exc!=sorted(set(exc)):raise ValueError("Invalid excluded dates")
    for x in exc:
        if slot_index(anchor,r,civil(x),True) is None:raise ValueError("Excluded date is not a scheduled occurrence")
    return r

def with_exclusion(anchor,r,day):
    if r is None or not occurs_on(anchor,r,day):raise ValueError("No recurring occurrence on this date")
    value={**r,"excluded":sorted(set(r["excluded"]+[day.isoformat()]))}
    return validate_repeat(value,anchor)

def legacy_repeat(r,anchor):
    if r is None:return "none"
    for f in ("daily","weekly","monthly","yearly"):
        if r==make_rule(f,anchor):return f
    raise ValueError("Extended recurrence cannot be projected to legacy format")

def repeat_label(r):
    if r is None:return "One time"
    if isinstance(r,str):return REPEATS.get(r,r)
    f=r["frequency"];n=r["interval"]
    if f=="weekly":
        if n==1 and r["weekdays"]==[1,2,3,4,5]:label="Weekdays"
        else:label=("Weekly" if n==1 else f"Every {n} weeks")+" ("+", ".join(("Mon","Tue","Wed","Thu","Fri","Sat","Sun")[v-1] for v in r["weekdays"])+")"
    else:label=REPEATS[f] if n==1 else f"Every {n} "+{"daily":"days","monthly":"months","yearly":"years"}[f]
    if f=="monthly" and r["month_mode"]=="ordinal":
        label+=" ("+{-1:"last",1:"first",2:"second",3:"third",4:"fourth"}[r["ordinal"]]+" "+("Mon","Tue","Wed","Thu","Fri","Sat","Sun")[r["weekday"]-1]+")"
    if r["end"]["kind"]=="date":label+=" until "+r["end"]["value"]
    elif r["end"]["kind"]=="count":label+=f" · {r['end']['value']} occurrences"
    if r["excluded"]:label+=f" · {len(r['excluded'])} skipped"
    return label

def zone(name):
    if not isinstance(name,str) or not name or len(name)>255:raise ValueError("Invalid reminder timezone")
    try:return ZoneInfo(name)
    except (ZoneInfoNotFoundError,ValueError,OSError) as exc:raise ValueError("Unavailable reminder timezone: "+name) from exc

def stamp(moment):
    if moment.tzinfo is None:raise ValueError("Reminder time must have timezone")
    return moment.astimezone(timezone.utc).isoformat(timespec="microseconds")

def instant(value):
    if not isinstance(value,str):raise ValueError("Invalid reminder instant")
    result=datetime.fromisoformat(value.replace("Z","+00:00"))
    if result.tzinfo is None:raise ValueError("Reminder time must have timezone")
    return result.astimezone(timezone.utc)

def resolve_wall(wall, tz):
    """Choose earlier instant at folds; at gaps advance to first valid minute."""
    if wall.tzinfo is not None:raise ValueError("Expected local wall time")
    for _ in range(2881):
        valid=[]
        for fold in (0,1):
            try:
                value=wall.replace(tzinfo=tz,fold=fold).astimezone(timezone.utc)
                if value.astimezone(tz).replace(tzinfo=None)==wall:valid.append(value)
            except (OverflowError,ValueError):pass
        if valid:return min(valid)
        try:wall=wall.replace(second=0,microsecond=0)+timedelta(minutes=1)
        except OverflowError:break
    raise ValueError("Local wall time cannot be represented")

def canonical_alarm(rule):
    if rule is None:return None
    if isinstance(rule,dict) and set(rule)=={"repeat","anchor","zone"}:
        repeat_value(rule["repeat"])
        if rule["repeat"]=="none":raise ValueError("One-time reminder has no repeat rule")
        wall=datetime.fromisoformat(rule["anchor"])
        if wall.tzinfo is not None or wall.isoformat(timespec="minutes")!=rule["anchor"]:raise ValueError("Invalid reminder anchor")
        return {"kind":"timed","anchor":rule["anchor"],"zone":rule["zone"],"recurrence":make_rule(rule["repeat"],wall.date()),"slot":None}
    return rule

def validate_rule_structure(rule):
    if not isinstance(rule,dict) or set(rule)!={"kind","anchor","zone","recurrence","slot"}:raise ValueError("Invalid reminder rule")
    if rule["kind"]=="all-day":wall=datetime.combine(civil(rule["anchor"]),datetime.min.time())
    elif rule["kind"]=="timed":
        if not isinstance(rule["anchor"],str):raise ValueError("Invalid reminder anchor")
        wall=datetime.fromisoformat(rule["anchor"])
        if wall.tzinfo is not None or wall.isoformat(timespec="minutes")!=rule["anchor"] or rule["recurrence"] is None:raise ValueError("Invalid timed rule")
    else:raise ValueError("Invalid reminder kind")
    name=rule["zone"]
    if not isinstance(name,str) or len(name)>255 or not re.fullmatch(r"[A-Za-z0-9_+.-]+(?:/[A-Za-z0-9_+.-]+)*",name) or any(p in (".","..") for p in name.split("/")):raise ValueError("Invalid reminder timezone")
    validate_repeat(rule["recurrence"],wall.date())
    if rule["slot"] is not None and slot_index(wall.date(),rule["recurrence"],civil(rule["slot"]),True) is None:raise ValueError("Invalid nominal slot")
    return wall

def validate_rule(rule):
    rule=canonical_alarm(rule)
    return validate_rule_structure(rule),zone(rule["zone"])

def alarm_at(rule,index,parsed=None):
    rule=canonical_alarm(rule);wall,tz=parsed or validate_rule(rule)
    day=occurrence(wall.date(),rule["recurrence"],index)
    return resolve_wall(datetime.combine(day,wall.time()),tz) if day else None

def first_alarm_pair(rule):
    rule=canonical_alarm(rule);wall,tz=validate_rule(rule)
    for d in slots(wall.date(),rule["recurrence"],wall.date(),1):
        return d,resolve_wall(datetime.combine(d,wall.time()),tz)
    return None

def next_alarm_pair(rule,threshold):
    rule=canonical_alarm(rule);wall,tz=validate_rule(rule)
    threshold=instant(threshold) if isinstance(threshold,str) else threshold
    local=threshold.astimezone(tz).date()
    start=date.fromordinal(max(1,local.toordinal()-2))
    for d in slots(wall.date(),rule["recurrence"],start,10):
        alarm=resolve_wall(datetime.combine(d,wall.time()),tz)
        if alarm>threshold:return d,alarm
    return None

def next_alarm(rule,threshold):
    pair=next_alarm_pair(rule,threshold)
    return pair[1] if pair else None

def nominal_slot(rule,nominal,include_excluded=False):
    rule=canonical_alarm(rule);wall,tz=validate_rule(rule);moment=instant(nominal)
    if rule["slot"] is not None:
        d=civil(rule["slot"])
        if slot_index(wall.date(),rule["recurrence"],d,include_excluded) is not None and resolve_wall(datetime.combine(d,wall.time()),tz)==moment:return d
        return None
    local=moment.astimezone(tz).date()
    for ordinal in range(max(1,local.toordinal()-2),min(date.max.toordinal(),local.toordinal()+1)+1):
        d=date.fromordinal(ordinal)
        if slot_index(wall.date(),rule["recurrence"],d,include_excluded) is not None and resolve_wall(datetime.combine(d,wall.time()),tz)==moment:return d
    return None

def valid_nominal(rule,nominal,terminal=False):
    return nominal_slot(rule,nominal,terminal) is not None

def reminder_problem(rule,nominal,terminal=False):
    if rule is None:return None
    try:return None if valid_nominal(rule,nominal,terminal) else "Time-zone rules changed or occurrence needs review"
    except (ValueError,OverflowError,OSError,TypeError):return "Reminder time zone unavailable; review schedule"

def alarm_label(rule):
    if rule is None:return ""
    rule=canonical_alarm(rule)
    return ("All-day · " if rule["kind"]=="all-day" else "")+repeat_label(rule["recurrence"])

def legacy_alarm(rule):
    if rule is None:return None
    r=canonical_alarm(rule);wall=validate_rule_structure(r)
    if r["kind"]!="timed":raise ValueError("All-day reminder cannot be projected")
    return {"repeat":legacy_repeat(r["recurrence"],wall.date()),"anchor":r["anchor"],"zone":r["zone"]}
