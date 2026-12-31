from __future__ import annotations

import sys
import html
import csv
import io
import os
import sqlite3
from dataclasses import replace
from copy import deepcopy
from datetime import date, datetime, timezone, timedelta
from .recurrence import REPEATS, effective_title, instant, stamp, resolve_wall, zone, alarm_at, occurs_on, repeat_label, alarm_label, canonical_repeat, first_alarm_pair, next_alarm_pair, nominal_slot, with_exclusion, SNOOZE_MINUTES, slots
from pathlib import Path
from . import APP_NAME, VERSION, DESKTOP_ID
from .storage import LegacySchema6Error, COLORS, Note, Store, normalize_tags, now, legacy_data_dir, migrate_legacy_database, new_item, editable_fields, completion_fields, folder_key
from .drafts import DraftJournal
from .backup_ui import BackupController, BackupManager, read_selected, as_local, wait_for_read
from .knowledge import links, note_links, normalized, history_values
from .knowledge_ui import PaletteDialog, LinkResolver
from .calendar_ui import CalendarPane, DateDialog, date_text, today, qt_date
from .recurrence_ui import RecurrenceEditor
from .storage import validate_calendar_date, validate_due_date, validate_my_day, local_day, planning_match, PLANNING_VIEWS, FOLDER_ICONS, next_task_date, validate_due_repeat
from .safety import create_private_dir, private_empty_file, private_existing_file, validate_internal_file
from .qt import QtCore as C, QtGui as G, QtWidgets as W, q, enum, execute, action_class
from . import search_results as matches
from .dialogs import show_shortcuts, show_about
from .presentation import (SidebarDelegate, CompactToolButton, ResponsiveNoteActions, bind_choice_menu,
    NAV_SECTION, NAV_HEADER, NAV_LABEL, NAV_COUNT, NAV_INDENT, NAV_COLLAPSED, SECTIONS, SECTION_LABELS)

_UNSET_REPEAT=object()
ROLE = q("ItemDataRole", "UserRole")
MATCH_ROLE = int(getattr(ROLE,"value",ROLE))+1
CHECKED = q("CheckState", "Checked")
UNCHECKED = q("CheckState", "Unchecked")
HORIZONTAL = q("Orientation", "Horizontal")
VERTICAL = q("Orientation", "Vertical")
ALIGN_TOP = q("AlignmentFlag", "AlignTop")
ALIGN_LEFT = q("AlignmentFlag", "AlignLeft")
ALIGN_RIGHT = q("AlignmentFlag", "AlignRight")
ALIGN_CENTER = q("AlignmentFlag", "AlignCenter")
WRAP = q("TextFlag", "TextWordWrap")
ELIDE = q("TextElideMode", "ElideRight")
NO_PEN = q("PenStyle", "NoPen")
ITEM_EDIT = q("ItemFlag", "ItemIsEditable")
ITEM_CHECK = q("ItemFlag", "ItemIsUserCheckable")
ITEM_ENABLED = q("ItemFlag", "ItemIsEnabled")
ITEM_SELECT = q("ItemFlag", "ItemIsSelectable")
YES = enum(W.QMessageBox, "StandardButton", "Yes")
NO = enum(W.QMessageBox, "StandardButton", "No")
QAction = action_class()

def deadline_label(note,day):
    if not note.due_date:return ""
    prefix="Overdue" if planning_match(note,"overdue",day) else "Due"
    return prefix+": "+note.due_date+(" · "+repeat_label(note.due_repeat["recurrence"]) if note.due_repeat else "")

class DueDateDialog(W.QDialog):
    """Native date-only picker; shortcuts capture actual local civil day."""
    def __init__(self,parent,current=None,count=1,task=None):
        super().__init__(parent)
        self.setWindowTitle("Due date" if count==1 else f"Due date for {count} notes")
        self.result_date=current
        self.task=task;self.result_rule=task.due_repeat if task else None
        self.captured_day=local_day()
        layout=W.QVBoxLayout(self)
        self.picker=W.QDateEdit()
        self.picker.setDateRange(C.QDate(1,1,1),C.QDate(9999,12,31))
        self.picker.setCalendarPopup(True)
        self.picker.setDisplayFormat("yyyy-MM-dd")
        self.picker.setDate(qt_date(task.due_repeat["anchor"] if task and task.due_repeat else current or self.captured_day))
        self.picker.setAccessibleName("Due date")
        layout.addWidget(self.picker)
        self.none=W.QCheckBox("No due date")
        self.none.toggled.connect(lambda checked:self.picker.setEnabled(not checked))
        layout.addWidget(self.none)
        row=W.QHBoxLayout()
        for label,delta in (("Today",0),("Tomorrow",1),("Next week",7-date.fromisoformat(self.captured_day).weekday())):
            button=W.QPushButton(label)
            button.clicked.connect(lambda checked=False,delta=delta:self.shortcut(delta))
            if delta:button.setEnabled(delta<=(date.max-date.fromisoformat(self.captured_day)).days)
            row.addWidget(button)
        row.addStretch();layout.addLayout(row)
        self.recurrence=None
        if task is not None and not task.completed and count==1:
            self.recurrence=RecurrenceEditor(lambda:date.fromisoformat(self.picker.date().toString("yyyy-MM-dd")),task.due_repeat["recurrence"] if task.due_repeat else None,self)
            layout.addWidget(self.recurrence)
            self.picker.dateChanged.connect(self.recurrence.update_preview)
            self.none.toggled.connect(lambda x:self.recurrence.setEnabled(not x))
            if task.due_repeat:layout.addWidget(W.QLabel("Current occurrence: "+task.due_date+" · picker edits the series anchor"))
        info=W.QLabel("A due date does not set a calendar event or reminder.");info.setWordWrap(True);layout.addWidget(info)
        buttons=W.QDialogButtonBox(enum(W.QDialogButtonBox,"StandardButton","Ok")|enum(W.QDialogButtonBox,"StandardButton","Cancel"))
        buttons.button(enum(W.QDialogButtonBox,"StandardButton","Ok")).setText("Done")
        buttons.accepted.connect(self.accept_date);buttons.rejected.connect(self.reject);layout.addWidget(buttons)
    def shortcut(self,delta):
        day=date.fromisoformat(self.captured_day)
        if delta>(date.max-day).days:return
        self.none.setChecked(False)
        self.picker.setDate(qt_date((day+timedelta(days=delta)).isoformat()))
    def accept_date(self):
        if self.none.isChecked():
            self.result_date=None
        else:
            if not self.picker.hasAcceptableInput():
                self.picker.setFocus()
                return
            self.picker.interpretText()
            self.result_date=validate_due_date(self.picker.date().toString("yyyy-MM-dd"))
        if local_day()!=self.captured_day:
            self.reject();return
        if self.recurrence is not None:
            try:
                anchor=self.result_date
                rule=self.recurrence.value() if anchor else None
                self.result_rule={"anchor":anchor,"recurrence":rule} if rule else None
                if self.result_rule:
                    if self.task.due_repeat==self.result_rule:self.result_date=self.task.due_date
                    else:self.result_date=next(slots(date.fromisoformat(anchor),rule,date.fromisoformat(anchor),1)).isoformat()
                if self.task.due_repeat and self.task.due_repeat!=self.result_rule:
                    if not confirm(self,"Change repeating deadline","Change the current series? The next completion will use the new schedule."):return
            except (ValueError,StopIteration) as exc:
                self.recurrence.preview.setText(str(exc));return
        self.accept()

def local_date(value):
    if not value:
        return ""
    return datetime.fromisoformat(value).astimezone().strftime("%d %b %Y, %H:%M")

def reminder_state(note,moment=None):
    return ("Needs review" if note.reminder_problem else ("Finished" if note.reminder_rule and note.reminder_rule["recurrence"] else "Acknowledged") if note.reminded else "Due" if note.is_due(moment) else
            "Snoozed" if note.reminder_snoozed_until else "Upcoming")

def reminder_label(note,moment=None):
    if not note.reminder:return ""
    state=reminder_state(note,moment)
    label=state+": "+local_date(note.reminder_effective)
    if note.reminder_rule:label+=" · "+alarm_label(note.reminder_rule)
    return label

def blend(base, accent, ratio):
    return G.QColor(*(round(a*(1-ratio)+b*ratio) for a,b in zip(base.getRgb()[:3], accent.getRgb()[:3])))

def note_background(palette,colors,key):
    base=palette.color(enum(G.QPalette,"ColorRole","Base"))
    if key=="neutral" or key not in colors:return base
    return blend(base,G.QColor(colors[key][1]),.14)

def link_ink(palette,selected=False):
    if selected:return palette.color(enum(G.QPalette,"ColorRole","HighlightedText"))
    base=palette.color(enum(G.QPalette,"ColorRole","Base"))
    ink=palette.color(enum(G.QPalette,"ColorRole","Link"))
    def luminance(color):
        channels=[c/255 for c in color.getRgb()[:3]]
        linear=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in channels]
        return sum(w*v for w,v in zip((.2126,.7152,.0722),linear))
    def contrast(a,b):
        x,y=sorted((luminance(a),luminance(b)))
        return (y+.05)/(x+.05)
    if contrast(ink,base)<4.5:ink=palette.color(enum(G.QPalette,"ColorRole","Text"))
    return ink

def find_format(fmt,palette,active):
    # Native selection colours for every match; a wave underline identifies
    # the current match without installing a palette or relying on colour.
    fmt.setBackground(palette.color(enum(G.QPalette,"ColorRole","Highlight")))
    fmt.setForeground(palette.color(enum(G.QPalette,"ColorRole","HighlightedText")))
    if active:
        fmt.setUnderlineStyle(enum(G.QTextCharFormat,"UnderlineStyle","WaveUnderline"))
        fmt.setUnderlineColor(palette.color(enum(G.QPalette,"ColorRole","HighlightedText")))
    return fmt

def icon_color(color):
    p = G.QPixmap(18,18)
    p.fill(q("GlobalColor","transparent"))
    painter = G.QPainter(p)
    painter.setRenderHint(enum(G.QPainter,"RenderHint","Antialiasing"))
    painter.setPen(NO_PEN)
    painter.setBrush(G.QColor(color))
    painter.drawRoundedRect(2,2,14,14,4,4)
    painter.end()
    return G.QIcon(p)

APP_ICON_PATH=Path(__file__).resolve().parent/"assets"/"mosayq-pad.png"

def app_icon():
    return G.QIcon(str(APP_ICON_PATH))

def plain_message(parent,title,message,icon=None):
    box=W.QMessageBox(parent)
    box.setWindowTitle(title)
    box.setTextFormat(q("TextFormat","PlainText"))
    box.setText(str(message))
    if icon is not None:
        box.setIcon(icon)
    box.setStandardButtons(enum(W.QMessageBox,"StandardButton","Ok"))
    return execute(box)

def encode_tags(tags):
    stream=io.StringIO()
    csv.writer(stream,lineterminator="\n").writerow(tags)
    return stream.getvalue().rstrip("\n")

def decode_tags(text):
    if not text.strip():
        return []
    return normalize_tags(next(csv.reader([text],strict=True,skipinitialspace=True)))

def confirm(parent, title, message):
    box=W.QMessageBox(parent)
    box.setWindowTitle(title)
    box.setTextFormat(q("TextFormat","PlainText"))
    box.setText(message)
    box.setIcon(enum(W.QMessageBox,"Icon","Question"))
    box.setStandardButtons(YES|NO)
    box.setDefaultButton(NO)
    return execute(box)==YES

BROWSE_MODES = {"grid": "Grid", "details": "Details", "list": "List", "large-grid": "Large Grid"}
PANE_LAYOUTS = {"side-by-side": "Side by side", "stacked": "Stacked"}
SIDEBAR_POSITIONS = {"left":"Left","right":"Right"}
STARTUP_SCREENS = {"all":"All notes","calendar":"Calendar"}
OPEN_MODES = {"edit": "Edit mode", "reader": "Reader mode"}
CHECKLIST_ORDERS = {"manual": "Manual order", "title": "Alphabetical A–Z", "status": "Unchecked first"}

def validated_choice(value,choices,default):
    return value if isinstance(value,str) and value in choices else default

def pane_proportions(value,default):
    if isinstance(value,(tuple,list)) and len(value)==2:
        try:
            sizes=[int(v) for v in value]
            if all(0<v<=1000000 for v in sizes):
                # Clamp even a valid but impractical split; toolkit minimums also apply.
                first=max(10,min(90,round(sizes[0]*100/sum(sizes))))
                return [first,100-first]
        except (ValueError,TypeError,OverflowError): pass
    return list(default)


class CardDelegate(W.QStyledItemDelegate):
    """Responsive desktop layouts; actual checklist completion is rendered as strikeout."""
    def __init__(self, parent):
        super().__init__(parent)
        self.mode = "grid"
        self.search_active=False
        self.search_group="all"
        self.colors=COLORS
        self.calendar=False
        self.reminders=False
        self.planning_day=local_day()

    def height(self, font):
        line = G.QFontMetrics(font).lineSpacing()
        return {"list": (3*line+32 if self.search_active else 2*line+20), "details": 6*line+26,
                "grid": 8*line+28, "large-grid": 12*line+28}[self.mode]

    def sizeHint(self, option, index):
        if not isinstance(index.data(ROLE),Note):return C.QSize(165,G.QFontMetrics(option.font).height()+10)
        grid_width = self.parent().gridSize().width()
        width = max(125, grid_width-4) if self.mode in ("grid","large-grid") and grid_width>0 else 165
        return C.QSize(width, self.height(option.font))

    @staticmethod
    def preview_document(note, font, color, width, limit):
        doc = G.QTextDocument()
        doc.setDocumentMargin(0)
        doc.setDefaultFont(font)
        cursor = G.QTextCursor(doc)
        normal = G.QTextCharFormat()
        normal.setForeground(color)
        done = G.QTextCharFormat(normal)
        done.setFontStrikeOut(True)
        if note.kind == "checklist":
            remaining = limit
            for i, item in enumerate(note.items):
                if remaining <= 0:
                    break
                if i:
                    cursor.insertBlock()
                line = ("☑ " if item["done"] else "☐ ") + item["text"]
                cursor.insertText(line[:remaining], done if item["done"] else normal)
                remaining -= len(line)
        else:
            cursor.insertText(note.body[:limit] or "Empty note", normal)
        if note.kind == "checklist" and not note.items:
            cursor.insertText("Empty checklist", normal)
        doc.setTextWidth(max(1, width))
        return doc

    @staticmethod
    def match_document(text,spans,font,ink,palette,width,selected=False,strike=False,strike_from=0):
        doc=G.QTextDocument();doc.setDocumentMargin(0);doc.setDefaultFont(font)
        cursor=G.QTextCursor(doc)
        normal=G.QTextCharFormat();normal.setForeground(ink);normal.setFontStrikeOut(font.strikeOut())
        marked=G.QTextCharFormat(normal)
        if selected:
            marked.setFontUnderline(True);marked.setFontWeight(G.QFont.Weight.Bold if hasattr(G.QFont,"Weight") else G.QFont.Bold)
        else:find_format(marked,palette,False)
        def insert(a,b,fmt):
            if strike and a<strike_from:
                cut=min(b,strike_from);cursor.insertText(text[a:cut],fmt);a=cut
            if a<b:
                if strike:
                    fmt=G.QTextCharFormat(fmt);fmt.setFontStrikeOut(True)
                cursor.insertText(text[a:b],fmt)
        start=0
        for a,b in matches.merge_spans((max(0,a),min(len(text),b)) for a,b in spans if a<len(text) and b>a):
            insert(start,a,normal);insert(a,b,marked);start=b
        insert(start,len(text),normal);doc.setTextWidth(max(1,width))
        return doc

    def paint(self, painter, option, index):
        n = index.data(ROLE)
        if not isinstance(n, Note):
            return super().paint(painter, option, index)
        painter.save()
        painter.setRenderHint(enum(G.QPainter,"RenderHint","Antialiasing"))
        pal = option.palette
        rect = option.rect.adjusted(4, 3, -4, -3)
        base = pal.color(enum(G.QPalette,"ColorRole","Base"))
        fg = pal.color(enum(G.QPalette,"ColorRole","Text"))
        accent = G.QColor(self.colors[n.color][1])
        selected = bool(option.state & enum(W.QStyle,"StateFlag","State_Selected"))
        focused = bool(option.state & enum(W.QStyle,"StateFlag","State_HasFocus"))
        hi = pal.color(enum(G.QPalette,"ColorRole","Highlight"))
        fill = hi if selected else blend(base,accent,.05) if n.color=="neutral" else note_background(pal,self.colors,n.color)
        if selected:
            fg = pal.color(enum(G.QPalette,"ColorRole","HighlightedText"))
        painter.setPen(G.QPen(blend(fill, fg, .23), 1))
        painter.setBrush(fill)
        painter.drawRoundedRect(C.QRectF(rect), 7, 7)
        stripe = rect.adjusted(1,1, -rect.width()+6, -1)
        painter.setPen(NO_PEN)
        painter.setBrush(accent)
        painter.drawRoundedRect(C.QRectF(stripe), 3, 3)
        inner = rect.adjusted(13,7,-10,-6)
        heading = G.QFont(option.font)
        heading.setBold(True)
        heading.setStrikeOut(n.completed)
        painter.setFont(heading)
        fm = painter.fontMetrics()
        painter.setPen(fg)
        title = ("★ " if n.pinned else "") + n.display_title.replace("\n"," ")
        summary=index.data(MATCH_ROLE) if self.search_active else None
        if summary and summary.title:
            sn=summary.title;prefix="★ " if n.pinned else ""
            text=prefix+sn.text.replace("\n"," ").replace("\r"," ")
            text=fm.elidedText(text,ELIDE,max(0,inner.width()))
            visible=len(text.rstrip("…")) if text.endswith("…") and not (prefix+sn.text).startswith(text) else len(text)
            spans=[(a+len(prefix),min(visible,b+len(prefix))) for a,b in sn.spans if a+len(prefix)<visible]
            doc=self.match_document(text,spans,heading,fg,pal,inner.width(),selected)
            painter.save();painter.setClipRect(C.QRect(inner.x(),inner.y(),inner.width(),fm.height()+2))
            painter.translate(inner.topLeft());doc.drawContents(painter);painter.restore()
        else:
            painter.drawText(C.QRect(inner.x(),inner.y(),inner.width(),fm.height()+2), ALIGN_LEFT|ALIGN_TOP,
                             fm.elidedText(title, ELIDE, max(0,inner.width())))
        painter.setFont(option.font)
        fm = painter.fontMetrics()
        y = inner.y()+fm.height()+5
        meta = (["Completed"] if n.completed else []) + ["Text" if n.kind == "text" else f"{n.progress[0]}/{n.progress[1]} checked"]
        if n.reminder and not n.reminded:
            alarm=reminder_state(n)+(" · "+alarm_label(n.reminder_rule) if n.reminder_rule else "")
            if self.reminders:
                meta.insert(0,alarm)
            else:meta.append(alarm)
        if n.due_date:meta.insert(0,deadline_label(n,self.planning_day))
        if n.important:meta.insert(0,"Important")
        if planning_match(n,"my_day",self.planning_day,getattr(self,"include_due",False)):
            meta.insert(0,"My Day"+(" · Due today" if getattr(self,"include_due",False) and n.due_date==self.planning_day else ""))
        date_and_tags = local_date(n.reminder_effective if self.reminders else n.modified)
        if n.tags and self.mode != "list":
            date_and_tags += " • " + ", ".join(n.tags)
        if self.calendar:
            if n.state=="archived":meta.append("Archived")
            meta.append(self.colors[n.color][0])
            if n.calendar_repeat is not None:meta.append(repeat_label(n.calendar_repeat))
        elif self.mode == "list":
            if self.reminders:meta.insert(1,date_and_tags)
            else:meta.append(date_and_tags)
        end_y = inner.bottom()-fm.height()+1
        if self.mode != "list":
            end_y -= fm.lineSpacing()
        excerpt=summary.excerpt(self.search_group,compact=self.mode=="list") if summary else None
        if (self.mode!="list" or excerpt) and end_y>y:
            preview_rect = C.QRect(inner.x(),y,inner.width(),max(0,end_y-y-2))
            if excerpt:
                hit=summary.first[self.search_group] if self.search_group!="all" else next(summary.first[k] for k in ("body","item","tag","title") if k in summary.first)
                item=next((i for i in n.items if i["id"]==hit.ident),None) if hit.kind=="item" else None
                label="Checklist" if excerpt.label=="Checklist items" else excerpt.label
                prefix=label+": "+(("☑ " if item["done"] else "☐ ") if item and not hit.status else "")
                text=prefix+excerpt.text.replace("\n"," ").replace("\r"," ")
                doc=self.match_document(text,[(a+len(prefix),b+len(prefix)) for a,b in excerpt.spans],option.font,fg,pal,inner.width(),selected,bool(item and item["done"]),len(label)+2)
            else:
                doc = self.preview_document(n, option.font, fg, inner.width(),
                                            {"details": 280, "grid": 450, "large-grid": 1000}[self.mode])
            # Do not display half a text line immediately above the metadata.
            doc.size()  # force layout before examining the visual line rectangles
            bottom = 0
            block = doc.begin()
            while block.isValid():
                layout = block.layout()
                top = doc.documentLayout().blockBoundingRect(block).top()
                for j in range(layout.lineCount()):
                    edge = top + layout.lineAt(j).rect().bottom()
                    if edge <= preview_rect.height():
                        bottom = max(bottom, edge)
                block = block.next()
            painter.save()
            painter.setClipRect(C.QRectF(preview_rect.x(),preview_rect.y(),preview_rect.width(),bottom))
            painter.translate(preview_rect.topLeft())
            doc.drawContents(painter, C.QRectF(0,0,preview_rect.width(),bottom))
            painter.restore()
        painter.setPen(fg if selected else blend(fg,base,.20))
        painter.drawText(C.QRect(inner.x(),end_y,inner.width(),fm.height()),
                         ALIGN_LEFT|ALIGN_TOP, fm.elidedText(" • ".join(meta), ELIDE, max(0,inner.width())))
        if self.mode != "list":
            painter.drawText(C.QRect(inner.x(),end_y+fm.lineSpacing(),inner.width(),fm.height()),
                             ALIGN_LEFT|ALIGN_TOP, fm.elidedText(date_and_tags,ELIDE,max(0,inner.width())))
        if focused:
            focus=W.QStyleOptionFocusRect()
            if option.widget:focus.initFrom(option.widget)
            focus.rect=rect
            focus.state=option.state
            focus.palette=option.palette
            focus.backgroundColor=fill
            style=option.widget.style() if option.widget else W.QApplication.style()
            style.drawPrimitive(enum(W.QStyle,"PrimitiveElement","PE_FrameFocusRect"),focus,painter,option.widget)
        painter.restore()

class NoteList(W.QListWidget):
    """Native extended selection; card columns respond to desktop width."""
    clear_requested = C.pyqtSignal()

    def __init__(self):
        super().__init__()
        self.grid_mode = True
        self.mode = "grid"

    def adjust_cards(self):
        if not self.grid_mode:
            return
        width = max(130,self.width()-28)
        target = 260 if self.mode == "large-grid" else 165
        columns = max(1,width // target)
        self.setGridSize(C.QSize(max(130,width//columns),self.itemDelegate().height(self.font())))

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.adjust_cards()

    def keyPressEvent(self, event):
        if event.key() == q("Key", "Key_Escape") and len(self.selectedItems()) > 1:
            self.clear_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

def plain_document_text(editor):
    """Extract plain Unicode without Qt's lossy NBSP/soft-line conversion."""
    return editor.document().toRawText().replace("\u2029","\n")


class MultilineInput(W.QPlainTextEdit):
    submit = C.pyqtSignal()

    def text(self):
        return plain_document_text(self)

    def setText(self,text):
        self.setPlainText(text)

    def keyPressEvent(self,event):
        if event.key() in (q("Key","Key_Return"),q("Key","Key_Enter")) and event.modifiers() & q("KeyboardModifier","ControlModifier"):
            self.submit.emit()
            event.accept()
            return
        super().keyPressEvent(event)


def literal_matches(text, term, sensitive=False):
    """Map casefolded literal matches back to original character ranges."""
    if not term:
        return []
    if sensitive:
        hay,needle,mapping=text,term,list(range(len(text)))
    else:
        pieces=[]; mapping=[]
        for i,ch in enumerate(text):
            folded=ch.casefold()
            pieces.append(folded)
            mapping.extend([i]*len(folded))
        hay,needle="".join(pieces),term.casefold()
    result=[]; start=0
    while needle:
        hit=hay.find(needle,start)
        if hit<0:
            break
        span=(mapping[hit],mapping[hit+len(needle)-1]+1)
        if not result or result[-1]!=span:
            result.append(span)
        start=hit+len(needle)
    return result


def utf16_offset(text, index):
    return len(text[:index].encode("utf-16-le"))//2


class ChecklistList(W.QListWidget):
    reordered=C.pyqtSignal()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.doItemsLayout()

    def dropEvent(self,event):
        super().dropEvent(event)
        if event.isAccepted():
            self.reordered.emit()


class ChecklistDelegate(W.QStyledItemDelegate):
    """Native checkbox and selection, multiline text with literal Find highlights."""
    def __init__(self, parent):
        super().__init__(parent)
        self.matches={}
        self.active=None
        self.global_match=None

    def document(self,option,index,width):
        text=index.data(q("ItemDataRole","DisplayRole")) or ""
        ident=index.data(ROLE)
        doc=G.QTextDocument()
        doc.setDocumentMargin(1)
        font=G.QFont(option.font)
        state=index.data(q("ItemDataRole","CheckStateRole"))
        checked=getattr(state,"value",state)==getattr(CHECKED,"value",CHECKED)
        font.setStrikeOut(checked)
        doc.setDefaultFont(font)
        doc.setPlainText(text)
        # Explicit fragment formatting survives link and search overlays in
        # both Qt bindings; the stored checklist text remains plain text.
        cursor=G.QTextCursor(doc)
        cursor.select(enum(G.QTextCursor,"SelectionType","Document"))
        strike=G.QTextCharFormat();strike.setFontStrikeOut(checked)
        cursor.mergeCharFormat(strike)
        doc.setTextWidth(max(30,width))
        for start,end,_,_ in links(text):
            cursor=G.QTextCursor(doc)
            cursor.setPosition(len(text[:start].replace("\r\n","\n").replace("\r","\n").encode("utf-16-le"))//2)
            cursor.setPosition(len(text[:end].replace("\r\n","\n").replace("\r","\n").encode("utf-16-le"))//2,enum(G.QTextCursor,"MoveMode","KeepAnchor"))
            fmt=G.QTextCharFormat();fmt.setFontUnderline(True)
            fmt.setForeground(link_ink(option.palette,bool(option.state & enum(W.QStyle,"StateFlag","State_Selected"))))
            cursor.mergeCharFormat(fmt)
        spans=list(self.matches.get(ident,[]))
        if self.global_match and self.global_match[0]==ident:spans.append(self.global_match[1:])
        for start,end in spans:
            cursor=G.QTextCursor(doc)
            cursor.setPosition(len(text[:start].replace("\r\n","\n").replace("\r","\n").encode("utf-16-le"))//2)
            cursor.setPosition(len(text[:end].replace("\r\n","\n").replace("\r","\n").encode("utf-16-le"))//2,enum(G.QTextCursor,"MoveMode","KeepAnchor"))
            fmt=G.QTextCharFormat()
            find_format(fmt,option.palette,self.active==(ident,start,end) or self.global_match==(ident,start,end))
            cursor.mergeCharFormat(fmt)
        return doc

    def sizeHint(self,option,index):
        width=max(70,self.parent().viewport().width()-38)
        doc=self.document(option,index,width)
        return C.QSize(width+30,max(25,int(doc.size().height())+8))

    def paint(self,painter,option,index):
        opt=W.QStyleOptionViewItem(option)
        self.initStyleOption(opt,index)
        sty=opt.widget.style() if opt.widget else W.QApplication.style()
        text_rect=sty.subElementRect(enum(W.QStyle,"SubElement","SE_ItemViewItemText"),opt,opt.widget)
        opt.text=""
        sty.drawControl(enum(W.QStyle,"ControlElement","CE_ItemViewItem"),opt,painter,opt.widget)
        painter.save()
        painter.setClipRect(text_rect)
        doc=self.document(option,index,text_rect.width())
        context=G.QAbstractTextDocumentLayout.PaintContext()
        context.palette=G.QPalette(option.palette)
        if option.state & enum(W.QStyle,"StateFlag","State_Selected"):
            context.palette.setColor(enum(G.QPalette,"ColorRole","Text"),option.palette.color(enum(G.QPalette,"ColorRole","HighlightedText")))
        painter.translate(text_rect.x(),text_rect.y()+2)
        doc.documentLayout().draw(painter,context)
        painter.restore()


class NoteEditor(W.QWidget):
    changed = C.pyqtSignal()
    pin_requested = C.pyqtSignal()
    archive_requested = C.pyqtSignal()
    trash_requested = C.pyqtSignal()
    duplicate_requested = C.pyqtSignal()
    reminder_requested = C.pyqtSignal()
    calendar_requested = C.pyqtSignal()
    importance_requested = C.pyqtSignal()
    my_day_requested = C.pyqtSignal()
    deadline_requested = C.pyqtSignal()
    edit_requested = C.pyqtSignal()
    done_requested = C.pyqtSignal()
    complete_requested = C.pyqtSignal()
    copy_requested = C.pyqtSignal(str)
    ui_changed = C.pyqtSignal()
    link_requested = C.pyqtSignal(str,bool)

    def __init__(self,settings,colors=None):
        super().__init__()
        self.settings=settings
        self.colors=dict(colors if colors is not None else COLORS)
        self.find_selections=[]
        self.global_hit=None
        self.search_revealed=None
        self.link_description=lambda key:"Internal note link"
        self.pressed_link=None
        self.hover_view=None;self.hover_original=None;self.hover_pos=None
        self.loading=False
        self.note=None
        self.planning_day=local_day()
        self.editing=False
        self.items=[]
        self.history=[]
        self.history_pos=0
        self.commit_reader=None
        self.find_index=-1
        self.find_wrapped=False
        self.find_hits=[]
        self.revealed=None
        root=W.QVBoxLayout(self)
        root.setContentsMargins(10,8,10,8)
        root.setSpacing(6)
        self.kind=W.QLabel()
        self.outside=W.QLabel("Outside current filter")
        self.outside.setWordWrap(True);self.outside.hide()
        f=self.kind.font(); f.setBold(True); self.kind.setFont(f)
        self.mode_label=W.QLabel()
        status=W.QHBoxLayout()
        status.addWidget(self.kind);status.addStretch();status.addWidget(self.mode_label)
        root.addLayout(status);root.addWidget(self.outside)
        tools=W.QHBoxLayout();tools.setSpacing(4)
        self.complete=CompactToolButton("Complete",maximum=154)
        self.pin=CompactToolButton("Pin",maximum=90)
        self.edit=CompactToolButton("Edit",maximum=90)
        self.done=CompactToolButton("Done",maximum=90)
        self.more=CompactToolButton("More",maximum=100)
        self.more.setPopupMode(enum(W.QToolButton,"ToolButtonPopupMode","InstantPopup"))
        self.more.setAccessibleName("More note actions")
        for b,signal in ((self.complete,self.complete_requested),(self.pin,self.pin_requested),
                         (self.edit,self.edit_requested),(self.done,self.done_requested)):
            b.clicked.connect(signal.emit);tools.addWidget(b)
        tools.addStretch();tools.addWidget(self.more)
        root.addLayout(tools)
        self.find_bar=W.QWidget()
        find=W.QHBoxLayout(self.find_bar); find.setContentsMargins(0,0,0,0)
        self.find_input=W.QLineEdit(); self.find_input.setPlaceholderText("Find in note…")
        self.find_input.setClearButtonEnabled(True)
        self.find_case=W.QCheckBox("Match case")
        self.find_count=W.QLabel("0 matches")
        prev=W.QToolButton(text="Previous"); nxt=W.QToolButton(text="Next"); close=W.QToolButton(text="Close")
        find.addWidget(self.find_input,1); find.addWidget(self.find_case)
        for b in (prev,nxt,close): find.addWidget(b)
        find.addWidget(self.find_count)
        prev.clicked.connect(lambda:self.find_next(-1)); nxt.clicked.connect(lambda:self.find_next(1))
        close.clicked.connect(self.close_find)
        self.find_input.returnPressed.connect(lambda:self.find_next(1))
        self.find_input.textChanged.connect(self.find_refresh)
        self.find_case.toggled.connect(self.find_refresh)
        self.find_bar.hide(); root.addWidget(self.find_bar)
        self.title=W.QLineEdit()
        self.title.setPlaceholderText("Title")
        f=self.title.font(); f.setPointSizeF(f.pointSizeF()+6); f.setBold(True); self.title.setFont(f)
        root.addWidget(self.title)
        attrs=W.QHBoxLayout()
        attrs.addWidget(W.QLabel("Colour")); self.color=W.QComboBox()
        self.color.setSizeAdjustPolicy(enum(W.QComboBox,"SizeAdjustPolicy","AdjustToMinimumContentsLengthWithIcon"))
        self.color.setMinimumContentsLength(9);self.color.setMaximumWidth(220)
        for key,(label,color) in self.colors.items(): self.color.addItem(icon_color(color),label,key)
        attrs.addWidget(self.color)
        self.read_color=W.QLabel();self.read_color.setTextFormat(q("TextFormat","PlainText"));self.read_color.setWordWrap(True);self.read_color.setMaximumWidth(220)
        attrs.addWidget(self.read_color); attrs.addWidget(W.QLabel("Tags"))
        self.tags=W.QLineEdit(); self.tags.setPlaceholderText("e.g. work, ideas")
        attrs.addWidget(self.tags,1); root.addLayout(attrs)
        self.stack=W.QStackedWidget()
        self.body=W.QPlainTextEdit(); self.body.setPlaceholderText("Write your note here…")
        self.stack.addWidget(self.body)
        checks=W.QWidget(); check_layout=W.QVBoxLayout(checks); check_layout.setContentsMargins(0,0,0,0)
        self.check_preferences=W.QWidget(checks);self.check_preferences.hide()
        self.item_order=W.QComboBox(self.check_preferences)
        for label,key in (("Manual order","manual"),("Alphabetical A–Z","title"),("Unchecked first","status")):
            self.item_order.addItem(label,key)
        self.item_order.setCurrentIndex(max(0,self.item_order.findData(settings.value("checklist_order","manual"))))
        self.hide_done=W.QCheckBox("Hide completed",self.check_preferences)
        self.hide_done.setChecked(str(settings.value("checklist_hide_done","false")).lower() in ("true","1"))
        self.entry=W.QWidget(); entry=W.QHBoxLayout(self.entry); entry.setContentsMargins(0,0,0,0)
        self.item_input=MultilineInput(); self.item_input.setPlaceholderText("Add checklist item… (Ctrl+Enter)")
        self.item_input.setMaximumHeight(76)
        self.add_item_button=W.QPushButton("Add")
        entry.addWidget(self.item_input,1); entry.addWidget(self.add_item_button)
        check_layout.addWidget(self.entry)
        self.checks=ChecklistList(); self.checks.setAlternatingRowColors(True)
        self.checks.setWordWrap(True)
        self.checks.setEditTriggers(enum(W.QAbstractItemView,"EditTrigger","NoEditTriggers"))
        self.checks.setItemDelegate(ChecklistDelegate(self.checks))
        self.checks.setDefaultDropAction(q("DropAction","MoveAction"))
        self.checks.setContextMenuPolicy(q("ContextMenuPolicy","CustomContextMenu"))
        self.checks.customContextMenuRequested.connect(self.check_menu)
        check_layout.addWidget(self.checks,1)
        progress=W.QHBoxLayout(); self.check_progress=W.QLabel(); progress.addWidget(self.check_progress,1)
        self.up=CompactToolButton("Up",maximum=55); self.down=CompactToolButton("Down",maximum=65); self.remove_item_button=CompactToolButton("Remove",maximum=80)
        self.clear_completed_button=W.QPushButton("Remove checked")
        for b in (self.up,self.down,self.remove_item_button): progress.addWidget(b)
        self.check_tools=W.QToolButton(text="Checklist actions")
        self.check_tools.setPopupMode(enum(W.QToolButton,"ToolButtonPopupMode","InstantPopup"))
        self.check_popup=W.QMenu(self.check_tools); self.check_tools.setMenu(self.check_popup)
        self.check_popup.aboutToShow.connect(lambda:self.populate_check_menu(self.check_popup))
        progress.addWidget(self.check_tools); check_layout.addLayout(progress)
        self.stack.addWidget(checks); root.addWidget(self.stack,1)
        planning_group=W.QWidget();planning=W.QHBoxLayout(planning_group);planning.setSpacing(4);planning.setContentsMargins(0,0,0,0)
        self.my_day_button=CompactToolButton(maximum=112)
        self.importance_button=CompactToolButton(maximum=102)
        self.deadline_button=CompactToolButton(maximum=200)
        self.my_day_button.clicked.connect(self.my_day_requested.emit)
        self.importance_button.clicked.connect(self.importance_requested.emit)
        self.deadline_button.clicked.connect(self.deadline_requested.emit)
        for b in (self.my_day_button,self.importance_button,self.deadline_button):planning.addWidget(b)
        schedule_group=W.QWidget();schedule=W.QHBoxLayout(schedule_group);schedule.setSpacing(4);schedule.setContentsMargins(0,0,0,0)
        self.reminder=CompactToolButton("Reminder…",maximum=220)
        self.reminder.clicked.connect(self.reminder_requested.emit)
        self.calendar_meta=CompactToolButton("Calendar…",maximum=220)
        self.calendar_meta.clicked.connect(self.calendar_requested.emit)
        self.calendar_meta.setAccessibleName("Calendar date")
        self.calendar_read=W.QLabel();self.calendar_read.setTextFormat(q("TextFormat","PlainText"));self.calendar_read.setWordWrap(True);self.calendar_read.hide()
        schedule.addWidget(self.reminder);schedule.addWidget(self.calendar_meta);schedule.addWidget(self.calendar_read)
        self.planning_actions=ResponsiveNoteActions(planning_group,schedule_group);root.addWidget(self.planning_actions)
        self.info=W.QLabel(); self.info.setWordWrap(True);root.addWidget(self.info)
        for signal in (self.title.textChanged,self.body.textChanged,self.tags.textChanged,self.color.currentIndexChanged,self.item_input.textChanged):
            signal.connect(self._changed)
        self.color.currentIndexChanged.connect(self.apply_note_colour)
        self.checks.itemChanged.connect(self.item_toggled)
        self.checks.currentRowChanged.connect(self.update_buttons)
        self.checks.itemDoubleClicked.connect(lambda item:self.edit_item(item.data(ROLE)))
        self.checks.reordered.connect(self.drop_reordered)
        self.add_item_button.clicked.connect(self.add_item); self.item_input.submit.connect(self.add_item)
        self.up.clicked.connect(lambda:self.move_item(-1)); self.down.clicked.connect(lambda:self.move_item(1))
        self.remove_item_button.clicked.connect(self.remove_item); self.clear_completed_button.clicked.connect(self.clear_completed)
        self.item_order.currentIndexChanged.connect(self.presentation_changed)
        self.hide_done.toggled.connect(self.presentation_changed)
        self.body.viewport().installEventFilter(self)
        self.checks.viewport().installEventFilter(self)
        self.body.setContextMenuPolicy(q("ContextMenuPolicy","CustomContextMenu"))
        self.body.customContextMenuRequested.connect(self.body_menu)
        self.body.viewport().setMouseTracking(True)
        self.checks.viewport().setMouseTracking(True)
        for bar in (self.body.verticalScrollBar(),self.body.horizontalScrollBar(),self.checks.verticalScrollBar(),self.checks.horizontalScrollBar()):
            bar.valueChanged.connect(self.queue_hover_refresh)

    def reset_link_cursor(self):
        if self.hover_view is not None and self.hover_original is not None:
            self.hover_view.setCursor(self.hover_original)
        self.hover_view=None;self.hover_original=None;self.hover_pos=None

    def apply_link_cursor(self,widget,pos):
        actionable=bool(self.note and self.note.state!="trashed" and not self.loading
                        and not W.QApplication.mouseButtons() and self.link_hit(widget,pos))
        if self.hover_view is not widget:
            self.reset_link_cursor();self.hover_view=widget
        self.hover_pos=C.QPoint(pos)
        if actionable:
            if self.hover_original is None:self.hover_original=G.QCursor(widget.cursor())
            widget.setCursor(q("CursorShape","PointingHandCursor"))
        elif self.hover_original is not None:
            widget.setCursor(self.hover_original);self.hover_original=None

    def refresh_hover_cursor(self):
        view=self.hover_view
        if view is not None and self.hover_pos is not None and view.isVisible():
            if view.rect().contains(self.hover_pos):self.apply_link_cursor(view,self.hover_pos)
            else:self.reset_link_cursor()

    def queue_hover_refresh(self,*_):
        if self.hover_view is not None:C.QTimer.singleShot(0,self.refresh_hover_cursor)

    def set_colors(self,colors,current=None):
        current=self.color.currentData() if current is None else current
        self.colors=dict(colors)
        old=self.color.blockSignals(True)
        self.color.clear()
        for key,(name,swatch) in self.colors.items():self.color.addItem(icon_color(swatch),name,key)
        if current not in self.colors and current and self.editing:
            self.color.addItem("Unavailable colour",current)
        self.color.setCurrentIndex(max(0,self.color.findData(current)))
        self.color.blockSignals(old)
        self.apply_note_colour()

    def apply_note_colour(self,*_):
        if not self.note:return
        key=self.color.currentData() if self.editing else self.note.color
        native=self.palette()
        for widget in (self.title,self.tags,self.body,self.checks,self.item_input):
            palette=G.QPalette()
            if key in self.colors and key!="neutral":
                palette=G.QPalette(native)
                for group in ("Active","Inactive","Disabled"):
                    cg=enum(G.QPalette,"ColorGroup",group)
                    base=native.color(cg,enum(G.QPalette,"ColorRole","Base"))
                    accent=G.QColor(self.colors[key][1])
                    palette.setColor(cg,enum(G.QPalette,"ColorRole","Base"),blend(base,accent,.14))
                    alternate=native.color(cg,enum(G.QPalette,"ColorRole","AlternateBase"))
                    palette.setColor(cg,enum(G.QPalette,"ColorRole","AlternateBase"),blend(alternate,accent,.14))
            widget.setPalette(palette)
        self.refresh_links()

    def body_text(self):
        """Literal plain text: preserve NBSP and soft line separators.
        QTextDocument uses U+2029 internally for block boundaries. Edited
        block boundaries use LF, while collect() retains the exact stored
        original whenever the document itself has not changed.
        """
        return plain_document_text(self.body)

    def live_links(self):
        if not self.note:return {}
        return note_links(replace(self.note,body=self.body_text(),items=self.items))

    def link_selections(self):
        result=[]
        if self.note and self.note.kind=="text":
            text=self.body_text()
            for a,b,label,key in links(text):
                sel=W.QTextEdit.ExtraSelection()
                cursor=self.body.textCursor();cursor.setPosition(utf16_offset(text,a))
                cursor.setPosition(utf16_offset(text,b),enum(G.QTextCursor,"MoveMode","KeepAnchor"))
                sel.cursor=cursor;sel.format.setFontUnderline(True)
                sel.format.setForeground(link_ink(self.body.palette()))
                result.append(sel)
        return result

    def refresh_links(self):
        # ExtraSelection formats store their colours; recreate only the format
        # on palette changes, preserving cursors, current hit and scroll.
        active=self.find_hits[self.find_index] if 0<=self.find_index<len(self.find_hits) else None
        body_hits=(hit for hit in self.find_hits if hit[0]=="body")
        for sel,hit in zip(self.find_selections,body_hits):
            sel.format=find_format(G.QTextCharFormat(),self.body.palette(),hit==active)
        global_selections=[]
        hit=self.global_hit
        if hit and hit.kind=="body":
            text=self.body_text()
            # Verify current location, not a stale span after typing.
            if text==hit.source and 0<=hit.start<hit.end<=len(text):
                sel=W.QTextEdit.ExtraSelection()
                cur=self.body.textCursor();cur.setPosition(utf16_offset(text,hit.start))
                cur.setPosition(utf16_offset(text,hit.end),enum(G.QTextCursor,"MoveMode","KeepAnchor"))
                sel.cursor=cur;sel.format=find_format(G.QTextCharFormat(),self.body.palette(),True)
                global_selections.append(sel)
        self.body.setExtraSelections(self.link_selections()+global_selections+self.find_selections)
        self.checks.viewport().update()
        self.queue_hover_refresh()

    def link_hit(self,widget,pos):
        if not self.note:return None
        if widget is self.body.viewport() and self.note.kind=="text":
            text=self.body_text()
            # QPlainTextEdit.cursorForPosition alone snaps to the nearest
            # caret, even in empty space or below the last line. Verify the
            # exact laid-out character inside the visible visual line.
            block=self.body.cursorForPosition(pos).block()
            if not block.isValid():return None
            origin=self.body.blockBoundingGeometry(block).translated(self.body.contentOffset()).topLeft()
            point=C.QPointF(pos)-origin
            layout=block.layout();offset=-1
            for i in range(layout.lineCount()):
                line=layout.lineAt(i)
                if line.naturalTextRect().contains(point):
                    rel=line.xToCursor(point.x(),enum(G.QTextLine,"CursorPosition","CursorOnCharacter"))
                    if line.textStart()<=rel<line.textStart()+line.textLength():offset=block.position()+rel
                    break
            if offset<0:return None
        elif widget is self.checks.viewport() and self.note.kind=="checklist":
            item=self.checks.itemAt(pos)
            if item is None:return None
            index=self.checks.indexFromItem(item)
            opt=W.QStyleOptionViewItem()
            opt.initFrom(self.checks);opt.rect=self.checks.visualItemRect(item)
            opt.font=self.checks.font();opt.widget=self.checks
            delegate=self.checks.itemDelegate();delegate.initStyleOption(opt,index)
            rect=self.checks.style().subElementRect(enum(W.QStyle,"SubElement","SE_ItemViewItemText"),opt,self.checks)
            if not rect.contains(pos):return None
            text=item.text().replace("\r\n","\n").replace("\r","\n")
            doc=delegate.document(opt,index,rect.width())
            offset=doc.documentLayout().hitTest(C.QPointF(pos.x()-rect.x(),pos.y()-rect.y()-2),q("HitTestAccuracy","ExactHit"))
            if offset<0:return None
        else:return None
        for a,b,label,key in links(text):
            if utf16_offset(text,a)<=offset<utf16_offset(text,b):return key,label,text[a:b]
        return None

    def eventFilter(self,obj,event):
        if obj in (self.body.viewport(),self.checks.viewport()):
            t=event.type()
            if t==enum(C.QEvent,"Type","MouseMove"):
                if event.buttons():
                    # Native selection/drag must retain its ordinary cursor.
                    self.reset_link_cursor()
                    if self.pressed_link and (event.pos()-self.pressed_link[1]).manhattanLength()>W.QApplication.startDragDistance():
                        self.pressed_link=None
                else:self.apply_link_cursor(obj,event.pos())
            elif t in (enum(C.QEvent,"Type","Leave"),enum(C.QEvent,"Type","Hide"),enum(C.QEvent,"Type","WindowDeactivate")):
                self.reset_link_cursor();self.pressed_link=None
            elif t in (enum(C.QEvent,"Type","Resize"),enum(C.QEvent,"Type","LayoutRequest")):
                self.queue_hover_refresh()
            if t==enum(C.QEvent,"Type","ToolTip"):
                hit=self.link_hit(obj,event.pos())
                if hit:
                    gesture=" · Ctrl+click to follow" if self.editing and self.note.state!="trashed" else ""
                    W.QToolTip.showText(event.globalPos(),"<span>"+html.escape(self.link_description(hit[0])+gesture)+"</span>",obj)
                    return True
            press=t==enum(C.QEvent,"Type","MouseButtonPress")
            release=t==enum(C.QEvent,"Type","MouseButtonRelease")
            if press and event.button()==q("MouseButton","LeftButton"):
                self.reset_link_cursor();self.pressed_link=None
                if self.note and self.note.state!="trashed" and (not self.editing or event.modifiers() & q("KeyboardModifier","ControlModifier")):
                    hit=self.link_hit(obj,event.pos())
                    if hit:
                        self.pressed_link=(obj,event.pos(),hit[0])
                        # Let native text selection and list selection start normally.
            if release and event.button()==q("MouseButton","LeftButton"):
                # Refresh after native mouse release, without a global override.
                self.hover_view=obj;self.hover_pos=C.QPoint(event.pos());self.queue_hover_refresh()
            if release and self.pressed_link and event.button()==q("MouseButton","LeftButton"):
                target,point,key=self.pressed_link;self.pressed_link=None
                hit=self.link_hit(obj,event.pos())
                if obj is target and hit and hit[0]==key and (event.pos()-point).manhattanLength()<=W.QApplication.startDragDistance():
                    # Release the native mouse gesture first, then navigate.
                    ident=self.note.id if self.note else None
                    C.QTimer.singleShot(0,lambda k=key,i=ident:self.link_requested.emit(k,False)
                                        if self.note and self.note.id==i else None)
        return super().eventFilter(obj,event)

    def add_link_actions(self,menu,hit):
        if not hit:return
        key,label,literal=hit
        menu.addSeparator()
        if self.note and self.note.state!="trashed":
            a=menu.addAction("Follow note link");a.triggered.connect(lambda:self.link_requested.emit(key,False))
            a=menu.addAction("Resolve / rebind link…");a.triggered.connect(lambda:self.link_requested.emit(key,True))
        a=menu.addAction("Copy literal link");a.triggered.connect(lambda:W.QApplication.clipboard().setText(literal))

    def body_menu(self,pos):
        menu=self.body.createStandardContextMenu()
        self.add_link_actions(menu,self.link_hit(self.body.viewport(),pos))
        (getattr(menu,"exec",None) or menu.exec_)(self.body.viewport().mapToGlobal(pos))

    def preview_title(self):
        if self.note and self.editing:
            derived=effective_title("",self.body_text(),self.items,self.note.kind)
            self.title.setPlaceholderText(derived or "Title (automatic)")
            self.title.setToolTip("Leave blank to use the first nonblank line automatically.")
            self.title.setAccessibleDescription("Optional explicit title; blank uses the first nonblank line automatically.")

    def _changed(self,*args):
        if not self.loading and self.editing:
            self.clear_search_hit()
            self.preview_title()
            self.add_item_button.setEnabled(bool(self.item_input.text().strip()))
            self.changed.emit()
            self.ui_changed.emit()
            if self.find_bar.isVisible():
                self.find_refresh()
            else:self.refresh_links()

    def set_note(self,note,editing=False):
        self.reset_link_cursor();self.pressed_link=None
        self.loading=True
        self.global_hit=None;self.search_revealed=None;self.checks.itemDelegate().global_match=None
        self.note=note
        self.editing=editing
        self.items=deepcopy(note.items)
        self.history=[]; self.history_pos=0
        self.title.setText((note.title if note.title.strip() else "") if editing else note.display_title); self.original_title_display=self.title.text()
        if self.color.findData(note.color)<0:self.color.addItem("Unavailable colour",note.color)
        self.color.setCurrentIndex(self.color.findData(note.color))
        self.tags.setText(encode_tags(note.tags))
        self.tag_original_text=self.tags.text()
        self.body.setPlainText(note.body); self.original_body_display=self.body_text()
        self.item_input.clear()
        self.close_find()
        self.stack.setCurrentIndex(1 if note.kind=="checklist" else 0)
        self.outside.hide()
        self.update_meta(note)
        self.render_items()
        self.loading=False
        self.refresh_links()
        for view in (self.body.viewport(),self.checks.viewport()):
            if view.isVisible() and view.underMouse():
                point=view.mapFromGlobal(G.QCursor.pos())
                if view.rect().contains(point):self.apply_link_cursor(view,point)

    def update_meta(self,note,update_original=False):
        self.note=note
        if update_original:
            self.tag_original_text=self.tags.text()
            self.original_body_display=self.body_text()
            self.original_title_display=self.title.text()
        locked=note.state=="trashed"
        editable=self.editing and not locked
        if editable:self.preview_title()
        else:
            if self.title.text()!=note.display_title:self.title.setText(note.display_title)
            self.title.setToolTip("")
            self.title.setAccessibleDescription("Note title")
        self.kind.setText(("Checklist" if note.kind=="checklist" else "Text note")+
                          (" · Archived" if note.state=="archived" else " · Trash" if locked else ""))
        self.mode_label.setText(("Editing" if editable else "Reading")+(" · Completed" if note.completed else ""))
        f=self.title.font(); f.setStrikeOut(note.completed and not editable); self.title.setFont(f)
        self.complete.setText("Mark Incomplete" if note.completed else ("Complete & repeat" if note.state=="active" else "Complete & stop") if note.due_repeat else "Complete")
        self.complete.setVisible(not locked)
        self.edit.setVisible(not locked and not editable)
        self.done.setVisible(editable)
        self.pin.setText("Unpin" if note.pinned else "Pin")
        self.pin.setVisible(not locked and note.state=="active")
        self.more.show()
        self.reminder.setVisible(not locked or bool(note.reminder))
        self.title.setReadOnly(not editable); self.body.setReadOnly(not editable); self.tags.setReadOnly(not editable)
        self.color.setEnabled(editable); self.color.setVisible(editable)
        self.read_color.setVisible(not editable)
        self.read_color.setText(self.colors.get(note.color,("Unavailable colour",""))[0])
        self.read_color.setToolTip("<span>"+html.escape("Note colour: "+self.colors.get(note.color,("Unavailable colour",""))[0])+"</span>")
        self.entry.setVisible(editable)
        self.reminder.setEnabled(note.state=="active")
        self.reminder.setText(reminder_label(note) or "Reminder…")
        self.reminder.setToolTip((reminder_label(note) or "Set reminder") + ("\nSeries anchor: "+note.reminder_rule["anchor"]+" · "+note.reminder_rule["zone"] if note.reminder_rule else ""))
        if locked:self.reset_link_cursor()
        dated=bool(note.calendar_date)
        label="Calendar: "+date_text(note.calendar_date) if dated else ""
        if dated and note.calendar_repeat is not None:label+=" · "+repeat_label(note.calendar_repeat)
        self.calendar_meta.setText(label or "Calendar…");self.calendar_meta.setToolTip(label or "Set calendar date")
        self.calendar_meta.setVisible(not locked)
        self.calendar_read.setText(label);self.calendar_read.setVisible(dated and locked)
        self.info.setText("Edited "+local_date(note.modified))
        self.update_planning_display()
        self.apply_note_colour()
        self.planning_actions.reflow()
        self.update_buttons()

    def update_planning_display(self):
        if not self.note:return
        n=self.note;locked=n.state=="trashed"
        label="Important" if n.important else "Mark important"
        self.importance_button.setText(("★ " if n.important else "☆ ")+"Important")
        self.importance_button.setAccessibleName("Remove importance" if n.important and not locked else label)
        self.importance_button.setToolTip("Remove importance" if n.important and not locked else label)
        self.importance_button.setEnabled(not locked)
        self.importance_button.setVisible(not locked or n.important)
        label=deadline_label(n,self.planning_day)
        self.deadline_button.setText(label or "Set due date…")
        self.deadline_button.setAccessibleName(label or "Set due date")
        self.deadline_button.setToolTip(label or "Set due date")
        self.deadline_button.setEnabled(not locked)
        self.deadline_button.setVisible(not locked or bool(n.due_date))
        eligible=n.state=="active" and not n.completed
        member=planning_match(n,"my_day",self.planning_day)
        action="Remove from My Day" if member else "Add to My Day"
        if eligible and getattr(self,"include_due",False) and n.due_date==self.planning_day:
            action="Remove manual My Day (due today remains)" if member else "Add manually to My Day (due today)"
        self.my_day_button.setText("✓ My Day" if member else "My Day")
        self.my_day_button.setAccessibleName(action)
        self.my_day_button.setToolTip(action)
        self.my_day_button.setEnabled(eligible)
        self.my_day_button.setVisible(eligible)
        self.planning_actions.reflow()

    def visible_items(self):
        result=list(self.items)
        mode=self.item_order.currentData()
        if mode=="title":
            result.sort(key=lambda i:i["text"].casefold())
        elif mode=="status":
            result.sort(key=lambda i:i["done"])
        if self.hide_done.isChecked():
            result=[i for i in result if not i["done"] or i["id"] in (self.revealed,self.search_revealed)]
        return result

    def current_item_id(self):
        item=self.checks.currentItem()
        return item.data(ROLE) if item else None

    def presentation_changed(self,*args):
        if self.loading:
            return
        self.settings.setValue("checklist_order",self.item_order.currentData())
        self.settings.setValue("checklist_hide_done",self.hide_done.isChecked())
        self.render_items(self.current_item_id())

    def render_items(self,focus=None):
        was=self.loading; self.loading=True
        self.checks.blockSignals(True)
        self.checks.clear()
        locked=not self.note or self.note.state=="trashed"
        manual=self.editing and self.item_order.currentData()=="manual" and not self.hide_done.isChecked() and not locked
        self.checks.setDragDropMode(enum(W.QAbstractItemView,"DragDropMode","InternalMove" if manual else "NoDragDrop"))
        for val in self.visible_items():
            item=W.QListWidgetItem(val["text"])
            item.setData(ROLE,val["id"])
            flags=ITEM_SELECT|ITEM_ENABLED
            if not locked:
                flags|=ITEM_CHECK
            if manual:
                flags|=q("ItemFlag","ItemIsDragEnabled")
            item.setFlags(flags)
            item.setCheckState(CHECKED if val["done"] else UNCHECKED)
            item.setToolTip("<pre>"+html.escape(val["text"][:2000])+"</pre>")
            self.checks.addItem(item)
            if val["id"]==focus:
                self.checks.setCurrentItem(item)
        self.checks.blockSignals(False); self.loading=was
        self.update_buttons()
        self.checks.doItemsLayout()
        self.checks.viewport().update()

    def update_buttons(self,*args):
        n=len(self.items)
        row=self.checks.currentRow()
        editable=bool(self.note and self.editing and self.note.state!="trashed")
        manual=editable and self.item_order.currentData()=="manual" and not self.hide_done.isChecked()
        done=sum(i["done"] for i in self.items)
        hidden=n-self.checks.count()
        self.check_progress.setText(f"{done} of {n} completed"+(f" · {hidden} hidden" if hidden else ""))
        for b in (self.up,self.down,self.remove_item_button): b.setVisible(editable)
        self.up.setEnabled(manual and row>0); self.down.setEnabled(manual and 0<=row<n-1)
        self.remove_item_button.setEnabled(editable and row>=0)
        self.clear_completed_button.setEnabled(editable and done>0)
        self.check_tools.setVisible(bool(self.note and self.note.kind=="checklist"))
        self.add_item_button.setEnabled(editable and bool(self.item_input.text().strip()))
        self.ui_changed.emit()

    def populate_check_menu(self,menu):
        menu.clear()
        if not self.note:
            return
        order=menu.addMenu("Order")
        from .presentation import fill_choice_menu
        fill_choice_menu(order,self.item_order)
        hide=menu.addAction("Hide completed items");hide.setCheckable(True);hide.setChecked(self.hide_done.isChecked())
        hide.triggered.connect(self.hide_done.setChecked)
        if self.note.state=="trashed":return
        menu.addSeparator()
        def add(label,callback,enabled=True):
            if enabled:
                a=menu.addAction(label); a.triggered.connect(lambda checked=False:callback())
        add("Check all",lambda:self.check_all(True),any(not i["done"] for i in self.items))
        add("Uncheck all",lambda:self.check_all(False),any(i["done"] for i in self.items))
        ident=self.current_item_id()
        add("Edit item…",lambda:self.edit_item(ident),self.editing and bool(ident))
        add("Remove checked…",self.clear_completed,self.editing and any(i["done"] for i in self.items))
        add("Create text note from item…",lambda:self.copy_requested.emit(ident),bool(ident))
        add("Undo checklist change",self.undo,self.history_pos>0)
        add("Redo checklist change",self.redo,self.history_pos<len(self.history))

    def check_menu(self,pos):
        item=self.checks.itemAt(pos)
        if item: self.checks.setCurrentItem(item)
        menu=W.QMenu(self); self.populate_check_menu(menu)
        self.add_link_actions(menu,self.link_hit(self.checks.viewport(),pos))
        if menu.actions(): execute_menu= getattr(menu,"exec",None) or menu.exec_; execute_menu(self.checks.viewport().mapToGlobal(pos))

    def apply_items(self,items,focus=None,history=True):
        if not self.note or self.note.state=="trashed" or items==self.items:
            return False
        before=deepcopy(self.items); after=deepcopy(items)
        if not self.editing:
            if self.commit_reader is None or not self.commit_reader(after):
                self.render_items(focus)
                return False
        self.items=after
        self.clear_search_hit()
        if history:
            self.history=self.history[:self.history_pos]
            self.history.append((before,deepcopy(after)))
            self.history=self.history[-100:]
            self.history_pos=len(self.history)
        self.render_items(focus)
        self._changed()
        if self.find_bar.isVisible(): self.find_refresh()
        return True

    def undo(self):
        if self.history_pos and self.apply_items(self.history[self.history_pos-1][0],history=False):
            self.history_pos-=1; self.update_buttons()

    def redo(self):
        if self.history_pos<len(self.history) and self.apply_items(self.history[self.history_pos][1],history=False):
            self.history_pos+=1; self.update_buttons()

    def item_toggled(self,item):
        if self.loading or not self.note or self.note.state=="trashed":
            return
        ident=item.data(ROLE); done=item.checkState()==CHECKED
        self.apply_items([dict(i,done=done) if i["id"]==ident else i for i in self.items],ident)

    def add_item(self):
        text=self.item_input.text()
        if not self.editing or not text.strip(): return
        item=new_item(text)
        self.loading=True; self.item_input.clear(); self.loading=False
        self.apply_items(self.items+[item],item["id"])

    def edit_item(self,ident):
        if not self.editing: return
        item=next((i for i in self.items if i["id"]==ident),None)
        if not item: return
        # The native static getMultiLineText helper returns toPlainText(),
        # which silently changes NBSP and soft line separators on OK. Keep
        # the same native dialog and read its actual plain document.
        dialog=W.QInputDialog(self)
        dialog.setWindowTitle("Edit checklist item")
        dialog.setLabelText("Item text")
        dialog.setOption(enum(W.QInputDialog,"InputDialogOption","UsePlainTextEditForTextInput"),True)
        dialog.setTextValue(item["text"])
        field=dialog.findChild(W.QPlainTextEdit)
        if field is None:
            dialog.deleteLater()
            return
        original=plain_document_text(field)
        accepted=execute(dialog)
        text=plain_document_text(field)
        dialog.deleteLater()
        if accepted and text.strip() and text!=original:
            self.apply_items([dict(i,text=text) if i["id"]==ident else i for i in self.items],ident)

    def move_item(self,delta):
        if not self.editing or self.item_order.currentData()!="manual" or self.hide_done.isChecked(): return
        row=self.checks.currentRow()
        if 0<=row<len(self.items) and 0<=row+delta<len(self.items):
            items=list(self.items); ident=items[row]["id"]; items.insert(row+delta,items.pop(row))
            self.apply_items(items,ident)

    def drop_reordered(self):
        if not self.editing or self.item_order.currentData()!="manual" or self.hide_done.isChecked():
            self.render_items(); return
        ids=[self.checks.item(i).data(ROLE) for i in range(self.checks.count())]
        by_id={i["id"]:i for i in self.items}
        if len(ids)==len(by_id) and set(ids)==set(by_id): self.apply_items([by_id[i] for i in ids],self.current_item_id())
        else: self.render_items()

    def remove_item(self):
        if self.editing and self.current_item_id():
            ident=self.current_item_id()
            self.apply_items([i for i in self.items if i["id"]!=ident])

    def check_all(self,done):
        self.apply_items([dict(i,done=done) for i in self.items],self.current_item_id())

    def clear_completed(self):
        n=sum(i["done"] for i in self.items)
        if self.editing and n and confirm(self,"Remove checked items",f"Remove {n} checked item(s)? You can undo this change."):
            self.apply_items([i for i in self.items if not i["done"]])

    def collect(self,recovery=False):
        try:
            tags=self.note.tags if self.tags.text()==self.tag_original_text else decode_tags(self.tags.text())
        except (ValueError,csv.Error):
            if not recovery: raise
            tags=self.note.tags
        body=self.note.body if self.body_text()==self.original_body_display else self.body_text()
        title=self.note.title if self.title.text()==self.original_title_display else self.title.text()
        return replace(self.note,title=title,body=body,color=self.color.currentData(),
                       tags=tags,items=deepcopy(self.items))

    def clear_search_hit(self):
        if not self.global_hit and self.search_revealed is None:return
        old=self.search_revealed;hit=self.global_hit
        self.global_hit=None;self.search_revealed=None
        self.checks.itemDelegate().global_match=None
        if hit and hit.kind=="title" and not self.find_bar.isVisible():self.title.deselect()
        if hit and hit.kind=="tag":self.tags.deselect()
        if old is not None and self.note:self.render_items(self.current_item_id())
        self.refresh_links()

    def reveal_search_hit(self,hit):
        if not self.note:return False
        # Derive from live editor rather than assuming the saved result still
        # matches. Body line-end normalization is handled by the caller.
        self.clear_search_hit()
        if hit.kind=="body":
            text=self.body_text()
            if text!=hit.source:return False
            cur=self.body.textCursor();cur.setPosition(utf16_offset(text,hit.start))
            self.body.setTextCursor(cur);self.body.ensureCursorVisible()
        elif hit.kind=="item":
            item=next((i for i in self.items if i["id"]==hit.ident),None)
            if not item or (not hit.status and item["text"]!=hit.source):return False
            self.search_revealed=hit.ident
            if not hit.status:self.checks.itemDelegate().global_match=(hit.ident,hit.start,hit.end)
            self.render_items(hit.ident)
            if self.checks.currentItem():self.checks.scrollToItem(self.checks.currentItem())
        elif hit.kind=="title":
            text=self.title.text()
            if text.strip()!=hit.source:return False
            offset=len(text)-len(text.lstrip())
            self.title.setSelection(utf16_offset(text,offset+hit.start),utf16_offset(text,offset+hit.end)-utf16_offset(text,offset+hit.start))
        elif hit.kind=="tag":
            # The tags field is CSV-encoded; match the actual displayed tag,
            # not an offset into a differently encoded aggregate.
            text=self.tags.text()
            try:
                tags=decode_tags(text);i=int(hit.ident)
                if 0<=i<len(tags) and tags[i]==hit.source:
                    parts=[encode_tags([t]) for t in tags]
                    if ",".join(parts)==text:
                        a=sum(len(t)+1 for t in parts[:i]); encoded=parts[i]
                        quoted=encoded.startswith('"')
                        lead=1 if quoted else 0
                        a+=lead+len(hit.source[:hit.start].replace('"','""') if quoted else hit.source[:hit.start])
                        b=a+len(hit.source[hit.start:hit.end].replace('"','""') if quoted else hit.source[hit.start:hit.end])
                        self.tags.setSelection(utf16_offset(text,a),utf16_offset(text,b)-utf16_offset(text,a))
                    else:self.tags.selectAll()
                else:return False
            except (ValueError,TypeError,csv.Error):return False
        self.global_hit=hit;self.refresh_links();return True

    def open_find(self):
        self.find_bar.show(); self.find_input.setFocus(); self.find_input.selectAll(); self.find_refresh()

    def close_find(self):
        focused=W.QApplication.focusWidget()
        restore=bool(focused and self.find_bar.isAncestorOf(focused) and not self.loading)
        self.find_bar.hide(); self.find_hits=[]; self.find_index=-1
        self.find_selections=[]
        self.refresh_links()
        self.title.deselect()
        self.checks.itemDelegate().matches={}; self.checks.itemDelegate().active=None
        if self.revealed is not None:
            self.revealed=None
            if self.note: self.render_items()
        self.checks.viewport().update()
        if restore and self.note:
            (self.checks if self.note.kind=="checklist" else self.body).setFocus()
        self.ui_changed.emit()

    def find_refresh(self,*args):
        if not self.note or not self.find_bar.isVisible(): return
        term=self.find_input.text(); case=self.find_case.isChecked()
        hits=[("title",None,a,b) for a,b in literal_matches(self.title.text(),term,case)]
        if self.note.kind=="text":
            hits.extend(("body",None,a,b) for a,b in literal_matches(self.body_text(),term,case))
        else:
            for item in self.items:
                hits.extend(("item",item["id"],a,b) for a,b in literal_matches(item["text"],term,case))
        self.find_hits=hits; self.find_index=0 if hits else -1
        self.find_wrapped=False
        self.show_find_hit()

    def find_next(self,delta):
        if self.find_hits:
            next_index=self.find_index+delta
            self.find_wrapped=not 0<=next_index<len(self.find_hits)
            self.find_index=next_index%len(self.find_hits); self.show_find_hit()

    def show_find_hit(self):
        hits=self.find_hits; index=self.find_index
        self.find_count.setText((f"{index+1} of {len(hits)}"+(" · wrapped" if self.find_wrapped else "")) if hits else "0 matches")
        active=hits[index] if hits else None
        selections=[]; matches={}
        self.title.deselect()
        for kind,ident,a,b in hits:
            if kind=="body":
                sel=W.QTextEdit.ExtraSelection()
                cursor=self.body.textCursor(); text=self.body_text()
                cursor.setPosition(utf16_offset(text,a)); cursor.setPosition(utf16_offset(text,b),enum(G.QTextCursor,"MoveMode","KeepAnchor"))
                sel.cursor=cursor; sel.format=find_format(G.QTextCharFormat(),self.body.palette(),active==(kind,ident,a,b))
                selections.append(sel)
            elif kind=="item": matches.setdefault(ident,[]).append((a,b))
        self.find_selections=selections
        self.refresh_links()
        delegate=self.checks.itemDelegate(); delegate.matches=matches; delegate.active=None
        revealed=active[1] if active and active[0]=="item" else None
        if revealed!=self.revealed:
            self.revealed=revealed; self.render_items(revealed)
        if active:
            kind,ident,a,b=active
            if kind=="title":
                self.title.setSelection(utf16_offset(self.title.text(),a),utf16_offset(self.title.text(),b)-utf16_offset(self.title.text(),a))
            elif kind=="body":
                cursor=self.body.textCursor(); cursor.setPosition(utf16_offset(self.body_text(),a)); self.body.setTextCursor(cursor); self.body.ensureCursorVisible()
            else:
                delegate.active=(ident,a,b)
                for i in range(self.checks.count()):
                    item=self.checks.item(i)
                    if item.data(ROLE)==ident: self.checks.setCurrentItem(item); self.checks.scrollToItem(item); break
        self.checks.viewport().update()
        self.ui_changed.emit()

class SnoozeDialog(W.QDialog):
    def __init__(self,parent,source):
        super().__init__(parent);self.setWindowTitle("Snooze reminder")
        self.source=source;self.minutes=None;self.value=None
        self.zone_name=bytes(C.QTimeZone.systemTimeZoneId()).decode("utf-8")
        root=W.QFormLayout(self);self.choice=W.QComboBox()
        for m in SNOOZE_MINUTES:self.choice.addItem(f"{m} minutes" if m<60 else f"{m//60} hour"+("s" if m>60 else ""),m)
        self.choice.addItem("Custom date and time",None);root.addRow("Snooze for",self.choice)
        self.date=W.QDateTimeEdit();self.date.setTimeSpec(q("TimeSpec","UTC"));initial=datetime.now().replace(second=0,microsecond=0)+timedelta(hours=1);self.date.setDateTime(C.QDateTime(C.QDate(initial.year,initial.month,initial.day),C.QTime(initial.hour,initial.minute),q("TimeSpec","UTC")));self.date.setCalendarPopup(True);self.date.setDisplayFormat("ddd, dd MMM yyyy HH:mm");root.addRow("Until (local time)",self.date)
        self.message=W.QLabel();self.message.setWordWrap(True);root.addRow(self.message)
        self.choice.currentIndexChanged.connect(lambda _:self.date.setEnabled(self.choice.currentData() is None));self.date.setEnabled(False)
        buttons=W.QDialogButtonBox(enum(W.QDialogButtonBox,"StandardButton","Ok")|enum(W.QDialogButtonBox,"StandardButton","Cancel"))
        buttons.accepted.connect(self.done_snooze);buttons.rejected.connect(self.reject);root.addRow(buttons)
    def done_snooze(self):
        self.minutes=self.choice.currentData()
        if self.minutes is None:
            try:
                wall=self.date.dateTime().toPyDateTime().replace(tzinfo=None)
                instant_value=resolve_wall(wall,zone(self.zone_name))
                if instant_value<=max(instant(now()),instant(self.source.reminder)):raise ValueError("Choose a future time")
                self.value=stamp(instant_value)
            except (ValueError,OverflowError) as e:self.message.setText(str(e));return
        self.accept()

class ReminderDialog(W.QDialog):
    """Wall clock selection, explicit actions and no automatic acknowledgement."""
    def __init__(self,parent,note):
        super().__init__(parent)
        self.setWindowTitle("Reminder")
        self.note=note;self.clear_requested=False;self.action="schedule"
        self.minutes=None;self.result=None;self.rule_value=None;self.explicit_reschedule=False
        self.zone_name=(note.reminder_rule["zone"] if note.reminder_rule else
                        bytes(C.QTimeZone.systemTimeZoneId()).decode("utf-8"))
        root=W.QVBoxLayout(self)
        quick=W.QHBoxLayout()
        for minutes in (15,30):
            b=W.QPushButton(f"In {minutes} minutes")
            b.clicked.connect(lambda checked=False,m=minutes:self.quick(m));quick.addWidget(b)
        today_button=W.QPushButton("Today")
        today_button.clicked.connect(self.choose_today);quick.addWidget(today_button)
        root.addLayout(quick)
        form=W.QFormLayout()
        self.date=W.QDateTimeEdit();self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("ddd, dd MMM yyyy  HH:mm")
        self.date.setTimeSpec(q("TimeSpec","UTC"))
        self.date.setDateRange(C.QDate(1,1,1),C.QDate(9999,12,31))
        if note.reminder_rule:initial=datetime.fromisoformat(note.reminder_rule["anchor"])
        elif note.reminder:initial=datetime.fromisoformat(note.reminder).astimezone().replace(tzinfo=None)
        else:initial=datetime.now().replace(second=0,microsecond=0)
        self.set_wall(initial)
        form.addRow("Local date and time",self.date)
        self.kind=W.QComboBox();self.kind.addItem("Timed","timed");self.kind.addItem("All-day","all-day")
        self.kind.setCurrentIndex(self.kind.findData(note.reminder_rule["kind"] if note.reminder_rule else "timed"))
        form.addRow("Type",self.kind)
        self.zone_label=W.QLabel(self.zone_name or "Unavailable");form.addRow("Time zone",self.zone_label)
        if note.reminder_problem:
            local_zone=W.QPushButton("Use system time zone");local_zone.clicked.connect(self.use_system_zone);form.addRow(local_zone)
        root.addLayout(form)
        self.recurrence=RecurrenceEditor(lambda:self.date.dateTime().toPyDateTime().date(),note.reminder_rule["recurrence"] if note.reminder_rule else None,self)
        self.repeat=self.recurrence.preset;root.addWidget(self.recurrence)
        self.message=W.QLabel();self.message.setWordWrap(True);root.addWidget(self.message)
        self.date.dateTimeChanged.connect(self.recurrence.update_preview);self.recurrence.changed.connect(self.preview)
        self.kind.currentIndexChanged.connect(self.kind_changed);self.kind_changed()

        self.initial_controls=self.controls()
        self.preview()
        if note.reminder and not note.reminder_problem and not note.reminded and instant(note.reminder)<=instant(now()):
            row=W.QHBoxLayout();ack=W.QPushButton("Acknowledge");ack.clicked.connect(lambda:self.finish_action("ack"))
            row.addWidget(ack)
            snooze=W.QPushButton("Snooze…");snooze.clicked.connect(self.snooze_dialog)
            row.addWidget(snooze);root.addLayout(row)
        if note.reminder_rule and note.reminder_rule["recurrence"] and not note.reminded and not note.reminder_problem:
            skip=W.QPushButton("Skip this occurrence…");skip.clicked.connect(self.skip_current);root.addWidget(skip)
        label=W.QLabel("Reminders are delivered only while Mosayq Pad is running.");label.setWordWrap(True);root.addWidget(label)
        buttons=W.QDialogButtonBox(enum(W.QDialogButtonBox,"StandardButton","Ok")|enum(W.QDialogButtonBox,"StandardButton","Cancel"))
        buttons.button(enum(W.QDialogButtonBox,"StandardButton","Ok")).setText("Done")
        buttons.accepted.connect(self.done_schedule);buttons.rejected.connect(self.reject)
        if note.reminder:
            reschedule=buttons.addButton("Reschedule",enum(W.QDialogButtonBox,"ButtonRole","ActionRole"))
            reschedule.clicked.connect(self.reschedule)
        clear=buttons.addButton("Clear reminder",enum(W.QDialogButtonBox,"ButtonRole","ResetRole"))
        clear.clicked.connect(self.clear);root.addWidget(buttons)

    def set_wall(self,wall):
        self.date.setDateTime(C.QDateTime(C.QDate(wall.year,wall.month,wall.day),C.QTime(wall.hour,wall.minute),q("TimeSpec","UTC")))

    def use_system_zone(self):
        self.zone_name=bytes(C.QTimeZone.systemTimeZoneId()).decode("utf-8")
        self.zone_label.setText(self.zone_name or "Unavailable");self.explicit_reschedule=True;self.preview()

    def choose_today(self):
        self.kind.setCurrentIndex(self.kind.findData("timed"))
        try:day=datetime.now(zone(self.zone_name)).date()
        except ValueError:day=datetime.now().date()
        self.date.setDate(C.QDate(day.year,day.month,day.day))
        self.date.setFocus()
        self.explicit_reschedule=True
        self.preview()

    def kind_changed(self,*args):
        self.date.setDisplayFormat("ddd, dd MMM yyyy" if self.kind.currentData()=="all-day" else "ddd, dd MMM yyyy HH:mm")
        self.preview()

    def controls(self):
        wall=self.date.dateTime().toPyDateTime().replace(tzinfo=None,second=0,microsecond=0)
        return (wall.date() if self.kind.currentData()=="all-day" else wall,self.recurrence.control_signature(),self.zone_name,self.kind.currentData())

    def exception_edit(self):
        prior=self.note.reminder_rule
        if self.explicit_reschedule or not prior or not prior["recurrence"] or self.note.reminder_problem:return None
        wall=self.date.dateTime().toPyDateTime().replace(tzinfo=None,second=0,microsecond=0)
        kind=self.kind.currentData()
        anchor=wall.date().isoformat() if kind=="all-day" else wall.isoformat(timespec="minutes")
        if (kind,anchor,self.zone_name)!=(prior["kind"],prior["anchor"],prior["zone"]):return None
        rule=self.recurrence.value(allow_exhausted=True)
        if rule is None:return None
        if {**rule,"excluded":[]}!={**prior["recurrence"],"excluded":[]}:return None
        return {**prior,"recurrence":rule}

    def candidate(self):
        wall=self.date.dateTime().toPyDateTime().replace(tzinfo=None,second=0,microsecond=0)
        tz=zone(self.zone_name);r=self.recurrence.value()
        kind=self.kind.currentData()
        if r is None and kind=="timed":return stamp(resolve_wall(wall,tz)),None
        rule={"kind":kind,"anchor":wall.date().isoformat() if kind=="all-day" else wall.isoformat(timespec="minutes"),"zone":self.zone_name,"recurrence":r,"slot":None}
        pair=first_alarm_pair(rule)
        if not pair:raise ValueError("No eligible occurrence")
        rule["slot"]=pair[0].isoformat()
        return stamp(pair[1]),rule

    def snooze_dialog(self):
        d=SnoozeDialog(self,self.note)
        if execute(d):self.result=d.value;self.finish_action("snooze",d.minutes)

    def skip_current(self):
        try:d=nominal_slot(self.note.reminder_rule,self.note.reminder)
        except ValueError:return
        if d and confirm(self,"Skip reminder",f"Skip the occurrence on {d.isoformat()}? The note and calendar are unchanged."):
            self.finish_action("skip")

    def preview(self,*args):
        if self.note.reminder and getattr(self,"initial_controls",None)==self.controls() and not self.explicit_reschedule:
            text=("Series anchor: "+self.note.reminder_rule["anchor"]+" · " if self.note.reminder_rule else "")+"Current nominal: "+local_date(self.note.reminder)
            if self.note.reminder_snoozed_until:text+=" · Snoozed until "+local_date(self.note.reminder_snoozed_until)
            if self.note.reminder_problem:text+=" · "+self.note.reminder_problem+"; change schedule or clear."
            elif self.note.reminded:text+=" · Finished" if self.note.reminder_rule and self.note.reminder_rule["recurrence"] else " · Acknowledged"
            self.message.setText(text);return
        try:
            exception=self.exception_edit()
            if exception is not None:
                text="Excluded dates changed; the current schedule is preserved. If the pending slot is excluded, it advances without replaying past dates."
                if self.note.reminded:text+=" This series remains finished until explicitly rescheduled."
                self.message.setText(text);return
            value,rule=self.candidate()
            local=instant(value).astimezone(zone(self.zone_name)).strftime("%d %b %Y, %H:%M")
            text="First occurrence: "+local
            if instant(value)<=instant(now()):text+=" · Immediately due"
            if rule and rule["recurrence"]:
                later=[];threshold=instant(value)
                for _ in range(4):
                    pair=next_alarm_pair(rule,threshold)
                    if not pair:break
                    threshold=pair[1];later.append(threshold.astimezone(zone(self.zone_name)).strftime("%d %b %Y, %H:%M"))
                if later:text+="\nNext: "+", ".join(later)
            self.message.setText(text)
        except Exception as exc:self.message.setText(str(exc))

    def reschedule(self):
        self.explicit_reschedule=True;self.done_schedule()

    def done_schedule(self):
        if self.note.reminder and self.controls()==self.initial_controls and not self.explicit_reschedule:
            self.action="unchanged";self.result=self.note.reminder;self.rule_value=self.note.reminder_rule;self.accept();return
        try:
            exception=self.exception_edit()
            if exception is not None:
                self.action="exceptions";self.rule_value=exception;self.result=self.note.reminder;self.accept();return
            self.result,self.rule_value=self.candidate()
        except Exception as exc:self.message.setText(str(exc));return
        self.accept()

    def quick(self,minutes):
        self.result=stamp(instant(now())+timedelta(minutes=minutes));self.rule_value=None;self.accept()

    def finish_action(self,action,minutes=None):
        self.action=action;self.minutes=minutes;self.accept()

    def clear(self):
        self.clear_requested=True;self.result=None;self.rule_value=None;self.accept()

    def value(self):
        return self.result

class CategoryNavigationFilter(C.QObject):
    """Reserve category shortcuts only on the main window's named input widgets.

    QAction handles ordinary window shortcuts. Text and item views can claim
    Ctrl+Tab as focus traversal, so only those inputs need local interception.
    Never install this filter on QApplication, QWindow, a menu or a dialog.
    """
    def __init__(self, window, previous, following, widgets):
        super().__init__(window)
        self.window=window
        self.previous=previous
        self.following=following
        for widget in widgets:
            widget.installEventFilter(self)
            if isinstance(widget,W.QAbstractScrollArea):
                widget.viewport().installEventFilter(self)

    def eventFilter(self,obj,event):
        if not isinstance(event,G.QKeyEvent):
            return False
        kind=event.type()
        if kind not in (enum(C.QEvent,"Type","ShortcutOverride"),enum(C.QEvent,"Type","KeyPress")):
            return False
        # Leave Qt's ordinary dialog, popup and keyboard behaviour untouched.
        if W.QApplication.activeModalWidget() is not None or W.QApplication.activePopupWidget() is not None:
            return False
        if not isinstance(obj,W.QWidget) or obj.window() is not self.window:
            return False
        key=event.key()
        mods=event.modifiers()
        ctrl=q("KeyboardModifier","ControlModifier");shift=q("KeyboardModifier","ShiftModifier")
        if key not in (q("Key","Key_Tab"),q("Key","Key_Backtab")) or mods not in (ctrl,ctrl|shift):
            return False
        event.accept()
        if kind==enum(C.QEvent,"Type","KeyPress"):
            action=self.previous if mods&shift or key==q("Key","Key_Backtab") else self.following
            if action.isEnabled():
                action.trigger()
        return True


class MainWindow(W.QMainWindow):
    def __init__(self, store, settings):
        super().__init__()
        self.store = store
        self.settings = settings
        self.colors=store.palette
        self.default_color=validated_choice(settings.value("default_color"),self.colors,"neutral")
        self.history_enabled=str(settings.value("search_history_enabled","true")).lower() not in ("false","0")
        self.search_history=history_values(settings.value("search_history",[])) if self.history_enabled else []
        if not self.history_enabled:settings.remove("search_history")
        self.back_stack=[];self.forward_stack=[];self.link_notes=[]
        self.current = None
        self.dirty = False
        self.editing = False
        self.edit_base = None
        self.journal = DraftJournal(self.store.path.parent)
        self.journal_blocked = False
        self.journal_cleanup_pending = False
        self.save_in_progress = False
        self.save_problem = False
        self.pane_layout = validated_choice(settings.value("pane_layout"),PANE_LAYOUTS,"side-by-side")
        self.sidebar_position=validated_choice(settings.value("sidebar_position"),SIDEBAR_POSITIONS,"left")
        raw_visible=str(settings.value("sidebar_visible","true")).lower()
        self.sidebar_visible=raw_visible not in ("false","0")
        self.sidebar_width=160
        raw_sections=settings.value("sidebar/collapsed_sections",[])
        if isinstance(raw_sections,str):raw_sections=[raw_sections]
        self.collapsed_sections=set(raw_sections or [])&set(SECTIONS) if isinstance(raw_sections,(list,tuple)) else set()
        self.startup_screen=validated_choice(settings.value("startup_screen"),STARTUP_SCREENS,"all")
        self.search_group="all";self.applied_match_group="all";self.match_query=""
        self.match_summaries={};self._summary_cache={};self._summary_query=""
        self.category_actions={};self.category_signature=None
        self.open_mode = validated_choice(settings.value("open_existing_notes"),OPEN_MODES,"edit")
        self.previous_selection = None
        self.view = "all"
        self.tag = None
        self.calendar_day=today();self.calendar_archived=False
        self.planning_day=local_day()
        legacy = settings.value("view","grid")
        mode = settings.value("browse_mode", "details" if legacy == "list" else "grid")
        self.mode = mode if isinstance(mode, str) and mode in BROWSE_MODES else "grid"
        self.grid = self.mode in ("grid", "large-grid")
        self.selected_ids = set()
        self.selection_busy = False
        self.applied_filters = ("", None)
        self.applied_sort = "modified"
        self.applied_secondary = "modified"
        self.include_due=str(settings.value("planning/include_due","false")).lower() in ("true","1")
        self.hide_empty=str(settings.value("planning/hide_empty","false")).lower() in ("true","1")
        self.hide_completed_notes=str(settings.value("planning/hide_completed","false")).lower() in ("true","1")
        self.reverse_sort=str(settings.value("planning/reverse","false")).lower() in ("true","1")
        self.group_by=settings.value("planning/group_by","none")
        if self.group_by not in ("none","due","folder","color"):self.group_by="none"
        self.tray=None;self.shortcuts_dialog=None;self.about_dialog=None
        self.desktop_notifications = str(settings.value("desktop_notifications","true")).lower() not in ("false","0")
        self.show_color_counts = str(settings.value("show_color_counts", "true")).lower() not in ("false", "0")
        self.setWindowTitle(f"{APP_NAME} {VERSION}")
        self.setWindowIcon(app_icon())
        self.resize(1250,760)
        self.setMinimumSize(850,500)
        self.timer = C.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.autosave)
        self.max_save_timer = C.QTimer(self)
        self.max_save_timer.setSingleShot(True)
        self.max_save_timer.setInterval(2000)
        self.max_save_timer.timeout.connect(self.autosave)
        self.search_timer = C.QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(150)
        self.search_timer.timeout.connect(self.filter_changed)
        self.build_ui()
        self.build_menu()
        self.editor.ui_changed.connect(self.update_edit_commands)
        W.QApplication.instance().focusChanged.connect(self.update_edit_commands)
        self.editor.body.document().undoAvailable.connect(self.update_edit_commands)
        self.editor.body.document().redoAvailable.connect(self.update_edit_commands)
        self.editor.item_input.document().undoAvailable.connect(self.update_edit_commands)
        self.editor.item_input.document().redoAvailable.connect(self.update_edit_commands)
        # The platform owns the style, palette, font and colour scheme.
        # Retire only the obsolete app preference; never restore an old mode.
        try:
            if settings.contains("theme"):settings.remove("theme")
            if settings.contains("minimise_to_tray"):settings.remove("minimise_to_tray")
        except (OSError,ValueError,RuntimeError):
            pass
        self._appearance_timer=C.QTimer(self)
        self._appearance_timer.setSingleShot(True)
        self._appearance_timer.timeout.connect(self.on_palette_changed)
        app=W.QApplication.instance()
        if hasattr(app,"paletteChanged"):
            app.paletteChanged.connect(self.schedule_native_appearance)
        self.select_view(self.startup_screen,expand_section=False)
        geometry = settings.value("geometry")
        if isinstance(geometry,(C.QByteArray,bytes,bytearray)):
            self.restoreGeometry(geometry)
        self.initial_pane_restore=True
        self.restore_pane_settings()
        self.setup_tray()
        self.notified_reminders=set()
        self.due_tokens=set()
        self.remind_timer = C.QTimer(self)
        self.remind_timer.timeout.connect(self.check_reminders)
        self.remind_timer.start(15000)
        app.applicationStateChanged.connect(self.planning_activation)
        C.QTimer.singleShot(1200,self.check_reminders)
        self.recover_draft()
        self.backups=BackupController(self)

    def build_ui(self):
        central = W.QWidget()
        outer = W.QVBoxLayout(central)
        outer.setContentsMargins(12,10,12,8)
        outer.setSpacing(10)
        top = W.QHBoxLayout()
        brand = W.QLabel(APP_NAME)
        font = brand.font()
        font.setPointSizeF(font.pointSizeF()+5)
        font.setBold(True)
        brand.setFont(font)
        # Reuse the approved logo, with native scaling and no extra chrome.
        brand_group=W.QWidget()
        brand_layout=W.QHBoxLayout(brand_group)
        brand_layout.setContentsMargins(0,0,0,0)
        brand_layout.setSpacing(6)
        self.brand_icon=W.QLabel()
        self.brand_icon.setObjectName("mosayqBrandIcon")
        size=24
        dpr=self.devicePixelRatioF()
        pixels=max(1,round(size*dpr))
        # Scale the source pixmap explicitly: QIcon.pixmap may already apply
        # screen DPR, which would double-scale a pre-multiplied size.
        pixmap=G.QPixmap(str(APP_ICON_PATH)).scaled(
            C.QSize(pixels,pixels),q("AspectRatioMode","KeepAspectRatio"),
            q("TransformationMode","SmoothTransformation"))
        pixmap.setDevicePixelRatio(dpr)
        self.brand_icon.setPixmap(pixmap)
        self.brand_icon.setFixedSize(size,size)
        self.brand_icon.setAlignment(ALIGN_CENTER)
        brand_layout.addWidget(self.brand_icon)
        brand_layout.addWidget(brand)
        brand_group.setSizePolicy(enum(W.QSizePolicy,"Policy","Minimum"),enum(W.QSizePolicy,"Policy","Preferred"))
        top.addWidget(brand_group)
        top.addSpacing(8)
        self.search = W.QLineEdit()
        self.search.setPlaceholderText("Search notes and tags…")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(90)
        self.search.textChanged.connect(lambda:self.search_timer.start())
        self.search.returnPressed.connect(self.submit_search)
        history_icon=G.QIcon.fromTheme("view-history")
        if history_icon.isNull():history_icon=self.style().standardIcon(enum(W.QStyle,"StandardPixmap","SP_ArrowDown"))
        self.history_action=self.search.addAction(history_icon,enum(W.QLineEdit,"ActionPosition","TrailingPosition"))
        self.history_action.setText("Search history")
        self.history_action.setToolTip("Search history (Alt+Down)")
        self.history_action.triggered.connect(self.show_history_menu)
        shortcut_cls=getattr(G,"QShortcut",None) or W.QShortcut
        self.history_shortcut=shortcut_cls(G.QKeySequence("Alt+Down"),self.search)
        self.history_shortcut.activated.connect(self.show_history_menu)
        top.addWidget(self.search,1)
        # Hidden native controls retain the existing filter/sort state and
        # signal contracts; the visible presentation uses native menus.
        self.presentation_models=W.QWidget(central);self.presentation_models.hide()
        self.sort = W.QComboBox(self.presentation_models)
        for label,key in [("Last edited","modified"),("Date created","created"),("Title A–Z","title"),
                          ("Colour","color"),("Reminder time","reminder"),("Due date","due_date"),("Importance","importance"),("Completion status","completion"),("Completion date","completed_at"),("Calendar date","calendar_date")]:
            self.sort.addItem(label,key)
        self.sort.setCurrentIndex(max(0,self.sort.findData(self.settings.value("sort","modified"))))
        self.applied_sort = self.sort.currentData()
        self.sort.setAccessibleName("Sort notes")
        self.sort.currentIndexChanged.connect(self.sort_changed)
        self.color_filter = W.QComboBox(self.presentation_models)
        self.color_filter.setAccessibleName("Filter by colour")
        self.color_filter.setSizeAdjustPolicy(enum(W.QComboBox,"SizeAdjustPolicy","AdjustToMinimumContentsLengthWithIcon"))
        self.color_filter.setMinimumContentsLength(6)
        self.color_filter.setSizePolicy(enum(W.QSizePolicy,"Policy","Expanding"),enum(W.QSizePolicy,"Policy","Fixed"))
        self.color_filter.addItem("All colours",None)
        for key,(label,color) in self.colors.items():
            self.color_filter.addItem(icon_color(color),label,key)
        self.color_filter.currentIndexChanged.connect(self.filter_changed)
        self.browse_mode = W.QComboBox(self.presentation_models)
        self.browse_mode.setAccessibleName("Browse mode")
        for key, label in BROWSE_MODES.items():
            self.browse_mode.addItem(label,key)
        self.browse_mode.setCurrentIndex(self.browse_mode.findData(self.mode))
        self.browse_mode.currentIndexChanged.connect(lambda: self.set_view_mode(self.browse_mode.currentData()))
        self.browse_mode.setSizeAdjustPolicy(enum(W.QComboBox,"SizeAdjustPolicy","AdjustToMinimumContentsLengthWithIcon"))
        self.browse_mode.setMinimumContentsLength(5)
        self.browse_mode.setSizePolicy(enum(W.QSizePolicy,"Policy","Preferred"),enum(W.QSizePolicy,"Policy","Fixed"))
        self.new_text = W.QPushButton("New note")
        self.new_check = W.QPushButton("New checklist")
        self.new_text.clicked.connect(lambda:self.create("text"))
        self.new_check.clicked.connect(lambda:self.create("checklist"))
        top.addWidget(self.new_text)
        top.addWidget(self.new_check)
        outer.addLayout(top)
        self.splitter = W.QSplitter(HORIZONTAL)
        self.splitter.setChildrenCollapsible(False)
        sidebar = self.sidebar = W.QWidget()
        side = W.QVBoxLayout(sidebar);self.sidebar_layout=side
        side.setContentsMargins(0,0,7,0)
        side.setSpacing(8)
        self.nav = W.QListWidget()
        self.nav.setMinimumWidth(125)
        self.nav.setMaximumWidth(275)
        # Bound the splitter child itself, not only its inner navigation list.
        self.sidebar.setMaximumWidth(self.nav.maximumWidth()+7)
        self.nav.setItemDelegate(SidebarDelegate(self.nav))
        self.nav.setHorizontalScrollBarPolicy(q("ScrollBarPolicy","ScrollBarAlwaysOff"))
        self.nav.itemClicked.connect(self.sidebar_header_clicked)
        self.nav.currentItemChanged.connect(self.nav_changed)
        self.nav.setContextMenuPolicy(q("ContextMenuPolicy","CustomContextMenu"))
        self.nav.customContextMenuRequested.connect(self.folder_context_menu)
        side.addWidget(self.nav,1)
        self.empty_trash_btn = W.QPushButton("Empty Trash…")
        self.empty_trash_btn.clicked.connect(self.empty_trash)
        side.addWidget(self.empty_trash_btn)
        self.splitter.addWidget(sidebar)
        self.content_splitter = W.QSplitter(HORIZONTAL if self.pane_layout=="side-by-side" else VERTICAL)
        self.content_splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self.content_splitter)
        if self.sidebar_position=="right":self.splitter.insertWidget(1,self.sidebar)
        self.sidebar.setVisible(self.sidebar_visible)
        browse = W.QWidget()
        browse.setMinimumHeight(75)
        browsel = W.QVBoxLayout(browse)
        browsel.setContentsMargins(7,0,7,0)
        browsel.setSpacing(6)
        header = W.QHBoxLayout()
        self.view_title = W.QLabel("All notes")
        hfont = self.view_title.font()
        hfont.setBold(True)
        hfont.setPointSizeF(hfont.pointSizeF()+2)
        self.view_title.setFont(hfont)
        self.view_title.setSizePolicy(enum(W.QSizePolicy,"Policy","Ignored"),enum(W.QSizePolicy,"Policy","Preferred"))
        header.addWidget(self.view_title,1)
        self.count = W.QLabel()
        header.addWidget(self.count)
        browsel.addLayout(header)
        self.match_type=W.QComboBox()
        self.match_type.setAccessibleName("Search result type")
        for key,label in matches.TYPES.items():self.match_type.addItem(label,key)
        self.match_type.currentIndexChanged.connect(self.change_match_group)
        self.match_type.hide();browsel.addWidget(self.match_type)
        self.notes = NoteList()
        self.secondary_sort = W.QComboBox(self.presentation_models)
        self.secondary_sort.setAccessibleName("Order within colour")
        self.secondary_sort.addItem("Within colour: Last edited", "modified")
        self.secondary_sort.addItem("Within colour: Title A–Z", "title")
        self.secondary_sort.setCurrentIndex(max(0,self.secondary_sort.findData(self.settings.value("secondary_sort","modified"))))
        self.applied_secondary = self.secondary_sort.currentData()
        self.secondary_sort.setVisible(self.sort.currentData()=="color")
        self.secondary_sort.currentIndexChanged.connect(self.sort_changed)
        controls=W.QHBoxLayout()
        controls.setSpacing(4)
        self.group_choice=W.QComboBox(self.presentation_models);self.group_choice.setAccessibleName("Group notes by")
        for key,label in (("none","Group: None"),("due","Group: Due date"),("folder","Group: Folder"),("color","Group: Colour")):self.group_choice.addItem(label,key)
        self.group_choice.setCurrentIndex(self.group_choice.findData(self.group_by))
        self.group_choice.currentIndexChanged.connect(self.presentation_changed)
        self.reverse_choice=W.QCheckBox("Reverse sort",self.presentation_models);self.reverse_choice.setChecked(self.reverse_sort)
        self.reverse_choice.toggled.connect(self.presentation_changed)
        self.group_status=W.QLabel("");self.group_status.setWordWrap(True)
        self.color_button=CompactToolButton("All colours",maximum=155)
        self.color_button.setAccessibleName("Colour filter")
        self.color_button.setToolButtonStyle(q("ToolButtonStyle","ToolButtonTextBesideIcon"))
        self.sort_button=CompactToolButton("Sort",maximum=128)
        self.sort_button.setAccessibleName("Sort and group notes")
        self.mode_button=CompactToolButton("View",maximum=105)
        self.mode_button.setAccessibleName("Note display mode")
        for b in (self.color_button,self.sort_button,self.mode_button):
            b.setPopupMode(enum(W.QToolButton,"ToolButtonPopupMode","InstantPopup"));controls.addWidget(b)
        controls.addStretch()
        browsel.addLayout(controls);browsel.addWidget(self.group_status)
        self.browse_layout=browsel
        self.calendar_scroll=W.QScrollArea(browse)
        self.calendar_scroll.setWidgetResizable(True)
        self.calendar_scroll.setFrameShape(enum(W.QFrame,"Shape","NoFrame"))
        self.calendar_scroll.setMinimumHeight(40)
        self.calendar_content=W.QWidget()
        self.calendar_layout=W.QVBoxLayout(self.calendar_content)
        self.calendar_layout.setContentsMargins(0,0,0,0)
        self.calendar_layout.setSizeConstraint(enum(W.QLayout,"SizeConstraint","SetMinimumSize"))
        self.calendar=CalendarPane(self.calendar_content)
        self.calendar.day_requested.connect(self.change_calendar_day)
        self.calendar.archive_requested.connect(self.change_calendar_archive)
        self.calendar_layout.addWidget(self.calendar)
        self.calendar_scroll.setWidget(self.calendar_content)
        self.calendar_scroll.hide();browsel.addWidget(self.calendar_scroll,1)
        self.calendar_active=False
        self.notes.setSelectionMode(enum(W.QAbstractItemView,"SelectionMode","ExtendedSelection"))
        self.notes.setAccessibleName("Notes")
        self.notes.setUniformItemSizes(True)
        self.notes.setResizeMode(enum(W.QListView,"ResizeMode","Adjust"))
        self.notes.setMovement(enum(W.QListView,"Movement","Static"))
        self.notes.setWrapping(True)
        self.delegate = CardDelegate(self.notes)
        self.delegate.colors=self.colors
        self.notes.setItemDelegate(self.delegate)
        self.notes.itemSelectionChanged.connect(self.selection_changed)
        self.notes.itemActivated.connect(self.activate_search_result)
        self.notes.itemClicked.connect(self.activate_search_result)
        self.notes.clear_requested.connect(self.clear_selection)
        self.notes.setContextMenuPolicy(q("ContextMenuPolicy","CustomContextMenu"))
        self.notes.customContextMenuRequested.connect(self.context_menu)
        self.browser_pages=W.QStackedWidget()
        self.browser_pages.addWidget(self.notes)
        empty_browser=W.QWidget()
        empty_browser_layout=W.QVBoxLayout(empty_browser)
        empty_browser_layout.setContentsMargins(4,8,4,0)
        self.blank_list = W.QLabel("No notes in this view.")
        self.blank_list.setAlignment(ALIGN_LEFT|ALIGN_TOP)
        self.blank_list.setWordWrap(True)
        empty_browser_layout.addWidget(self.blank_list)
        empty_browser_layout.addStretch(1)
        self.browser_pages.addWidget(empty_browser)
        browsel.addWidget(self.browser_pages,1)
        self.content_splitter.addWidget(browse)
        self.editor_pages = W.QStackedWidget()
        empty = W.QWidget()
        empty_layout = W.QVBoxLayout(empty)
        intro = W.QLabel("Select a note or create a new one.")
        intro.setAlignment(ALIGN_LEFT|ALIGN_TOP)
        intro.setWordWrap(True)
        empty_layout.addWidget(intro)
        empty_layout.addStretch()
        self.editor_pages.addWidget(empty)
        self.editor = NoteEditor(self.settings,self.colors)
        self.editor.link_description=self.describe_link
        self.editor.link_requested.connect(self.follow_link)
        self.editor.commit_reader=self.commit_reader_items
        self.editor.edit_requested.connect(self.begin_edit)
        self.editor.done_requested.connect(self.finish_edit)
        self.editor.complete_requested.connect(self.toggle_complete)
        self.editor.copy_requested.connect(self.copy_item)
        self.editor.changed.connect(self.mark_dirty)
        self.editor.pin_requested.connect(self.toggle_pin)
        self.editor.archive_requested.connect(self.archive)
        self.editor.trash_requested.connect(self.trash)
        self.editor.duplicate_requested.connect(self.duplicate)
        self.editor.reminder_requested.connect(self.reminder_dialog)
        self.editor.calendar_requested.connect(self.calendar_date_dialog)
        self.editor.importance_requested.connect(self.toggle_importance)
        self.editor.my_day_requested.connect(self.toggle_my_day)
        self.editor.deadline_requested.connect(self.due_date_dialog)
        # Use the same editor in either orientation. On a short stacked pane,
        # the editor's native controls remain reachable by scrolling.
        self.editor_scroll=W.QScrollArea()
        self.editor_scroll.setWidgetResizable(True)
        self.editor_scroll.setFrameShape(enum(W.QFrame,"Shape","NoFrame"))
        self.editor_scroll.setWidget(self.editor)
        self.editor_pages.addWidget(self.editor_scroll)
        multi = W.QWidget()
        multi_layout = W.QVBoxLayout(multi)
        self.multi_label = W.QLabel()
        self.multi_label.setAlignment(ALIGN_LEFT|ALIGN_TOP)
        self.multi_label.setWordWrap(True)
        multi_layout.addWidget(self.multi_label)
        self.multi_quick={}
        quick=W.QGridLayout()
        for i,(key,label) in enumerate((("move_folder","Move"),("color","Colour"),("complete","Complete"),
                                        ("archive","Archive"),("trash","Trash"))):
            b=CompactToolButton(label,maximum=160)
            b.setToolButtonStyle(q("ToolButtonStyle","ToolButtonTextBesideIcon"))
            self.multi_quick[key]=b;quick.addWidget(b,i//3,i%3)
        multi_layout.addLayout(quick)
        self.multi_actions = W.QToolButton(text="More actions")
        self.multi_actions.setPopupMode(enum(W.QToolButton,"ToolButtonPopupMode","InstantPopup"))
        self.multi_menu = W.QMenu(self.multi_actions)
        self.multi_actions.setMenu(self.multi_menu)
        multi_layout.addWidget(self.multi_actions,0,ALIGN_LEFT)
        multi_layout.addStretch()
        self.editor_pages.addWidget(multi)
        self.content_splitter.addWidget(self.editor_pages)
        self.set_sidebar_stretch()
        self.content_splitter.setStretchFactor(0,2)
        self.content_splitter.setStretchFactor(1,3)
        self.splitter.setSizes([160,1090] if self.sidebar_position=="left" else [1090,160])
        self.content_splitter.setSizes([40,60])
        outer.addWidget(self.splitter,1)
        self.setCentralWidget(central)
        self.statusBar().showMessage("Local storage · Offline")
        self.retry_save_button=W.QPushButton("Retry save")
        self.retry_save_button.clicked.connect(lambda:self.flush())
        self.statusBar().addPermanentWidget(self.retry_save_button)
        self.due_button=W.QPushButton()
        self.due_button.setAccessibleName("Open due reminders")
        self.due_button.clicked.connect(self.open_due_reminders)
        self.statusBar().addPermanentWidget(self.due_button)
        self.backup_alert=W.QPushButton("Backup needs attention")
        self.backup_alert.setAccessibleName("Open backup manager")
        self.backup_alert.clicked.connect(self.backup_manager)
        self.statusBar().addPermanentWidget(self.backup_alert)
        self.backup_alert.hide()
        self.due_button.hide()
        self.retry_save_button.hide()
        self.set_view_mode(self.mode,refresh=False)

    def action(self, menu, label, slot, shortcut=None):
        a = QAction(label,menu)
        if shortcut:
            a.setShortcut(G.QKeySequence(shortcut))
        a.triggered.connect(lambda checked=False:slot())
        menu.addAction(a)
        return a

    def build_menu(self):
        menubar=self.menuBar()
        file=menubar.addMenu("&File")
        edit_menu=menubar.addMenu("&Edit")
        note=menubar.addMenu("&Note")
        folder_menu=menubar.addMenu("F&older")
        navigate=menubar.addMenu("Na&vigate")
        view=menubar.addMenu("&View")
        helpmenu=menubar.addMenu("&Help")
        self.note_actions={};self.batch_actions={};self.note_submenus=[]

        self.action(file,"New Note",lambda:self.create("text"),"Ctrl+N")
        self.action(file,"New Checklist",lambda:self.create("checklist"),"Ctrl+Shift+N")
        self.action(file,"Save",self.flush,"Ctrl+S")
        file.addSeparator()
        imports=file.addMenu("Import")
        self.action(imports,"Text / Markdown…",self.import_text)
        self.action(imports,"Notes from Backup…",self.import_backup)
        exports=file.addMenu("Export")
        self.note_actions["export_text"]=self.action(exports,"Current Note…",self.export_text)
        selected_exports=exports.addMenu("Selected Notes")
        self.batch_actions["export_document"]=self.action(selected_exports,"Single Document…",lambda:self.export_selected(False))
        self.batch_actions["export_files"]=self.action(selected_exports,"Individual Files…",lambda:self.export_selected(True))
        self.selected_exports=selected_exports
        all_exports=exports.addMenu("All Notes")
        self.action(all_exports,"Single Document…",lambda:self.export_all(False))
        self.action(all_exports,"Individual Files…",lambda:self.export_all(True))
        backups=file.addMenu("Backup")
        self.note_actions["export_json"]=self.action(backups,"Current Note (JSON)…",lambda:self.export_backup(True))
        self.action(backups,"All Notes…",lambda:self.export_backup(False))
        backups.addSeparator()
        self.action(backups,"Backup Manager…",self.backup_manager)
        self.action(backups,"Restore Backup…",self.restore_backup)
        file.addSeparator()
        self.action(file,"Open Data Folder",self.open_folder)
        self.action(file,"Quit",self.close,"Ctrl+Q")

        self.undo_action=self.action(edit_menu,"Undo",lambda:self.dispatch_undo(False),"Ctrl+Z")
        self.redo_action=self.action(edit_menu,"Redo",lambda:self.dispatch_undo(True),"Ctrl+Shift+Z")
        self.redo_action.setShortcuts([G.QKeySequence("Ctrl+Shift+Z"),G.QKeySequence("Ctrl+Y")])
        edit_menu.addSeparator()
        self.note_actions["find"]=self.action(edit_menu,"Find in Note",self.editor.open_find,"Ctrl+Shift+F")
        self.find_next_action=self.action(edit_menu,"Next Match",lambda:self.editor.find_next(1),"F3")
        self.find_previous_action=self.action(edit_menu,"Previous Match",lambda:self.editor.find_next(-1),"Shift+F3")
        self.find_close_shortcut=G.QShortcut(G.QKeySequence("Esc"),self.editor) if hasattr(G,"QShortcut") else W.QShortcut(G.QKeySequence("Esc"),self.editor)
        self.find_close_shortcut.setContext(q("ShortcutContext","WidgetWithChildrenShortcut"))
        self.find_close_shortcut.activated.connect(self.editor.close_find)
        self.find_close_shortcut.setEnabled(False)
        edit_menu.addSeparator()
        self.action(edit_menu,"Settings…",self.settings_dialog,"Ctrl+,")

        def command(key,label,slot,shortcut=None,batch=False):
            # A single QAction per operation, shared by all command surfaces.
            a=QAction(label,self)
            if shortcut:a.setShortcut(G.QKeySequence(shortcut))
            a.triggered.connect(lambda checked=False:slot())
            (self.batch_actions if batch else self.note_actions)[key]=a
            return a

        command("edit","Edit",self.begin_edit,"F2")
        command("complete","Complete",self.toggle_complete,"Ctrl+Shift+C")
        command("pin","Pin",self.toggle_pin,"Ctrl+P")
        command("duplicate","Duplicate",self.duplicate,"Ctrl+Shift+D")
        command("move_folder","Move to Folder…",self.move_folder_dialog,"Ctrl+Shift+M")
        command("archive","Archive",self.archive,"Ctrl+Shift+A")
        command("trash","Move to Trash",self.trash,"Ctrl+Shift+Delete")
        command("calendar_date","Set Calendar Date…",self.calendar_date_dialog)
        command("my_day","Add to My Day",self.toggle_my_day,"Ctrl+Shift+Y")
        command("importance","Mark Important",self.toggle_importance,"Ctrl+Shift+I")
        command("due_date","Set Due Date…",self.due_date_dialog,"Ctrl+Shift+R")
        command("clear_due","Clear Due Date",lambda:self.planning_action("due_date",None))
        command("reminder","Set Reminder…",self.reminder_dialog,"Ctrl+R")
        command("ack_reminder","Acknowledge Reminder",lambda:self.reminder_action("ack"))
        command("snooze_reminder","Snooze Reminder…",self.snooze_reminder)
        command("skip_calendar","Skip This Calendar Occurrence…",self.skip_calendar_occurrence)
        command("skip_reminder","Skip This Reminder Occurrence…",self.skip_reminder_occurrence)
        command("delete","Permanently Delete Trashed Note…",self.delete_permanent)
        self.empty_trash_action=QAction("Empty Trash…",self)
        self.empty_trash_action.triggered.connect(lambda checked=False:self.empty_trash())
        self.empty_trash_action.setEnabled(False);self.empty_trash_action.setVisible(False)
        command("add_my_day","Add Selected to My Day",lambda:self.set_my_day(True),batch=True)
        command("remove_my_day","Remove Selected from My Day",lambda:self.set_my_day(False),batch=True)
        command("important","Mark Selected Important",lambda:self.planning_action("important",True),batch=True)
        command("unimportant","Remove Selected Importance",lambda:self.planning_action("important",False),batch=True)
        command("complete","Complete Selected",lambda:self.batch_dialog("complete"),batch=True)
        command("uncomplete","Mark Selected Incomplete",lambda:self.batch_dialog("uncomplete"),batch=True)
        command("color","Recolour Selected…",lambda:self.batch_dialog("color"),"Ctrl+Shift+K",batch=True)
        command("add_tags","Add Tags to Selected…",lambda:self.batch_dialog("add_tags"),batch=True)
        command("remove_tags","Remove Tags from Selected…",lambda:self.batch_dialog("remove_tags"),batch=True)
        self.stop_repeat_action=QAction("Complete and Stop Repeating…",self)
        self.stop_repeat_action.triggered.connect(lambda checked=False:self.complete_repeating(True))
        self.next_task_id=None
        self.next_task_action=QAction("Go to Next Occurrence",self)
        self.next_task_action.triggered.connect(lambda checked=False:self.goto_next_task())
        self.next_task_action.setVisible(False)
        self.note_menu=note
        self.build_note_surface(note)

        self.action(folder_menu,"New Folder…",self.new_folder)
        self.rename_folder_action=self.action(folder_menu,"Rename Folder…",self.rename_folder)
        self.remove_folder_action=self.action(folder_menu,"Remove Folder…",self.remove_folder)
        folder_menu.addSeparator()
        self.action(folder_menu,"Move Folder to Group…",lambda:self.folder_detail_action("group"))
        self.action(folder_menu,"Change Folder Icon…",lambda:self.folder_detail_action("icon"))
        groups=folder_menu.addMenu("Groups")
        self.action(groups,"New Group…",lambda:self.group_action("new"))
        self.action(groups,"Rename Group…",lambda:self.group_action("rename"))
        self.action(groups,"Remove Group…",lambda:self.group_action("remove"))

        self.back_action=self.action(navigate,"Back",lambda:self.navigate_history(False),"Alt+Left")
        self.forward_action=self.action(navigate,"Forward",lambda:self.navigate_history(True),"Alt+Right")
        self.back_action.setEnabled(False);self.forward_action.setEnabled(False)
        navigate.addSeparator()
        self.action(navigate,"Search",self.focus_search,"Ctrl+F")
        self.action(navigate,"Search History…",self.show_history_menu)
        self.note_actions["search_match"]=self.action(navigate,"Go to Search Match…",self.choose_search_match)
        self.note_actions["links"]=self.action(navigate,"Links in Note…",self.links_in_note)
        navigate.addSeparator()
        self.action(navigate,"Previous Note",lambda:self.step_note(-1),"Ctrl+PgUp")
        self.action(navigate,"Next Note",lambda:self.step_note(1),"Ctrl+PgDown")
        self.action(navigate,"Next Pane",lambda:self.cycle_pane(1),"F6")
        self.action(navigate,"Previous Pane",lambda:self.cycle_pane(-1),"Shift+F6")
        self.action(navigate,"Focus AppMenu",self.focus_appmenu,"F10")
        navigate.addSeparator()
        self.previous_category_action=self.action(navigate,"Previous Category",lambda:self.cycle_category(-1),"Ctrl+Shift+Tab")
        self.next_category_action=self.action(navigate,"Next Category",lambda:self.cycle_category(1),"Ctrl+Tab")
        self.categories_menu=navigate.addMenu("Categories")
        group_cls=getattr(G,"QActionGroup",None) or W.QActionGroup
        self.category_group=group_cls(self);self.category_group.setExclusive(True)
        self.category_sections={k:self.categories_menu.addMenu(SECTION_LABELS[k]) for k in SECTIONS}
        self.category_folders=self.category_sections["folders"]
        self.category_tags=self.category_sections["tags"]
        for submenu in (self.categories_menu,*self.category_sections.values()):
            submenu.aboutToHide.connect(lambda:C.QTimer.singleShot(0,self.sync_category_menu))
        for a in (self.previous_category_action,self.next_category_action):
            a.setShortcutContext(q("ShortcutContext","WindowShortcut"))
        self.category_key_filter=CategoryNavigationFilter(
            self,self.previous_category_action,self.next_category_action,
            (self.search,self.nav,self.notes,self.editor.title,self.editor.body,
             self.editor.tags,self.editor.find_input,self.editor.item_input,self.editor.checks))

        self.mode_actions={}
        display=view.addMenu("Display Mode");self.display_menu=display
        mode_group=group_cls(self);mode_group.setExclusive(True)
        for index,(key,label) in enumerate(BROWSE_MODES.items(),1):
            action=self.action(display,label,lambda m=key:self.set_view_mode(m),f"Ctrl+{index}")
            action.setCheckable(True);action.setChecked(key==self.mode)
            mode_group.addAction(action);self.mode_actions[key]=action
        mode_popup=W.QMenu(self.mode_button)
        for a in self.mode_actions.values():mode_popup.addAction(a)
        self.mode_button.setMenu(mode_popup)
        self.sort_by_menu=bind_choice_menu(view.addMenu("Sort By"),self.sort)
        group_labels={"none":"None","due":"Due date","folder":"Folder","color":"Colour"}
        self.group_by_menu=bind_choice_menu(view.addMenu("Group By"),self.group_choice,group_labels)
        self.secondary_sort_menu=bind_choice_menu(view.addMenu("Within Colour"),self.secondary_sort)
        self.color_filter_menu=bind_choice_menu(view.addMenu("Colour Filter"),self.color_filter)
        filter_popup=bind_choice_menu(W.QMenu(self.color_button),self.color_filter)
        self.color_button.setMenu(filter_popup)
        self.reverse_action=QAction("Reverse Order",self)
        self.reverse_action.setCheckable(True);self.reverse_action.setChecked(self.reverse_sort)
        self.reverse_action.triggered.connect(self.reverse_choice.setChecked)
        view.addAction(self.reverse_action)
        self.sort_popup=W.QMenu(self.sort_button)
        self.sort_popup.setTitle("Sort and Group")
        bind_choice_menu(self.sort_popup.addMenu("Sort By"),self.sort)
        self.popup_group_menu=bind_choice_menu(self.sort_popup.addMenu("Group By"),self.group_choice,group_labels)
        self.popup_secondary_menu=bind_choice_menu(self.sort_popup.addMenu("Within Colour"),self.secondary_sort)
        self.sort_popup.addAction(self.reverse_action)
        self.sort_button.setMenu(self.sort_popup)
        view.addSeparator()
        self.layout_actions={}
        layout_menu=view.addMenu("Layout")
        self.action(layout_menu,"Toggle Layout",self.toggle_layout,"Ctrl+L")
        layout_menu.addSeparator()
        layout_group=group_cls(self);layout_group.setExclusive(True)
        for key,label in PANE_LAYOUTS.items():
            a=self.action(layout_menu,label,lambda k=key:self.set_layout(k))
            a.setCheckable(True);layout_group.addAction(a);a.setChecked(key==self.pane_layout)
            self.layout_actions[key]=a
        sidebar_menu=view.addMenu("Category Sidebar")
        self.sidebar_visibility_action=self.action(sidebar_menu,"Show Category Sidebar",self.toggle_sidebar,"F9")
        self.sidebar_visibility_action.setCheckable(True);self.sidebar_visibility_action.setChecked(self.sidebar_visible)
        self.action(sidebar_menu,"Switch Sidebar Position",self.toggle_sidebar_position,"Shift+F9")
        sidebar_menu.addSeparator()
        self.sidebar_position_actions={}
        position_group=group_cls(self);position_group.setExclusive(True)
        for key,label in SIDEBAR_POSITIONS.items():
            a=self.action(sidebar_menu,label,lambda k=key:self.set_sidebar_position(k))
            a.setCheckable(True);position_group.addAction(a);a.setChecked(key==self.sidebar_position)
            self.sidebar_position_actions[key]=a
        sections=sidebar_menu.addMenu("Expanded Sections")
        self.section_actions={}
        for key in SECTIONS:
            a=QAction(SECTION_LABELS[key],sections);a.setCheckable(True)
            a.setChecked(key not in self.collapsed_sections)
            a.triggered.connect(lambda checked,k=key:self.set_section_expanded(k,checked))
            sections.addAction(a);self.section_actions[key]=a
        self.open_mode_actions={}
        open_menu=view.addMenu("Open Existing Notes")
        self.action(open_menu,"Toggle Default Open Mode",lambda:self.set_open_mode("reader" if self.open_mode=="edit" else "edit"),"F8")
        open_menu.addSeparator()
        open_group=group_cls(self);open_group.setExclusive(True)
        for key,label in OPEN_MODES.items():
            a=self.action(open_menu,label,lambda k=key:self.set_open_mode(k))
            a.setCheckable(True);open_group.addAction(a);a.setChecked(key==self.open_mode)
            self.open_mode_actions[key]=a
        self.counts_action=self.action(view,"Show Colour Counts",self.toggle_color_counts)
        self.counts_action.setCheckable(True);self.counts_action.setChecked(self.show_color_counts)
        self.action(helpmenu,"Documentation",self.documentation,"F1")
        self.action(helpmenu,"Keyboard Shortcuts",self.shortcuts,"Shift+F1")
        self.action(helpmenu,f"About {APP_NAME}",self.about)

        self.editor_more_menu=W.QMenu(self.editor.more)
        self.editor.more.setMenu(self.editor_more_menu)
        self.build_note_surface(self.editor_more_menu,extra=True)
        self.build_note_surface(self.multi_menu,extra=True)
        for key,button in self.multi_quick.items():
            button.clicked.connect(lambda checked=False,k=key:self.trigger_quick(k))
        self.update_sort_controls()

    def build_note_surface(self,menu,extra=False,contextual=False):
        """One command vocabulary; alternate surfaces reference the same actions."""
        n=self.note_actions;b=self.batch_actions
        def add(actions):
            for a in actions:
                if not contextual or (a.isEnabled() and a.isVisible()):menu.addAction(a)
        def section(title,actions):
            actions=[a for a in actions if not contextual or (a.isEnabled() and a.isVisible())]
            if not actions:return
            sub=menu.addMenu(title)
            for a in actions:sub.addAction(a)
            if not contextual:self.note_submenus.append(sub)
        add([n["edit"],n["complete"],b["complete"],b["uncomplete"],n["pin"],n["duplicate"]])
        if extra:
            add([n["find"],n["search_match"],n["links"]])
        if not contextual or menu.actions():menu.addSeparator()
        section("Organise",[n["move_folder"],b["color"],b["add_tags"],b["remove_tags"]])
        section("Planning",[n["my_day"],b["add_my_day"],b["remove_my_day"],n["importance"],b["important"],b["unimportant"],
                            n["due_date"],n["clear_due"],self.stop_repeat_action,self.next_task_action])
        section("Calendar",[n["calendar_date"],n["skip_calendar"]])
        section("Reminder",[n["reminder"],n["ack_reminder"],n["snooze_reminder"],n["skip_reminder"]])
        if extra:
            section("Export",[n["export_text"],b["export_document"],b["export_files"],n["export_json"]])
        if not contextual or menu.actions():menu.addSeparator()
        add([n["archive"],n["trash"],n["delete"]])
        if not extra:add([self.empty_trash_action])

    def update_note_submenus(self):
        for sub in self.note_submenus:
            sub.menuAction().setVisible(any(a.isVisible() for a in sub.actions()))
            sub.menuAction().setEnabled(any(a.isVisible() and a.isEnabled() for a in sub.actions()))

    def quick_action(self,key):
        if key=="color":return self.batch_actions["color"]
        if key=="complete":
            return self.batch_actions["complete"] if self.batch_actions["complete"].isEnabled() else self.batch_actions["uncomplete"]
        return self.note_actions[key]

    def trigger_quick(self,key):
        a=self.quick_action(key)
        if a.isEnabled() and a.isVisible():a.trigger()

    def update_quick_actions(self):
        icons={"move_folder":"folder","color":"color-management","complete":"dialog-ok-apply","archive":"archive-insert","trash":"user-trash"}
        fallback={"move_folder":"SP_DirIcon","color":"SP_DialogResetButton","complete":"SP_DialogApplyButton","archive":"SP_DialogSaveButton","trash":"SP_TrashIcon"}
        labels={"move_folder":"Move","color":"Colour","complete":"Complete","archive":"Archive","trash":"Trash"}
        for key,button in self.multi_quick.items():
            a=self.quick_action(key)
            label=labels[key]
            if key=="complete" and a is self.batch_actions["uncomplete"]:label="Incomplete"
            if key in ("archive","trash") and a.text().startswith("Restore"):label="Restore"
            button.setText(label);button.setToolTip(a.text())
            button.setAccessibleName(a.text())
            icon=G.QIcon.fromTheme(icons[key])
            if icon.isNull():icon=self.style().standardIcon(enum(W.QStyle,"StandardPixmap",fallback[key]))
            button.setIcon(icon);button.setEnabled(a.isEnabled() and a.isVisible())

    def update_sort_controls(self):
        if not hasattr(self,"sort_popup"):return
        names={"modified":"Edited","created":"Created","title":"Title","color":"Colour","reminder":"Reminder",
               "due_date":"Due date","importance":"Importance","completion":"Status","completed_at":"Completed","calendar_date":"Calendar"}
        self.sort_button.setText("Sort: "+names.get(self.sort.currentData(),""))
        group=self.group_choice.currentText().replace("Group: ","")
        tip="Sort: "+self.sort.currentText()+" · Group: "+group
        if self.reverse_sort:tip+=" · Reverse"
        if self.sort.currentData()=="color":tip+=" · "+self.secondary_sort.currentText()
        self.sort_button.setToolTip(tip);self.sort_button.setAccessibleName(tip)
        self.reverse_action.setChecked(self.reverse_sort);self.reverse_action.setEnabled(self.reverse_choice.isEnabled())
        for menu in (self.group_by_menu,self.popup_group_menu):menu.setEnabled(self.group_choice.isEnabled())
        for menu in (self.secondary_sort_menu,self.popup_secondary_menu):menu.menuAction().setVisible(self.sort.currentData()=="color")
        self.color_button.setText(self.color_filter.currentText())
        self.color_button.setToolTip(self.color_filter.currentText())
        self.color_button.setAccessibleName("Colour filter: "+self.color_filter.currentText())
        self.color_button.setIcon(self.color_filter.itemIcon(self.color_filter.currentIndex()))
        self.mode_button.setText(self.browse_mode.currentText())
        self.mode_button.setToolTip("Display mode: "+self.browse_mode.currentText())
        self.mode_button.setAccessibleName("Display mode: "+self.browse_mode.currentText())

    def selected_notes(self):
        """Current visible targets in browsing order, never a hidden editor note."""
        return [self.notes.item(i).data(ROLE) for i in range(self.notes.count())
                if isinstance(self.notes.item(i).data(ROLE),Note) and self.notes.item(i).data(ROLE).id in self.selected_ids]

    def update_actions(self):
        if not hasattr(self,"note_actions"):
            return
        n=self.current
        selected=self.selected_notes()
        multiple=len(selected)>1
        states={x.state for x in selected}
        active=bool(n and n.state=="active")
        editable=bool(n and n.state!="trashed")
        displayed=self.editor.note if n and self.editor.note and self.editor.note.id==n.id else n
        allowed={"edit":editable and not self.editing,"complete":editable,"find":bool(n),
                 "search_match":bool(n and len(selected)==1 and n.id in self.match_summaries and self.match_summaries[n.id].kinds and not self.journal_blocked),
                 "links":editable and bool(self.editor.live_links()),"pin":active,"duplicate":editable,"archive":editable,"trash":bool(n),
                 "calendar_date":editable and not multiple,"reminder":active and not multiple,
                 "my_day":active and not multiple and not displayed.completed,
                 "importance":editable and not multiple,
                 "due_date":editable or (multiple and states <= {"active","archived"}),
                 "clear_due":(editable and bool(self.editor.note and self.editor.note.due_date)) or
                             (multiple and states <= {"active","archived"} and any(x.due_date for x in selected)),
                 "ack_reminder":active and not multiple and bool(n.reminder and not n.reminded and not n.reminder_problem and instant(n.reminder)<=instant(now())),
                 "skip_calendar":bool(n and self.view=="calendar" and editable and not multiple and n.calendar_date and n.calendar_repeat and occurs_on(date.fromisoformat(n.calendar_date),n.calendar_repeat,date.fromisoformat(self.calendar_day))),
                 "skip_reminder":bool(active and not multiple and n.reminder_rule and n.reminder_rule["recurrence"] and not n.reminded and not n.reminder_problem),
                 "snooze_reminder":active and not multiple and bool(n.reminder and not n.reminded and not n.reminder_problem and instant(n.reminder)<=instant(now())),"delete":bool(n and n.state=="trashed"),
                 "export_text":bool(n),"export_json":bool(n),"move_folder":bool(selected) and states <= {"active","archived"}}
        if hasattr(self,"rename_folder_action"):
            self.rename_folder_action.setEnabled(self.view=="folder")
            self.remove_folder_action.setEnabled(self.view=="folder")
        if multiple:
            if any(x.due_repeat for x in selected):allowed["due_date"]=allowed["clear_due"]=False
            allowed.update(archive=states in ({"active"},{"archived"}),
                           trash=states <= {"active","archived"} or states=={"trashed"},
                           delete=states=={"trashed"})
        self.note_actions["calendar_date"].setText("Change Calendar Date…" if self.editor.note and self.editor.note.calendar_date else "Set Calendar Date…")
        self.note_actions["my_day"].setText("Remove from My Day" if displayed and planning_match(displayed,"my_day",self.planning_day) else "Add to My Day")
        self.note_actions["importance"].setText("Remove Importance" if self.editor.note and self.editor.note.important else "Mark Important")
        self.note_actions["due_date"].setText("Change Due Date…" if multiple or (self.editor.note and self.editor.note.due_date) else "Set Due Date…")
        self.note_actions["complete"].setText("Uncomplete" if displayed and displayed.completed else ("Complete & repeat" if active else "Complete & stop") if displayed and displayed.due_repeat else "Complete")
        self.stop_repeat_action.setVisible(bool(displayed and displayed.due_repeat and editable and not multiple))
        self.stop_repeat_action.setEnabled(bool(displayed and displayed.due_repeat and editable and not multiple))
        for key, enabled in allowed.items():
            if self.editing and self.edit_base is None and key not in ("complete","find","links","calendar_date","my_day","importance","due_date","clear_due"):
                enabled=False
            action=self.note_actions[key]
            action.setEnabled(enabled)
            action.setVisible(enabled if key in ("ack_reminder","snooze_reminder","skip_calendar","skip_reminder","delete","clear_due") else not multiple or enabled)
        state=next(iter(states)) if len(states)==1 else n.state if n else None
        self.note_actions["archive"].setText("Restore from Archive" if state=="archived" else "Archive")
        self.note_actions["trash"].setText("Restore from Trash" if state=="trashed" else "Move to Trash")
        self.note_actions["delete"].setText("Permanently Delete Selected…" if multiple else "Permanently Delete Trashed Note…")
        self.note_actions["reminder"].setText("Change Reminder…" if displayed and displayed.reminder else "Set Reminder…")
        self.note_actions["complete"].setText("Mark Incomplete" if displayed and displayed.completed else self.note_actions["complete"].text())
        self.note_actions["pin"].setText("Unpin" if n and n.pinned else "Pin")
        can_edit=bool(selected) and states <= {"active","archived"}
        for key,action in self.batch_actions.items():
            if key in ("complete","uncomplete"):
                enabled=multiple and can_edit and not any(n.due_repeat for n in selected) and any(n.completed==(key=="uncomplete") for n in selected)
            elif key in ("important","unimportant"):
                enabled=multiple and can_edit and any(n.important==(key=="unimportant") for n in selected)
            elif key in ("add_my_day","remove_my_day"):
                enabled=multiple and all(n.state=="active" and not n.completed for n in selected) and any(
                    planning_match(n,"my_day",self.planning_day)==(key=="remove_my_day") for n in selected)
            else:
                enabled=bool(selected) if key.startswith("export") else can_edit
            action.setEnabled(enabled)
            action.setVisible(enabled)
        self.selected_exports.menuAction().setVisible(bool(selected))
        if multiple:
            self.multi_label.setText(f"{len(selected)} notes selected")
        self.update_quick_actions()
        self.update_note_submenus()
        if self.editing and self.edit_base is None:
            for b in (self.editor.pin,self.editor.reminder): b.hide()
        self.update_edit_commands()
        total=sum(isinstance(self.notes.item(i).data(ROLE),Note) for i in range(self.notes.count()))
        self.count.setText(f"{len(selected)} of {total} selected" if multiple
                           else f"{len(selected)} of {total} selected" if selected
                           else f"{total} note" + ("s" if total!=1 else ""))

    def legacy_pane_settings(self):
        state=self.settings.value("splitter")
        if isinstance(state,(C.QByteArray,bytes,bytearray)):
            # Ask Qt to decode its own old three-child state, not the new splitter.
            probe=W.QSplitter(HORIZONTAL)
            probe.resize(max(850,self.width()),self.height())
            for _ in range(3): probe.addWidget(W.QWidget())
            if probe.restoreState(C.QByteArray(state)):
                sz=probe.sizes()
                if len(sz)==3 and all(v>0 for v in sz):
                    return max(125,min(275,sz[0])),pane_proportions(sz[1:],[40,60])
        return 160,[40,60]

    def showEvent(self,event):
        super().showEvent(event)
        if getattr(self,"initial_pane_restore",False):
            self.initial_pane_restore=False
            self.restore_pane_settings()

    def apply_pane_proportions(self,sizes):
        extent=self.content_splitter.width() if self.pane_layout=="side-by-side" else self.content_splitter.height()
        total=max(100,extent-self.content_splitter.handleWidth())
        self.content_splitter.setSizes([round(total*sizes[0]/100),round(total*sizes[1]/100)])
        self.ensure_editor_width()

    def ensure_editor_width(self):
        # Prefer an unclipped editor whenever the window can accommodate both
        # panes; at genuinely narrow sizes its scrollbars still provide access.
        if self.pane_layout!="side-by-side" or self.editor_pages.currentIndex()!=1:
            return
        sizes=self.content_splitter.sizes()
        if len(sizes)!=2 or not all(sizes): return
        total=sum(sizes)
        minimum=self.editor.minimumSizeHint().width()+4
        browser_min=self.content_splitter.widget(0).minimumSizeHint().width()
        wanted=min(minimum,total-max(160,browser_min))
        if sizes[1]<wanted:
            self.content_splitter.setSizes([total-wanted,wanted])

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"editor_pages"):
            C.QTimer.singleShot(0,self.ensure_editor_width)

    def restore_pane_settings(self):
        width,legacy=self.legacy_pane_settings()
        try: width=max(125,min(275,int(self.settings.value("sidebar_width",width))))
        except (ValueError,TypeError,OverflowError): pass
        self.sidebar_width=width
        self.apply_sidebar_sizes()
        default=legacy if self.pane_layout=="side-by-side" else [40,60]
        sizes=pane_proportions(self.settings.value("pane_sizes_"+self.pane_layout),default)
        self.apply_pane_proportions(sizes)
        # Seed the other orientation from the old three-child arrangement.
        if self.settings.value("pane_sizes_side-by-side") is None:
            self.settings.setValue("pane_sizes_side-by-side",legacy)

    def save_pane_settings(self):
        sizes=self.content_splitter.sizes()
        if len(sizes)==2 and all(v>0 for v in sizes):
            self.settings.setValue("pane_sizes_"+self.pane_layout,pane_proportions(sizes,[40,60]))
        self.remember_sidebar_width()
        self.settings.setValue("sidebar_width",self.sidebar_width)
        self.settings.setValue("sidebar_visible",self.sidebar_visible)
        self.settings.setValue("sidebar_position",self.sidebar_position)
        self.settings.setValue("pane_layout",self.pane_layout)

    def remember_sidebar_width(self):
        sizes=self.splitter.sizes();index=self.splitter.indexOf(self.sidebar)
        if self.sidebar_visible and len(sizes)==2 and 0<=index<2 and sizes[index]>=125:
            self.sidebar_width=max(125,min(275,sizes[index]))

    def set_sidebar_stretch(self):
        self.splitter.setStretchFactor(self.splitter.indexOf(self.sidebar),0)
        self.splitter.setStretchFactor(self.splitter.indexOf(self.content_splitter),1)

    def apply_sidebar_sizes(self):
        self.set_sidebar_stretch()
        self.sidebar_layout.setContentsMargins(0 if self.sidebar_position=="left" else 7,0,7 if self.sidebar_position=="left" else 0,0)
        self.sidebar.setVisible(self.sidebar_visible)
        if self.sidebar_visible:
            width=self.sidebar_width
            other=max(1,self.splitter.width()-width-self.splitter.handleWidth())
            self.splitter.setSizes([width,other] if self.sidebar_position=="left" else [other,width])

    def save_sidebar_preferences(self):
        self.settings.setValue("sidebar_width",self.sidebar_width)
        self.settings.setValue("sidebar_visible",self.sidebar_visible)
        self.settings.setValue("sidebar_position",self.sidebar_position)
        self.settings.sync()
        if self.settings.status()!=enum(C.QSettings,"Status","NoError"):
            self.statusBar().showMessage("Could not persist sidebar preferences",6000)

    def toggle_layout(self):
        self.set_layout("stacked" if self.pane_layout=="side-by-side" else "side-by-side")

    def toggle_sidebar(self):
        focus=W.QApplication.focusWidget();inside=bool(focus and (focus==self.sidebar or self.sidebar.isAncestorOf(focus)))
        self.remember_sidebar_width()
        self.sidebar_visible=not self.sidebar_visible
        self.apply_sidebar_sizes()
        self.sidebar_visibility_action.setChecked(self.sidebar_visible)
        self.save_sidebar_preferences()
        if inside and not self.sidebar_visible:self.search.setFocus()
        elif focus and self.isAncestorOf(focus) and focus.isVisible():focus.setFocus()
        self.notes.adjust_cards();self.notes.doItemsLayout()
        self.ensure_editor_width()

    def toggle_sidebar_position(self):
        self.set_sidebar_position("right" if self.sidebar_position=="left" else "left")

    def set_sidebar_position(self,position):
        if position not in SIDEBAR_POSITIONS:return
        if position==self.sidebar_position:
            self.sidebar_position_actions[position].setChecked(True);return
        self.remember_sidebar_width()
        focus=W.QApplication.focusWidget();scroll=self.notes.verticalScrollBar().value()
        self.sidebar_position=position
        self.splitter.insertWidget(0 if position=="left" else 1,self.sidebar)
        self.apply_sidebar_sizes()
        self.sidebar_position_actions[position].setChecked(True)
        self.save_sidebar_preferences()
        self.notes.adjust_cards();self.notes.doItemsLayout();self.notes.verticalScrollBar().setValue(scroll)
        if focus and self.isAncestorOf(focus) and focus.isVisible():focus.setFocus()
        self.ensure_editor_width()

    def set_layout(self,mode):
        mode=validated_choice(mode,PANE_LAYOUTS,"side-by-side")
        if mode==self.pane_layout:
            self.layout_actions[mode].setChecked(True)
            return
        self.save_pane_settings()
        scroll=self.notes.verticalScrollBar().value()
        focus=W.QApplication.focusWidget()
        # Re-orient in place: no model reload, pending composer submit, or editor reset.
        self.pane_layout=mode
        self.content_splitter.setOrientation(HORIZONTAL if mode=="side-by-side" else VERTICAL)
        self.apply_pane_proportions(pane_proportions(self.settings.value("pane_sizes_"+mode),[40,60]))
        self.layout_actions[mode].setChecked(True)
        self.settings.setValue("pane_layout",mode)
        self.notes.adjust_cards(); self.notes.doItemsLayout()
        self.notes.verticalScrollBar().setValue(scroll)
        if focus and self.isAncestorOf(focus) and focus.isVisible():
            focus.setFocus()
        self.update_edit_commands()

    def set_open_mode(self,mode):
        self.open_mode=validated_choice(mode,OPEN_MODES,"edit")
        self.settings.setValue("open_existing_notes",self.open_mode)
        self.open_mode_actions[self.open_mode].setChecked(True)
        # Choice applies on the next note opening; do not interrupt an active edit.

    def settings_dialog(self):
        dialog=W.QDialog(self); dialog.setWindowTitle("Settings")
        outer=W.QVBoxLayout(dialog);scroll=W.QScrollArea();scroll.setWidgetResizable(True);panel=W.QWidget();root=W.QVBoxLayout(panel);scroll.setWidget(panel);outer.addWidget(scroll);dialog.resize(490,660)
        presentation=W.QGroupBox("Appearance and presentation")
        form=W.QFormLayout(presentation)
        def choice(layout,label,options,current):
            combo=W.QComboBox(); combo.setAccessibleName(label)
            for key,text in options.items(): combo.addItem(text,key)
            combo.setCurrentIndex(max(0,combo.findData(current)))
            layout.addRow(label,combo); return combo
        arrangement=choice(form,"Layout",PANE_LAYOUTS,self.pane_layout)
        startup=choice(form,"Startup screen",STARTUP_SCREENS,self.startup_screen)
        browser=choice(form,"Browser mode",BROWSE_MODES,self.mode)
        opening=choice(form,"Open existing notes in",OPEN_MODES,self.open_mode)
        counts=W.QCheckBox("Show colour counts"); counts.setChecked(self.show_color_counts)
        form.addRow(counts); root.addWidget(presentation)
        colours=W.QGroupBox("Colours"); colours_layout=W.QVBoxLayout(colours)
        manage=W.QPushButton("Manage colours and default…")
        manage.clicked.connect(self.palette_dialog);colours_layout.addWidget(manage);root.addWidget(colours)
        search_group=W.QGroupBox("Search");search_layout=W.QVBoxLayout(search_group)
        history=W.QCheckBox("Remember search history");history.setChecked(self.history_enabled)
        clear=W.QPushButton("Clear search history");clear.clicked.connect(self.clear_search_history)
        search_layout.addWidget(history);search_layout.addWidget(clear);root.addWidget(search_group)
        checks=W.QGroupBox("Checklists"); check_form=W.QFormLayout(checks)
        order=choice(check_form,"Presentation order",CHECKLIST_ORDERS,self.editor.item_order.currentData())
        hide=W.QCheckBox("Hide completed items"); hide.setChecked(self.editor.hide_done.isChecked())
        check_form.addRow(hide); root.addWidget(checks)
        planning=W.QGroupBox("Planning");planning_layout=W.QVBoxLayout(planning)
        include_due=W.QCheckBox("Include notes due today in My Day");include_due.setChecked(self.include_due)
        hide_empty=W.QCheckBox("Hide empty planning collections");hide_empty.setChecked(self.hide_empty)
        hide_notes=W.QCheckBox("Hide completed notes in ordinary browsing");hide_notes.setChecked(self.hide_completed_notes)
        for w in (include_due,hide_empty,hide_notes):planning_layout.addWidget(w)
        root.addWidget(planning)
        reminders=W.QGroupBox("Reminders");reminder_layout=W.QVBoxLayout(reminders)
        notifications=W.QCheckBox("Desktop notifications");notifications.setChecked(self.desktop_notifications)
        reminder_layout.addWidget(notifications);reminder_layout.addWidget(W.QLabel("Reminders operate only while Mosayq Pad is running."));root.addWidget(reminders)
        backup_group=W.QGroupBox("Backups");backup_layout=W.QVBoxLayout(backup_group)
        backup_button=W.QPushButton("Backup Manager…");backup_button.clicked.connect(self.backup_manager)
        backup_layout.addWidget(backup_button);root.addWidget(backup_group)
        buttons=W.QDialogButtonBox(enum(W.QDialogButtonBox,"StandardButton","Ok")|
                                  enum(W.QDialogButtonBox,"StandardButton","Apply")|
                                  enum(W.QDialogButtonBox,"StandardButton","Cancel"))
        def apply():
            changed=(self.include_due,self.hide_empty,self.hide_completed_notes)!=(include_due.isChecked(),hide_empty.isChecked(),hide_notes.isChecked())
            if changed and not self.flush(refresh=False):return False
            self.include_due=include_due.isChecked();self.hide_empty=hide_empty.isChecked();self.hide_completed_notes=hide_notes.isChecked()
            for key,value in (("include_due",self.include_due),("hide_empty",self.hide_empty),("hide_completed",self.hide_completed_notes)):self.settings.setValue("planning/"+key,value)
            if changed:self.refresh(backup_change=False)
            self.set_layout(arrangement.currentData())
            self.startup_screen=startup.currentData();self.settings.setValue("startup_screen",self.startup_screen)
            if browser.currentData()!=self.mode:self.set_view_mode(browser.currentData())
            self.set_open_mode(opening.currentData())
            if counts.isChecked()!=self.show_color_counts:
                self.counts_action.setChecked(counts.isChecked()); self.toggle_color_counts()
            self.editor.item_order.setCurrentIndex(self.editor.item_order.findData(order.currentData()))
            self.editor.hide_done.setChecked(hide.isChecked())
            self.set_history_enabled(history.isChecked())
            self.desktop_notifications=notifications.isChecked()
            self.settings.setValue("desktop_notifications",self.desktop_notifications)
            self.settings.sync();return True
        buttons.button(enum(W.QDialogButtonBox,"StandardButton","Apply")).clicked.connect(apply)
        buttons.accepted.connect(lambda:dialog.accept() if apply() else None)
        buttons.rejected.connect(dialog.reject); outer.addWidget(buttons)
        execute(dialog)

    def clear_search_history(self):
        self.search_history=[]
        self.settings.remove("search_history")
        self.settings.sync()

    def set_history_enabled(self,enabled):
        self.history_enabled=bool(enabled)
        self.settings.setValue("search_history_enabled",self.history_enabled)
        if not self.history_enabled:self.clear_search_history()

    def submit_search(self):
        self.search_group="all"
        if self.filter_changed() and self.history_enabled:
            text=self.search.text().strip()
            if text:
                self.search_history=history_values([text]+self.search_history)
                self.settings.setValue("search_history",self.search_history)
                self.settings.sync()

    def choose_search(self,text):
        self.search_group="all"
        self.search.setText(text)
        self.submit_search()

    def show_history_menu(self):
        menu=W.QMenu(self)
        for term in self.search_history if self.history_enabled else ():
            action=menu.addAction(term.replace("&","&&"))
            action.triggered.connect(lambda checked=False,t=term:self.choose_search(t))
        if not menu.actions():
            action=menu.addAction("No recent searches" if self.history_enabled else "Search history disabled")
            action.setEnabled(False)
        if self.search_history:
            menu.addSeparator()
            menu.addAction("Clear search history",self.clear_search_history)
        (getattr(menu,"exec",None) or menu.exec_)(self.search.mapToGlobal(C.QPoint(0,self.search.height())))

    def palette_dialog(self):
        execute(PaletteDialog(self))

    def sync_colors(self,colors,replacement=None):
        replacement=replacement or {}
        active=self.color_filter.currentData()
        self.colors=dict(colors)
        self.delegate.colors=self.colors
        self.color_filter.blockSignals(True)
        self.color_filter.clear();self.color_filter.addItem("All colours",None)
        for k,(name,swatch) in colors.items():self.color_filter.addItem(icon_color(swatch),name,k)
        self.color_filter.setCurrentIndex(max(0,self.color_filter.findData(replacement.get(active,active))))
        self.color_filter.blockSignals(False)
        color=self.editor.color.currentData()
        self.editor.set_colors(colors,replacement.get(color,color))
        self.default_color=validated_choice(replacement.get(self.default_color,self.default_color),colors,"neutral")
        self.settings.setValue("default_color",self.default_color)

    def apply_catalogue(self,baseline,desired,replacement,default):
        changes=list(baseline.items())!=list(desired.items())
        if default not in desired:return False
        try:
            if changes:
                if not self.flush() or self.journal_blocked:return False
                notes=self.store.all()
                expected={n.id:n.color for n in notes}
                removed=set(baseline)-set(desired)
                lines=[]
                for k in removed:
                    affected=[n for n in notes if n.color==k]
                    if affected:
                        dest=replacement.get(k)
                        if dest not in desired:raise ValueError("Choose replacement for "+baseline[k][0])
                        counts=", ".join(f"{sum(n.state==v for n in affected)} {v}" for v in ("active","archived","trashed"))
                        lines.append(f"{baseline[k][0]} → {desired[dest][0]}: {counts}")
                if lines and not confirm(self,"Reassign colours","Reassign colours without deleting notes?\n"+"\n".join(lines)):
                    return False
                result=self.store.update_palette(baseline,desired,replacement,expected)
                self.sync_colors(result,replacement)
                if self.current:
                    latest=self.store.get(self.current.id)
                    if latest:
                        self.current=latest
                        if self.editing:self.edit_base=latest
                        self.editor.update_meta(latest,update_original=self.editing)
                    elif self.editing and self.edit_base is None:
                        self.current=replace(self.current,color=self.editor.color.currentData())
                        self.editor.update_meta(self.current)
            self.default_color=default
            self.settings.setValue("default_color",default);self.settings.sync()
            self.refresh()
            return True
        except Exception as exc:
            self.error("Colour management failed",exc);return False

    def describe_link(self,key):
        if not self.editor.note:return "Internal note link"
        state,targets=self.store.link_state(self.editor.note,key,self.link_notes)
        if self.editor.note.state=="trashed": return "Internal link · Trash is read-only"
        if state=="bound":return "Linked to "+targets[0].display_title
        if state=="unique":return "Matching note: "+targets[0].display_title
        if state=="ambiguous":return f"{len(targets)} matching notes · choose target"
        if state=="unavailable":return "Linked note unavailable · resolve explicitly"
        return "Missing note · create text note or checklist"

    def links_in_note(self):
        if not self.current or self.current.state=="trashed":return
        found=self.editor.live_links()
        if not found:return
        dialog=W.QDialog(self);dialog.setWindowTitle("Links in note")
        dialog.resize(450,300);root=W.QVBoxLayout(dialog)
        rows=W.QListWidget();root.addWidget(rows,1)
        for key,label in found.items():
            item=W.QListWidgetItem(f"[[{label}]] — "+self.describe_link(key))
            item.setData(ROLE,key);rows.addItem(item)
        buttons=W.QHBoxLayout();root.addLayout(buttons)
        choice=[]
        def select(rebind):
            if rows.currentItem():
                choice.append((rows.currentItem().data(ROLE),rebind));dialog.accept()
        follow=W.QPushButton("Follow");follow.clicked.connect(lambda:select(False));buttons.addWidget(follow)
        rebind=W.QPushButton("Resolve / rebind…");rebind.clicked.connect(lambda:select(True));buttons.addWidget(rebind)
        cancel=W.QPushButton("Cancel");cancel.clicked.connect(dialog.reject);buttons.addWidget(cancel)
        rows.itemDoubleClicked.connect(lambda item:select(False));rows.setCurrentRow(0)
        execute(dialog)
        if choice:self.follow_link(*choice[0])

    def follow_link(self,key,rebind=False):
        if not self.current or self.current.state=="trashed" or self.journal_blocked:return
        if not self.flush() or self.journal_blocked:return
        try:
            source=self.store.get(self.current.id)
            if not source or source.state=="trashed":return
            if self.editing and self.edit_base and (source.state!=self.edit_base.state or editable_fields(source)!=editable_fields(self.edit_base)):
                self.save_failure("Source note changed externally; reopen before following link");return
            label=note_links(source).get(key)
            if label is None:
                self.statusBar().showMessage("Link is no longer present",5000);return
            context=self.navigation_context()
            all_notes=self.store.all()
            created_target=False
            state,candidates=self.store.link_state(source,key,all_notes)
            matches=self.store.link_candidates(key,all_notes)
            expected=(state,tuple(n.id for n in candidates),tuple(n.id for n in matches))
            if state=="bound" and not rebind:
                target=candidates[0]
                # Read-only navigation, no relationship or modification write.
            elif state=="unique" and not rebind:
                source,target=self.store.bind_link(source,key,candidates[0].id,expected=expected)
            else:
                choices=list(candidates)
                if rebind:
                    choices.extend(n for n in matches if n.id not in {c.id for c in choices})
                self.editor.reset_link_cursor()
                resolver=LinkResolver(self,label,state,choices,self.colors,local_date)
                execute(resolver)
                if resolver.choice is None:return
                if resolver.choice[0]=="existing":
                    source,target=self.store.bind_link(source,key,resolver.choice[1],expected=expected,force=rebind)
                else:
                    title,ok=W.QInputDialog.getText(self,"Create linked note","Title",text=label)
                    if not ok:return
                    if not title.strip():
                        self.statusBar().showMessage("No note created: title is empty",5000);return
                    created_target=True
                    source,target=self.store.bind_link(source,key,new_kind=resolver.choice[1],title=title,
                                                       color=self.default_color,expected=expected,force=rebind)
            self.current=source
            if self.editing:self.edit_base=source
            self.editor.update_meta(source)
            target=self.store.get(target.id)
            if not target or target.state=="trashed":return
            if target.id==source.id:
                self.refresh();return
            self.back_stack.append(context);self.back_stack=self.back_stack[-100:]
            self.forward_stack.clear()
            self.open_navigation_context({"id":target.id,"view":"archive" if target.state=="archived" else "folder" if target.folder_id else "all",
                    "tag":target.folder_id if target.state=="active" else None,"search":"","color":None,"sort":self.sort.currentData(),
                    "secondary":self.secondary_sort.currentData(),"scroll":0,"cursor":0,"editor_scroll":0},target)
            if created_target and self.editing:self.focus_new_note()
        except Exception as exc:
            self.error("Cannot follow note link",exc)

    def navigation_context(self):
        return {"id":self.current.id if self.current else None,"view":self.view,"tag":self.tag,
                "search":self.search.text(),"match_group":self.search_group,"color":self.color_filter.currentData(),"sort":self.sort.currentData(),
                "secondary":self.secondary_sort.currentData(),"scroll":self.notes.verticalScrollBar().value(),
                "cursor":self.editor.body.textCursor().position(),"editor_scroll":self.editor_scroll.verticalScrollBar().value(),
                "calendar_day":self.calendar_day,"calendar_archived":self.calendar_archived,
                "calendar_scroll":self.calendar_scroll.verticalScrollBar().value()}

    def update_navigation_actions(self):
        if hasattr(self,"back_action"):
            available={n.id for n in self.link_notes if n.state!="trashed"}
            self.back_action.setEnabled(any(c["id"] in available for c in self.back_stack))
            self.forward_action.setEnabled(any(c["id"] in available for c in self.forward_stack))

    def open_navigation_context(self,context,target):
        if self.editing:self.end_edit()
        self.view=context["view"];self.tag=context["tag"]
        if self.view=="calendar":
            self.calendar_day=context.get("calendar_day",today())
            self.calendar_archived=context.get("calendar_archived",False)
        elif (target.state=="archived" and self.view!="archive") or (target.state=="active" and self.view in ("archive","trash")):
            self.view="archive" if target.state=="archived" else "all";self.tag=None
            if context["view"] in ("folder","unfiled"):context=dict(context,search="",color=None)
        if context["view"] in PLANNING_VIEWS and not planning_match(target,context["view"],local_day()):
            self.view,self.tag=("archive",None) if target.state=="archived" else ("folder",target.folder_id) if target.folder_id else ("all",None)
            context=dict(context,search="",color=None)
        if self.view in ("folder","unfiled"):
            valid=(self.tag in self.store.folders and self.tag==target.folder_id) if self.view=="folder" else target.folder_id is None
            if not valid:
                self.view,self.tag=("folder",target.folder_id) if target.folder_id else ("all",None)
                context=dict(context,search="",color=None)
        self.search_timer.stop()
        for combo,value in ((self.color_filter,context["color"]),(self.sort,context["sort"]),(self.secondary_sort,context["secondary"])):
            combo.blockSignals(True);combo.setCurrentIndex(max(0,combo.findData(value)));combo.blockSignals(False)
        self.applied_sort=self.sort.currentData();self.applied_secondary=self.secondary_sort.currentData()
        self.secondary_sort.setVisible(self.applied_sort=="color")
        self.settings.setValue("sort",self.applied_sort);self.settings.setValue("secondary_sort",self.applied_secondary)
        self.search.blockSignals(True);self.search.setText(context["search"]);self.search.blockSignals(False)
        self.match_query=context["search"];self.search_group=validated_choice(context.get("match_group"),matches.TYPES,"all")
        if self.search_group!="all" and self.search_group not in matches.summarize(target,self.match_query).kinds:self.search_group="all"
        if self.view in ("folder","unfiled",*PLANNING_VIEWS) and target.id not in {n.id for n in self.store.query(self.view,self.search.text(),self.tag,color=self.color_filter.currentData())}:
            self.search.blockSignals(True);self.search.clear();self.search.blockSignals(False)
            self.color_filter.blockSignals(True);self.color_filter.setCurrentIndex(0);self.color_filter.blockSignals(False)
        self.show_note(target)
        self.refresh()
        self.notes.verticalScrollBar().setValue(context["scroll"])
        if self.view=="calendar":self.calendar_scroll.verticalScrollBar().setValue(context.get("calendar_scroll",0))
        if target.kind=="text":
            cursor=self.editor.body.textCursor()
            cursor.setPosition(min(context["cursor"],max(0,self.editor.body.document().characterCount()-1)))
            self.editor.body.setTextCursor(cursor)
        self.editor_scroll.verticalScrollBar().setValue(context["editor_scroll"])
        self.update_navigation_actions()

    def navigate_history(self,forward):
        origin=self.forward_stack if forward else self.back_stack
        destination=self.back_stack if forward else self.forward_stack
        if not origin or not self.flush(refresh=False) or self.journal_blocked:return
        current=self.navigation_context()
        while origin:
            context=origin.pop()
            target=self.store.get(context["id"]) if context["id"] else None
            if not target or target.state=="trashed":continue
            if current["id"]:destination.append(current);del destination[:-100]
            self.open_navigation_context(context,target)
            break
        self.update_navigation_actions()

    def step_note(self,delta):
        # Preserve the visible traversal order even if saving changes the
        # modified-time sort. At the boundary leave the editor alone.
        ids=self.visible_note_ids()
        if not ids:return
        anchor=self.current.id if self.current else None
        if anchor in ids:
            index=ids.index(anchor)
            candidates=ids[index+1:] if delta>0 else list(reversed(ids[:index]))
        else:candidates=ids if delta>0 else list(reversed(ids))
        if not candidates or not self.prepare_leave():return
        if self.search_timer.isActive():self.search_timer.stop()
        self.refresh(clear_hidden=True)
        visible=set(self.visible_note_ids())
        target=next((i for i in candidates if i in visible),None)
        if target:self.select_visible_id(target)

    def cycle_pane(self,delta):
        focused=W.QApplication.focusWidget()
        panes=[]
        if self.sidebar.isVisible():panes.append((self.sidebar,self.nav))
        if self.notes.isVisible():panes.append((self.notes,self.notes))
        elif self.calendar_scroll.isVisible():panes.append((self.calendar_scroll,self.calendar.table))
        if self.editor_pages.currentIndex()==1 and self.editor.isVisible():
            target=self.editor.body if self.current and self.current.kind=="text" else self.editor.item_input if self.editing else self.editor.checks
            panes.append((self.editor,target))
        if not panes:return
        current=next((i for i,(owner,_) in enumerate(panes) if focused is owner or focused and owner.isAncestorOf(focused)),None)
        index=(current+delta)%len(panes) if current is not None else (0 if delta>0 else len(panes)-1)
        panes[index][1].setFocus()

    def focus_appmenu(self):
        bar=self.menuBar();bar.setFocus(q("FocusReason","ShortcutFocusReason"))
        if bar.actions():bar.setActiveAction(bar.actions()[0])

    def focus_search(self):
        self.search.setFocus()
        self.search.selectAll()

    def set_view_mode(self,mode,refresh=True):
        # Keep the existing bool API and legacy setting readable by 0.0.3.
        mode = ("grid" if mode else "details") if isinstance(mode,bool) else mode
        mode = mode if mode in BROWSE_MODES else "grid"
        scroll=self.notes.verticalScrollBar().value()
        self.mode = mode
        self.grid = mode in ("grid","large-grid")
        self.browse_mode.blockSignals(True)
        self.browse_mode.setCurrentIndex(self.browse_mode.findData(mode))
        self.browse_mode.blockSignals(False)
        self.apply_browser_mode()
        self.settings.setValue("browse_mode",mode)
        self.settings.setValue("view","grid" if self.grid else "list")
        if hasattr(self,"mode_actions"):
            self.mode_actions[mode].setChecked(True)
        self.update_sort_controls()
        if refresh:
            self.refresh()
            self.notes.doItemsLayout()
            self.notes.verticalScrollBar().setValue(scroll)

    def apply_browser_mode(self):
        """Calendar agenda uses compact rows without changing browse preference."""
        calendar=self.view=="calendar"
        mode="list" if calendar else self.mode
        grid=mode in ("grid","large-grid")
        if calendar!=self.calendar_active:
            # One live note list, moved into a scrollable calendar/agenda
            # surface only while Calendar is active. Small stacked panes
            # scroll rather than compressing or overlapping the month.
            self.calendar_active=calendar
            if calendar:
                self.browse_layout.removeWidget(self.browser_pages)
                self.browser_pages.setMinimumHeight(120)
                self.calendar_layout.addWidget(self.browser_pages,1)
            else:
                self.calendar_layout.removeWidget(self.browser_pages)
                self.browser_pages.setMinimumHeight(0)
                self.browse_layout.addWidget(self.browser_pages,1)
            self.browser_pages.show()
        self.calendar_scroll.setVisible(calendar)
        self.browse_mode.setVisible(not calendar)
        self.mode_button.setVisible(not calendar)
        self.count.setVisible(not calendar)
        if hasattr(self,"mode_actions"):
            for action in self.mode_actions.values():action.setVisible(not calendar)
            self.display_menu.menuAction().setVisible(not calendar)
        self.delegate.calendar=calendar
        self.delegate.reminders=self.view=="reminders"
        if self.notes.mode==mode and self.notes.grid_mode==grid and self.delegate.mode==mode and getattr(self,"_browser_mode_initialized",False):return
        self._browser_mode_initialized=True
        self.delegate.mode=mode;self.notes.mode=mode
        self.notes.blockSignals(True)
        self.notes.setViewMode(enum(W.QListView,"ViewMode","IconMode" if grid else "ListMode"))
        self.notes.setWrapping(grid);self.notes.grid_mode=grid
        if grid:self.notes.adjust_cards()
        else:self.notes.setGridSize(C.QSize())
        self.notes.setFlow(enum(W.QListView,"Flow","LeftToRight" if grid else "TopToBottom"))
        self.notes.setResizeMode(enum(W.QListView,"ResizeMode","Adjust"))
        self.notes.blockSignals(False)

    def sort_changed(self,*args):
        if not self.flush(refresh=False):
            for combo,key in ((self.sort,self.applied_sort),(self.secondary_sort,self.applied_secondary)):
                combo.blockSignals(True)
                combo.setCurrentIndex(combo.findData(key))
                combo.blockSignals(False)
            self.update_sort_controls()
            return
        self.applied_sort=self.sort.currentData()
        self.applied_secondary=self.secondary_sort.currentData()
        self.secondary_sort.setVisible(self.applied_sort=="color")
        self.settings.setValue("sort",self.applied_sort)
        self.settings.setValue("secondary_sort",self.applied_secondary)
        self.refresh()

    def toggle_color_counts(self):
        self.show_color_counts=self.counts_action.isChecked()
        self.settings.setValue("show_color_counts",self.show_color_counts)
        self.refresh()

    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type() in (enum(C.QEvent,"Type","PaletteChange"),enum(C.QEvent,"Type","ApplicationPaletteChange"),
                            enum(C.QEvent,"Type","StyleChange")):
            self.schedule_native_appearance()

    def schedule_native_appearance(self,*args):
        # Coalesce events until the new inherited palette has propagated.
        if hasattr(self,"_appearance_timer"):self._appearance_timer.start(0)

    def on_palette_changed(self):
        self.notes.viewport().update()
        self.calendar.table.viewport().update()
        self.editor.apply_note_colour()
        self.editor.refresh_links()

    @staticmethod
    def section_for_category(key):
        view=key[0]
        if view in ("all","pinned","checklists"):return "notes"
        if view in ("folder","unfiled"):return "folders"
        if view=="tag":return "tags"
        if view in ("archive","trash"):return "storage"
        return "planning"

    def set_section_expanded(self,section,expanded):
        if section not in SECTIONS:return
        if expanded:self.collapsed_sections.discard(section)
        else:self.collapsed_sections.add(section)
        self.settings.setValue("sidebar/collapsed_sections",sorted(self.collapsed_sections))
        self.apply_sidebar_sections()

    def sidebar_header_clicked(self,item):
        if item and item.data(NAV_HEADER):
            section=item.data(NAV_SECTION)
            self.set_section_expanded(section,section in self.collapsed_sections)

    def apply_sidebar_sections(self):
        self.nav.blockSignals(True)
        for i in range(self.nav.count()):
            item=self.nav.item(i);section=item.data(NAV_SECTION)
            collapsed=section in self.collapsed_sections
            if item.data(NAV_HEADER):
                item.setData(NAV_COLLAPSED,collapsed)
                item.setData(q("ItemDataRole","AccessibleTextRole"),
                             SECTION_LABELS[section]+(" · collapsed" if collapsed else " · expanded"))
            else:item.setHidden(collapsed)
        self.nav.blockSignals(False)
        self.nav.viewport().update()
        if hasattr(self,"section_actions"):
            for key,a in self.section_actions.items():a.setChecked(key not in self.collapsed_sections)

    def category_entries(self):
        # Collapse is presentation-only: the same eligible categories remain
        # reachable through Navigate and Ctrl+Tab, expanding the destination.
        return [(tuple(item.data(ROLE)),item.text()) for i in range(self.nav.count())
                if (item:=self.nav.item(i)).data(ROLE) is not None and item.flags()&ITEM_SELECT]

    def sync_category_menu(self):
        if not hasattr(self,"categories_menu"):return
        entries=self.category_entries()
        groups,attrs=self.store.folder_details
        entries=[(key,(groups[attrs[key[1]]["group_id"]]+" / "+label.strip()) if key[0]=="folder" and attrs.get(key[1],{}).get("group_id") else label) for key,label in entries]
        present={k for k,_ in entries}
        entries.extend((k,label) for k,label in getattr(self,"hidden_categories",[]) if k not in present)
        signature=tuple(entries)
        menus=self.category_sections
        if signature!=self.category_signature and not any(m.isVisible() for m in (self.categories_menu,*menus.values())):
            keys={k for k,_ in entries}
            for key in set(self.category_actions)-keys:
                action=self.category_actions.pop(key);self.category_group.removeAction(action)
                for menu in menus.values():menu.removeAction(action)
                action.deleteLater()
            for key,label in entries:
                parent=menus[self.section_for_category(key)]
                action=self.category_actions.get(key)
                if action is None:
                    action=QAction(parent);action.setCheckable(True);self.category_group.addAction(action)
                    action.triggered.connect(lambda checked=False,k=key:self.choose_category(k))
                    self.category_actions[key]=action
                action.setText(label.strip().replace("&","&&"))
                parent.removeAction(action);parent.addAction(action)
            for menu in menus.values():menu.setEnabled(bool(menu.actions()))
            self.category_signature=signature
        active=(self.view,self.tag)
        for key,action in self.category_actions.items():action.setChecked(key==active)
        self.previous_category_action.setEnabled(len(self.category_entries())>1)
        self.next_category_action.setEnabled(len(self.category_entries())>1)

    def choose_category(self,key):
        if key==(self.view,self.tag):
            section=self.section_for_category(key)
            if section in self.collapsed_sections:self.set_section_expanded(section,True)
            self.sync_category_menu();return
        if key not in {k for k,_ in self.category_entries()+getattr(self,"hidden_categories",[])}:
            self.sync_category_menu();return
        self.select_view(*key)
        self.sync_category_menu()

    def cycle_category(self,delta):
        entries=[k for k,_ in self.category_entries()]
        if not entries:return
        current=(self.view,self.tag)
        index=entries.index(current) if current in entries else (-1 if delta>0 else 0)
        self.choose_category(entries[(index+delta)%len(entries)])

    def refresh_sidebar(self,notes=None,day=None):
        day=day or local_day()
        notes=self.store.all() if notes is None else notes
        self.nav.blockSignals(True)
        self.nav.clear()
        height=max(23,self.nav.fontMetrics().height()+7)
        planning_counts={k:sum(planning_match(n,k,day,self.include_due) for n in notes) for k in PLANNING_VIEWS}
        planning_counts["completed"]=sum(n.state=="active" and n.completed for n in notes)
        self.hidden_categories=[]

        def add(label,section,key=None,count=None,indent=0,header=False,group=None,icon=None,legacy=None):
            # Keep canonical text and selection data intact; draw separate count
            # and label columns with native palette and item background.
            text=legacy if legacy is not None else label+(f" ({count})" if count is not None else "")
            item=W.QListWidgetItem(text)
            item.setData(NAV_SECTION,section);item.setData(NAV_LABEL,label)
            item.setData(NAV_HEADER,header);item.setData(NAV_INDENT,indent)
            if count is not None:item.setData(NAV_COUNT,count)
            if header or group is not None:
                item.setFlags(ITEM_ENABLED)
                f=item.font();f.setBold(True);item.setFont(f)
            if key is not None:item.setData(ROLE,key)
            if group is not None:item.setData(MATCH_ROLE,group)
            if icon is not None:item.setIcon(icon)
            item.setSizeHint(C.QSize(90,height+(2 if header else 0)))
            item.setToolTip("<span>"+html.escape(label+(f" — {count} notes" if count is not None else ""))+"</span>")
            self.nav.addItem(item)
            if key==(self.view,self.tag):self.nav.setCurrentItem(item)
            return item

        def header(section):add(SECTION_LABELS[section],section,header=True)
        def category(label,key,section):
            if self.hide_empty and key in planning_counts and not planning_counts[key] and (key,None)!=(self.view,self.tag):
                self.hidden_categories.append(((key,None),f"{label} (0)"));return
            count=planning_counts.get(key)
            add(label,section,(key,None),count,indent=14,
                legacy=(label if key=="completed" else None))

        header("notes")
        for label,key in (("All notes","all"),("Pinned","pinned"),("Checklists","checklists")):category(label,key,"notes")
        header("planning")
        for label,key in [(label,key) for key,label in PLANNING_VIEWS.items()]+[("Calendar","calendar"),("Reminders","reminders"),("Completed","completed")]:
            category(label,key,"planning")
        header("folders")
        folders=self.store.folders
        counts={None:0,**{k:0 for k in folders}}
        for n in notes:
            if n.state=="active" and n.folder_id in counts:counts[n.folder_id]+=1
        groups,attributes=self.store.folder_details
        add("Unfiled","folders",("unfiled",None),counts[None],indent=14)
        for ident,name in sorted(((k,v) for k,v in folders.items() if attributes[k]["group_id"] is None),key=lambda kv:(folder_key(kv[1]),kv[0])):
            add(name,"folders",("folder",ident),counts[ident],indent=14,icon=self.folder_icon(attributes[ident]["icon"]))
        for group,name in sorted(groups.items(),key=lambda kv:(folder_key(kv[1]),kv[0])):
            members=sorted(((k,v) for k,v in folders.items() if attributes[k]["group_id"]==group),key=lambda kv:(folder_key(kv[1]),kv[0]))
            add(name,"folders",count=sum(counts[k] for k,_ in members),indent=14,group=group)
            for ident,label in members:
                add(label,"folders",("folder",ident),counts[ident],indent=26,
                    icon=self.folder_icon(attributes[ident]["icon"]),legacy="    "+label+f" ({counts[ident]})")
        tags=self.store.tags(notes)
        if tags:
            header("tags")
            for tag in tags:add(tag,"tags",("tag",tag),indent=14)
        header("storage")
        category("Archive","archive","storage");category("Trash","trash","storage")
        self.nav.blockSignals(False)
        self.apply_sidebar_sections()
        can_empty=self.view=="trash" and any(n.state=="trashed" for n in notes)
        self.empty_trash_btn.setVisible(can_empty)
        if hasattr(self,"empty_trash_action"):
            self.empty_trash_action.setEnabled(can_empty and not self.journal_blocked)
            self.empty_trash_action.setVisible(self.view=="trash")
        self.sync_category_menu()

    def change_match_group(self,*_):
        requested=self.match_type.currentData()
        if requested not in matches.TYPES or requested==self.search_group:return
        self.search_group=requested
        if self.filter_changed():self.editor.clear_search_hit()

    def update_match_selector(self,base,color):
        self.match_type.blockSignals(True)
        if matches.terms(self.search.text()):
            count={key:0 for key in matches.TYPES}
            for n in base:
                if color is not None and n.color!=color:continue
                if self.view=="calendar" and not occurs_on(date.fromisoformat(n.calendar_date),n.calendar_repeat,date.fromisoformat(self.calendar_day)):continue
                count["all"]+=1
                for kind in self.match_summaries[n.id].kinds:count[kind]+=1
            for i,(key,label) in enumerate(matches.TYPES.items()):self.match_type.setItemText(i,f"{label} ({count[key]})")
            self.match_type.setCurrentIndex(max(0,self.match_type.findData(self.search_group)))
            self.match_type.show()
        else:
            self.match_type.setCurrentIndex(0);self.match_type.hide()
        self.match_type.blockSignals(False)

    def build_match_summaries(self,base,query):
        if query!=self._summary_query:
            self._summary_query=query;self._summary_cache={}
        if not matches.terms(query):
            self.match_summaries={};self._summary_cache={};return
        fresh={}
        # Compare only search-visible content; metadata-only changes do not
        # invalidate the presentation cache. Keep current results only.
        for n in base:
            key=(n.title,n.body,tuple((i["id"],i["text"],i["done"]) for i in n.items),tuple(n.tags))
            old=self._summary_cache.get(n.id)
            fresh[n.id]=old if old and old[0]==key else (key,matches.summarize(n,query))
        self._summary_cache=fresh
        self.match_summaries={ident:value[1] for ident,value in fresh.items()}

    def filter_changed(self,*args):
        if self.selection_busy:
            return False
        self.search_timer.stop()
        if self.flush(refresh=False):
            if self.editing and self.edit_base is None:
                self.end_edit()
            self.refresh(clear_hidden=True)
            return self.applied_filters==(self.search.text(),self.color_filter.currentData())
        else:
            self.search.blockSignals(True)
            self.color_filter.blockSignals(True)
            self.search.setText(self.applied_filters[0])
            self.color_filter.setCurrentIndex(self.color_filter.findData(self.applied_filters[1]))
            self.search_group=self.applied_match_group
            self.match_query=self.applied_filters[0]
            self.match_type.blockSignals(True)
            self.match_type.setCurrentIndex(max(0,self.match_type.findData(self.search_group)))
            self.match_type.blockSignals(False)
            self.search.blockSignals(False)
            self.color_filter.blockSignals(False)
            return False

    def refresh(self,*args,clear_hidden=False,all_notes=None,day=None,backup_change=True):
        if backup_change and hasattr(self,"backups"):self.backups.changed()
        day=day or local_day()
        try:
            all_notes = self.store.all() if all_notes is None else all_notes
            self.planning_day=day
            self.delegate.planning_day=day;self.delegate.include_due=self.include_due
            self.editor.planning_day=day;self.editor.include_due=self.include_due
            self.editor.update_planning_display()
            self.link_notes=all_notes
            if self.view=="folder" and self.tag not in self.store.folders:
                self.view,self.tag="all",None
            if hasattr(self,"due_button"):self.present_due(self.store.due(notes=all_notes))
            colors=self.store.palette
            if list(colors.items())!=list(self.colors.items()):self.sync_colors(colors)
            base = self.store.query(self.view,self.search.text(),self.tag,self.sort.currentData(),
                                    notes=all_notes,secondary=self.secondary_sort.currentData(),include_archived=self.calendar_archived,day=day,include_due=self.include_due,hide_completed=self.hide_completed_notes,reverse=self.reverse_sort and self.view!="reminders")
            color=self.color_filter.currentData()
            text=self.search.text()
            if text!=self.match_query:
                self.search_group="all";self.match_query=text
                self.editor.clear_search_hit()
            searching=bool(matches.terms(text))
            if not searching:self.search_group="all";self.editor.clear_search_hit()
            self.build_match_summaries(base,text)
            self.update_match_selector(base,color)
            if searching and self.search_group!="all":
                base=[n for n in base if self.search_group in self.match_summaries[n.id].kinds]
            self.delegate.search_active=searching;self.delegate.search_group=self.search_group
            query=[n for n in base if color is None or n.color==color]
            self.apply_browser_mode()
            if self.view=="calendar":
                self.calendar.render(self.calendar_day,query,self.colors,self.calendar_archived)
                query=self.calendar.grouped.get(self.calendar_day,[])
                self.blank_list.setText("No notes for this day.")
            else:self.blank_list.setText("No notes in this view.")
            self.refresh_sidebar(all_notes,day=day)
            counts=self.store.color_counts(base)
            self.color_filter.blockSignals(True)
            for i,(label,count) in enumerate([("All colours",len(base))]+
                                              [(self.colors[k][0],v) for k,v in counts.items()]):
                self.color_filter.setItemText(i, f"{label} ({count})" if self.show_color_counts else label)
            self.color_filter.blockSignals(False)
            self.applied_filters=(self.search.text(),color)
            self.applied_match_group=self.search_group
        except Exception:
            self.statusBar().showMessage("Cannot read notes. Data retained; restore a backup into a new directory.",10000)
            return
        visible={n.id for n in query}
        self.selected_ids.intersection_update(visible)
        outside=bool(self.current and self.current.id not in visible)
        if outside and clear_hidden:
            # Explicit filters have already flushed the active draft. Keep the
            # same editor, undo stack and Find state if the note still matches.
            if self.editing and not self.dirty:
                self.end_edit()
                self.selected_ids.intersection_update(visible)
            if not self.editing:
                self.current=None
                outside=False
        self.editor.outside.setText("Outside selected day or filter" if self.view in ("calendar","my_day") else "Outside current filter")
        self.editor.outside.setVisible(outside and (not (self.editing and self.edit_base is None) or
            (self.view=="my_day" and self.current and self.current.my_day_date!=day)))
        self.notes.blockSignals(True)
        scroll = self.notes.verticalScrollBar().value()
        anchor=self.notes.currentItem()
        anchor_id=anchor.data(ROLE).id if anchor and isinstance(anchor.data(ROLE),Note) else None
        self.notes.clear()
        sections=self.grouped_rows(query,day)
        self.notes.setUniformItemSizes(not any(label is not None for label,_ in sections))
        for label,rows in sections:
            if label is not None:
                header=W.QListWidgetItem(f"{label} ({len(rows)})");header.setFlags(ITEM_ENABLED)
                f=header.font();f.setBold(True);header.setFont(f);self.notes.addItem(header)
            for n in rows:
                self.add_note_row(n,anchor_id,day)
        self.notes.blockSignals(False)
        self.notes.adjust_cards()
        self.notes.doItemsLayout()
        self.notes.verticalScrollBar().setValue(scroll)
        self.browser_pages.setCurrentIndex(0 if query else 1)
        self.sync_editor(keep_outside=outside)
        self.editor.refresh_links()
        self.update_navigation_actions()
        titles = {"all":"All notes","pinned":"Pinned","checklists":"Checklists","calendar":"Calendar","reminders":"Reminders","completed":"Completed","archive":"Archive","trash":"Trash",**PLANNING_VIEWS}
        self.view_title.setTextFormat(q("TextFormat","PlainText"))
        self.view_title.setText(self.tag if self.view=="tag" else self.store.folders[self.tag] if self.view=="folder" else "Unfiled" if self.view=="unfiled" else titles[self.view])
        self.view_title.setToolTip(html.escape(self.view_title.text()) if self.view in ("folder","unfiled") else "")

    def add_note_row(self,n,anchor_id,day):
            item=W.QListWidgetItem()
            item.setData(ROLE,n)
            item.setText(n.display_title)
            status="Completed" if n.completed else "Incomplete"
            if n.kind=="checklist": status+=f" · {n.progress[0]} of {n.progress[1]} items checked"
            if n.important:status+=" · Important"
            if planning_match(n,"my_day",day,self.include_due):status+=" · My Day"+(" (due today)" if self.include_due and n.due_date==day else "")
            if n.due_date:status+=" · "+deadline_label(n,day)
            if self.view=="calendar":
                status+=" · "+self.colors[n.color][0]+(" · Archived" if n.state=="archived" else " · Active")
                if n.calendar_repeat is not None:status+=" · "+repeat_label(n.calendar_repeat)+" from "+n.calendar_date
            if n.reminder:status+=" · "+reminder_label(n)
            summary=self.match_summaries.get(n.id)
            excerpt=summary.excerpt(self.search_group) if summary else None
            if excerpt:
                item.setData(MATCH_ROLE,summary)
                detail="Matches: "+", ".join(matches.TYPES[k] for k in summary.kinds)
                context=excerpt.label+": "+excerpt.text
                item.setData(q("ItemDataRole","AccessibleTextRole"),n.display_title+" · "+status+" · "+detail+" · "+context)
                item.setToolTip("<pre>"+html.escape(n.display_title+"\n"+status+"\n"+detail+"\n"+context)+"</pre>")
            else:
                item.setData(q("ItemDataRole","AccessibleTextRole"),n.display_title+" · "+status)
                item.setToolTip("<pre>"+html.escape(n.display_title+"\n"+status+"\n"+n.preview[:800])+"</pre>")
            self.notes.addItem(item)
            if n.id in self.selected_ids:
                item.setSelected(True)
            if n.id==anchor_id or (anchor_id not in self.selected_ids and n.id in self.selected_ids and
                                   (self.notes.currentItem() is None or not isinstance(self.notes.currentItem().data(ROLE),Note) or self.notes.currentItem().data(ROLE).id not in self.selected_ids)):
                self.notes.setCurrentItem(item,enum(C.QItemSelectionModel,"SelectionFlag","NoUpdate"))
    def presentation_changed(self,*_):
        if not self.flush(refresh=False):
            for w,value in ((self.group_choice,self.group_by),(self.reverse_choice,self.reverse_sort)):
                w.blockSignals(True)
                if w is self.group_choice:w.setCurrentIndex(w.findData(value))
                else:w.setChecked(value)
                w.blockSignals(False)
            self.update_sort_controls()
            return
        self.group_by=self.group_choice.currentData();self.reverse_sort=self.reverse_choice.isChecked()
        self.settings.setValue("planning/group_by",self.group_by);self.settings.setValue("planning/reverse",self.reverse_sort)
        self.refresh(backup_change=False)

    def grouped_rows(self,notes,day):
        available=self.mode in ("list","details") and self.view not in ("calendar","reminders","archive","trash")
        self.group_choice.setEnabled(available);self.reverse_choice.setEnabled(self.view!="reminders")
        parts=[]
        if self.group_by!="none":
            parts.append(self.group_choice.currentText() if available else "Grouping paused in this view")
        if self.reverse_sort and self.view!="reminders":parts.append("Reverse order")
        if self.sort.currentData()=="color":parts.append(self.secondary_sort.currentText())
        self.group_status.setText(" · ".join(parts))
        self.update_sort_controls()
        self.group_status.setVisible(bool(self.group_status.text()))
        if not available or self.group_by=="none":return [(None,notes)]
        folders=self.store.folders;groups,attrs=self.store.folder_details;palette=list(self.colors)
        buckets={}
        for n in notes:
            if n.pinned:key=(-1,"Pinned","")
            elif self.group_by=="color":key=(palette.index(n.color),self.colors[n.color][0],"")
            elif self.group_by=="folder":
                name=folders.get(n.folder_id,"Unfiled");a=attrs.get(n.folder_id,{})
                label=(groups[a["group_id"]]+" / " if a.get("group_id") else "")+name
                key=(0,label,n.folder_id or "")
            else:
                d=n.due_date;tomorrow=(date.fromisoformat(day)+timedelta(days=1)).isoformat() if day!=date.max.isoformat() else None
                key=((5,"Completed") if n.completed and d else (4,"No due date") if not d else (0,"Overdue") if d<day else (1,"Today") if d==day else (2,"Tomorrow") if d==tomorrow else (3,"Later"))+("",)
            buckets.setdefault(key,[]).append(n)
        return [(k[1],buckets[k]) for k in sorted(buckets,key=lambda k:(k[0],k[1].casefold(),k[1],k[2]))]

    def restore_selection(self):
        self.notes.blockSignals(True)
        for i in range(self.notes.count()):
            item=self.notes.item(i)
            if isinstance(item.data(ROLE),Note):item.setSelected(item.data(ROLE).id in self.selected_ids)
        anchor=self.notes.currentItem()
        if self.selected_ids and (anchor is None or not isinstance(anchor.data(ROLE),Note) or anchor.data(ROLE).id not in self.selected_ids):
            for item in self.notes.selectedItems():
                self.notes.setCurrentItem(item,enum(C.QItemSelectionModel,"SelectionFlag","NoUpdate"))
                break
        self.notes.blockSignals(False)

    def sync_editor(self,keep_outside=False):
        if self.editing:
            self.editor_pages.setCurrentIndex(1)
            self.update_actions()
            return
        selected=self.selected_notes()
        if len(selected)>1:
            self.current=None
            self.dirty=False
            self.editor_pages.setCurrentIndex(2)
        elif len(selected)==1:
            target=selected[0]
            if not self.current or self.current.id!=target.id:
                self.show_note(self.store.get(target.id) or target)
            else:
                if self.current != target:
                    self.show_note(target,opening=False)
                self.editor_pages.setCurrentIndex(1)
        elif keep_outside and self.current:
            self.editor_pages.setCurrentIndex(1)
        else:
            self.current=None
            self.dirty=False
            self.editor_pages.setCurrentIndex(0)
        self.update_actions()

    def clear_selection(self):
        self.notes.clearSelection()

    def selection_changed(self):
        if self.selection_busy:
            return
        target={item.data(ROLE).id for item in self.notes.selectedItems() if isinstance(item.data(ROLE),Note)}
        if target==self.selected_ids:
            return
        self.selection_busy=True
        try:
            dirty=self.dirty
            if not self.prepare_leave():
                self.restore_selection()
                return
            self.selected_ids=target
            if dirty:
                self.refresh(clear_hidden=True)
            else:
                self.sync_editor()
            if len(target)==1 and self.notes.hasFocus() and not (W.QApplication.keyboardModifiers() & (q("KeyboardModifier","ControlModifier")|q("KeyboardModifier","ShiftModifier"))):
                self.reveal_first_search_match()
        except Exception as exc:
            self.error("Cannot open selection",exc)
            self.refresh()
        finally:
            self.selection_busy=False

    def live_search_note(self):
        n=self.current
        if not n or not self.editor.note or self.editor.note.id!=n.id:return None
        if not self.editing:
            return replace(n,body=self.editor.body_text(),items=self.editor.items)
        raw=self.editor.title.text()
        try:tags=decode_tags(self.editor.tags.text())
        except (ValueError,csv.Error):tags=n.tags
        return replace(n,title=raw,body=self.editor.body_text(),items=self.editor.items,tags=tags)

    def activate_search_result(self,item):
        if (item and isinstance(item.data(ROLE),Note) and self.current and item.data(ROLE).id==self.current.id and len(self.selected_ids)==1
                and not (W.QApplication.keyboardModifiers() & (q("KeyboardModifier","ControlModifier")|q("KeyboardModifier","ShiftModifier")))):
            self.reveal_first_search_match()

    def reveal_match(self,hit):
        if not self.current:return False
        live=self.live_search_note()
        if not live:return False
        if hit.kind=="title" and not self.editor.title.text().strip():
            # An automatic title is not a stored editable title.
            alternate=next(matches.iter_hits(live,hit.term,"item" if live.kind=="checklist" else "body"),None)
            if alternate is None:return False
            hit=alternate
        if self.editor.reveal_search_hit(hit):return True
        self.statusBar().showMessage("Search match no longer available",4000)
        return False

    def reveal_first_search_match(self):
        if not self.current or len(self.selected_ids)!=1 or self.journal_blocked or self.current.id not in self.match_summaries:return False
        live=self.live_search_note()
        if not live:return False
        hit=next(matches.iter_hits(live,self.search.text(),self.search_group),None)
        if hit is None:return False
        return self.reveal_match(hit)

    def choose_search_match(self):
        if not self.current or len(self.selected_ids)!=1 or self.current.id not in self.match_summaries or self.journal_blocked:return
        ident=self.current.id;query=self.search.text();live=self.live_search_note()
        if live is None:return
        dialog=W.QDialog(self);dialog.setWindowTitle("Go to Search Match")
        layout=W.QVBoxLayout(dialog)
        group=W.QComboBox()
        for key,label in matches.TYPES.items():group.addItem(label,key)
        group.setCurrentIndex(max(0,group.findData(self.search_group)));layout.addWidget(group)
        listing=W.QListWidget();listing.setWordWrap(True);layout.addWidget(listing,1)
        row=W.QHBoxLayout();prev=W.QPushButton("Previous");nxt=W.QPushButton("Next");page_label=W.QLabel()
        row.addWidget(prev);row.addWidget(nxt);row.addWidget(page_label,1);layout.addLayout(row)
        buttons=W.QDialogButtonBox(enum(W.QDialogButtonBox,"StandardButton","Ok")|enum(W.QDialogButtonBox,"StandardButton","Cancel"))
        layout.addWidget(buttons);offset=0;page=[]
        def populate(delta=0):
            nonlocal offset,page
            offset=max(0,offset+delta*60)
            page,more=matches.choices(live,query,group.currentData(),offset)
            listing.clear()
            for hit in page:
                excerpt=matches.snippet(hit,matches.terms(query),180)
                listing.addItem(excerpt.label+": "+excerpt.text)
            if page:listing.setCurrentRow(0)
            prev.setEnabled(offset>0);nxt.setEnabled(more)
            page_label.setText(f"{offset+1}–{offset+len(page)}" if page else "No matches")
            buttons.button(enum(W.QDialogButtonBox,"StandardButton","Ok")).setEnabled(bool(page))
        def regroup():
            nonlocal offset
            offset=0;populate()
        group.currentIndexChanged.connect(regroup);prev.clicked.connect(lambda:populate(-1));nxt.clicked.connect(lambda:populate(1))
        buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject)
        listing.itemDoubleClicked.connect(lambda *_:dialog.accept())
        dialog.resize(550,430);populate()
        if not execute(dialog) or not self.current or self.current.id!=ident or self.search.text()!=query:return
        i=listing.currentRow()
        if not 0<=i<len(page):return
        chosen=page[i];current=self.live_search_note()
        if current is None:return
        # Exact source and span revalidation; refuse changed/missing hits.
        for hit in matches.iter_hits(current,query,chosen.kind):
            if hit==chosen:self.reveal_match(hit);return
        self.statusBar().showMessage("Search match no longer available",4000)

    def nav_changed(self,item,previous):
        if item and item.data(ROLE):
            self.choose_category(tuple(item.data(ROLE)))

    def folder_context_menu(self,pos):
        item=self.nav.itemAt(pos);key=item.data(ROLE) if item else None
        menu=W.QMenu(self)
        group=item.data(MATCH_ROLE) if item else None
        menu.addAction("New Folder…",lambda:self.new_folder(group_id=group))
        menu.addAction("New Group…",lambda:self.group_action("new"))
        if group:
            menu.addAction("Rename Group…",lambda:self.group_action("rename",group))
            menu.addAction("Remove Group…",lambda:self.group_action("remove",group))
        if key and key[0]=="folder":
            ident=key[1]
            menu.addAction("Rename Folder…",lambda:self.rename_folder(ident))
            menu.addAction("Remove Folder…",lambda:self.remove_folder(ident))
            menu.addAction("Move Folder to Group…",lambda:self.folder_detail_action("group",ident))
            menu.addAction("Change Folder Icon…",lambda:self.folder_detail_action("icon",ident))
        (getattr(menu,"exec",None) or menu.exec_)(self.nav.viewport().mapToGlobal(pos))

    def folder_icon(self,key):
        style=self.style();mapping={"folder":"SP_DirIcon","document":"SP_FileIcon","tasks":"SP_DialogApplyButton","home":"SP_DirHomeIcon","work":"SP_ComputerIcon","book":"SP_FileDialogContentsView","calendar":"SP_FileDialogDetailedView","star":"SP_DialogYesButton"}
        names={"folder":"folder","document":"text-x-generic","tasks":"view-task","home":"user-home","work":"folder-documents","book":"accessories-dictionary","calendar":"office-calendar","star":"starred"}
        fallback=style.standardIcon(enum(W.QStyle,"StandardPixmap",mapping.get(key,"SP_DirIcon")))
        return G.QIcon.fromTheme(names.get(key,"folder"),fallback)

    def group_action(self,action,ident=None):
        if self.journal_blocked or not self.prepare_leave():return
        try:
            expected=self.store.folder_details;groups,attrs=expected
            if action!="new" and ident is None:
                ids=sorted(groups,key=lambda k:folder_key(groups[k]))
                if not ids:return
                name,ok=W.QInputDialog.getItem(self,"Folder group","Group:",[groups[k] for k in ids],0,False)
                if not ok:return
                ident=ids[[groups[k] for k in ids].index(name)]
            name=None
            if action in ("new","rename"):
                name,ok=W.QInputDialog.getText(self,"Folder group","Group name:",text=groups.get(ident,""))
                if not ok:return
            else:
                count=sum(a["group_id"]==ident for a in attrs.values())
                if not confirm(self,"Remove group",f"Ungroup {count} folders? No notes or folders will be deleted. A verified safety point will be created."):return
                self.backups.stop_job()
            self.store.change_group(action,ident,name,expected=expected);self.refresh()
        except Exception as exc:self.error("Group not changed",exc)

    def folder_detail_action(self,action,ident=None):
        ident=ident or (self.tag if self.view=="folder" else None)
        if not ident or self.journal_blocked or not self.prepare_leave():return
        try:
            expected=self.store.folder_details;groups,attrs=expected;expected_name=self.store.folders[ident]
            if action=="group":
                ids=[None]+sorted(groups,key=lambda k:folder_key(groups[k]));names=["Ungrouped"]+[groups[k] for k in ids[1:]]
                value,ok=W.QInputDialog.getItem(self,"Folder group","Move to:",names,ids.index(attrs[ident]["group_id"]),False)
                if ok:self.store.change_folder_details(ident,group_id=ids[names.index(value)],expected=expected,expected_name=expected_name)
            else:
                dialog=W.QDialog(self);dialog.setWindowTitle("Folder icon")
                layout=W.QVBoxLayout(dialog);choice=W.QComboBox();choice.setAccessibleName("Folder icon")
                for key in FOLDER_ICONS:choice.addItem(self.folder_icon(key),key.capitalize(),key)
                choice.setCurrentIndex(choice.findData(attrs[ident]["icon"]));layout.addWidget(choice)
                buttons=W.QDialogButtonBox(enum(W.QDialogButtonBox,"StandardButton","Ok")|enum(W.QDialogButtonBox,"StandardButton","Cancel"))
                buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
                ok=bool(execute(dialog))
                if ok:self.store.change_folder_details(ident,icon=choice.currentData(),expected=expected,expected_name=expected_name)
            if ok:self.refresh()
        except Exception as exc:self.error("Folder not changed",exc)

    def new_folder(self,group_id=None):
        if self.journal_blocked or not self.prepare_leave():return
        name,ok=W.QInputDialog.getText(self,"New Folder","Folder name:")
        if not ok:return
        try:
            ident=self.store.create_folder(name,group_id)
            self.select_view("folder",ident)
        except Exception as exc:self.error("Folder not created",exc)

    def rename_folder(self,ident=None):
        ident=ident or (self.tag if self.view=="folder" else None)
        if not ident or self.journal_blocked or not self.prepare_leave():return
        try:
            previous=self.store.folders[ident]
            name,ok=W.QInputDialog.getText(self,"Rename Folder","Folder name:",text=previous)
            if ok and self.store.rename_folder(ident,name,previous):self.refresh()
        except Exception as exc:self.error("Folder not renamed",exc)

    def remove_folder(self,ident=None):
        ident=ident or (self.tag if self.view=="folder" else None)
        if not ident or self.journal_blocked or not self.prepare_leave():return
        try:
            name=self.store.folders[ident];details=self.store.folder_details
            members=[n for n in self.store.all() if n.folder_id==ident]
            counts={state:sum(n.state==state for n in members) for state in ("active","archived","trashed")}
            if not confirm(self,"Remove Folder",f"Remove {name!r}?\n\n{counts['active']} active, {counts['archived']} archived, {counts['trashed']} trashed notes will become Unfiled in their existing states. No notes will be deleted. A verified recovery point will be created first."):return
            self.backups.stop_job()
            count=self.store.remove_folder(ident,expected_name=name,expected_members=members,expected_details=details)
            if self.view=="folder" and self.tag==ident:self.select_view("all")
            else:self.refresh(clear_hidden=True)
            self.statusBar().showMessage(f"Folder removed; {count} notes unfiled",5000)
        except Exception as exc:self.error("Folder not removed",exc)

    def move_folder_dialog(self):
        if self.journal_blocked:return
        ids=self.selection_snapshot()
        if not ids:return
        try:
            selected=self.store.selected(ids)
            if any(n.state=="trashed" for n in selected):raise ValueError("Restore trashed notes before moving")
            folders=self.store.folders
            dialog=W.QDialog(self);dialog.setWindowTitle("Move to Folder")
            layout=W.QVBoxLayout(dialog)
            layout.addWidget(W.QLabel(f"Destination for {len(ids)} selected note(s):"))
            combo=W.QComboBox(dialog);combo.addItem("Unfiled",None)
            groups,attrs=self.store.folder_details
            for ident,name in sorted(folders.items(),key=lambda kv:(folder_key(kv[1]),kv[0])):
                g=attrs[ident]["group_id"];combo.addItem((groups[g]+" / " if g else "")+name,ident)
            layout.addWidget(combo)
            buttons=W.QDialogButtonBox(enum(W.QDialogButtonBox,"StandardButton","Ok")|enum(W.QDialogButtonBox,"StandardButton","Cancel"))
            ok=buttons.button(enum(W.QDialogButtonBox,"StandardButton","Ok"))
            memberships={n.folder_id for n in selected}
            if len(memberships)==1:combo.setCurrentIndex(combo.findData(next(iter(memberships))))
            else:combo.setCurrentIndex(-1)
            ok.setEnabled(combo.currentIndex()>=0)
            combo.currentIndexChanged.connect(lambda i:ok.setEnabled(i>=0))
            buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
            if not execute(dialog) or combo.currentIndex()<0 or not self.selection_unchanged(ids):return
            dest=combo.currentData()
            changed=self.store.move_to_folder(ids,dest,expected=selected,expected_name=folders.get(dest))
            if changed:self.refresh(clear_hidden=True)
            self.statusBar().showMessage(f"{changed} of {len(ids)} selected notes moved",5000)
        except Exception as exc:self.error("Selected notes not moved",exc)

    def pending_item(self):
        """Leaving or force-saving a checklist finalises one pending multiline item."""
        if not self.editing or not self.current or self.current.kind!="checklist":
            return True
        if self.editor.item_input.text().strip():
            self.editor.add_item()
        elif self.editor.item_input.text():
            self.editor.item_input.clear()
        return True

    def prepare_leave(self):
        if not self.editing:
            return True
        if not self.flush(refresh=False):
            return False
        self.end_edit()
        return True

    def change_calendar_day(self,value):
        if self.view!="calendar":return
        try:value=validate_calendar_date(value)
        except ValueError:return
        if not value or value==self.calendar_day:return
        if not self.prepare_leave() or self.journal_blocked:
            self.calendar.redraw();return
        self.calendar_day=value;self.current=None;self.selected_ids.clear()
        self.editor_pages.setCurrentIndex(0)
        self.refresh()

    def change_calendar_archive(self,include):
        if self.view!="calendar" or bool(include)==self.calendar_archived:return
        if not self.flush(refresh=False) or self.journal_blocked:
            self.calendar.redraw();return
        if self.editing and self.edit_base is None:self.end_edit()
        self.calendar_archived=bool(include)
        self.refresh(clear_hidden=True)

    def select_view(self,view,tag=None,expand_section=True):
        if not self.prepare_leave():
            self.refresh_sidebar()
            return
        if view=="reminders" and self.view!="reminders":
            self.before_reminder_sort=self.sort.currentData()
            self.sort.blockSignals(True);self.sort.setCurrentIndex(self.sort.findData("reminder"));self.sort.blockSignals(False)
            self.applied_sort="reminder";self.secondary_sort.hide()
        elif self.view=="reminders" and view!="reminders" and hasattr(self,"before_reminder_sort"):
            self.sort.blockSignals(True);self.sort.setCurrentIndex(self.sort.findData(self.before_reminder_sort));self.sort.blockSignals(False)
            self.applied_sort=self.sort.currentData();self.secondary_sort.setVisible(self.applied_sort=="color")
        if view=="folder" and tag not in self.store.folders:view,tag="all",None
        self.view,self.tag=view,tag
        section=self.section_for_category((view,tag))
        if expand_section and section in self.collapsed_sections:self.set_section_expanded(section,True)
        self.selected_ids.clear()
        self.current=None
        self.editor_pages.setCurrentIndex(0)
        self.refresh()

    def show_note(self,n,focus=False,opening=True):
        self.current=n
        self.selected_ids={n.id}
        self.restore_selection()
        self.dirty=False
        self.previous_selection=None
        self.editing=bool(opening and self.open_mode=="edit" and n.state!="trashed" and not self.journal_blocked)
        self.edit_base=n if self.editing else None
        self.editor.set_note(n,self.editing)
        self.editor_pages.setCurrentIndex(1)
        self.ensure_editor_width()
        self.update_actions()
        if focus: self.editor.title.setFocus()

    def begin_edit(self,focus=True):
        if self.journal_blocked:
            self.statusBar().showMessage("Editing unavailable: resolve the unsafe recovery file.",7000)
            return
        if self.editing or not self.current or self.current.state=="trashed":
            return
        latest=self.store.get(self.current.id)
        if latest is None: return
        self.edit_base=latest
        self.current=latest
        self.editing=True
        self.dirty=False
        self.editor.set_note(latest,True)
        self.ensure_editor_width()
        if focus:self.editor.title.setFocus()
        self.update_actions()

    def mark_dirty(self):
        if self.editing:
            self.dirty=True
            if not self.save_in_progress:
                self.statusBar().showMessage("Saving…")
                self.timer.start()
                if not self.max_save_timer.isActive(): self.max_save_timer.start()

    def stop_save_timers(self):
        self.timer.stop()
        self.max_save_timer.stop()

    def autosave(self):
        return self.flush(finalize=False)

    def checkpoint(self):
        if not self.editing or not self.dirty:
            return True
        try:
            if self.journal_blocked: raise ValueError("Resolve the retained recovery file before editing")
            candidate=self.editor.collect(recovery=True)
            self.journal.write(self.edit_base,candidate,self.editor.item_input.text(),self.editor.tags.text())
            return True
        except Exception as exc:
            self.save_failure("Recovery checkpoint failed: "+str(exc))
            return False

    def save_failure(self,message):
        self.save_problem=True
        self.retry_save_button.show()
        self.statusBar().showMessage(str(message))

    def saved_status(self,message="Saved locally",timeout=2500):
        self.save_problem=False
        self.retry_save_button.hide()
        self.statusBar().showMessage(message,timeout)

    def clear_journal(self):
        try:
            self.journal.clear()
            self.journal_cleanup_pending=False
            self.journal_blocked=False
            return True
        except Exception as exc:
            self.journal_cleanup_pending=True
            self.journal_blocked=True
            self.save_failure("Recovery file could not be cleared: "+str(exc)+" · previously saved notes retained")
            return False

    def flush(self,refresh=True,finalize=True):
        """Commit valid edits automatically or immediately. A timer never submits the composer."""
        if self.save_in_progress: return False
        self.stop_save_timers()
        if self.journal_cleanup_pending:
            if not self.clear_journal():
                return not self.editing or not self.dirty
            self.saved_status()
        if not self.editing:
            return True
        if self.journal_blocked:
            self.save_failure("Save unavailable: resolve the unsafe recovery file; edits retained")
            return False
        self.save_in_progress=True
        try:
            if finalize:self.pending_item()
            if not self.dirty and self.edit_base is not None:
                return True
            pending=self.editor.item_input.text()
            meaningful=bool(self.editor.title.text().strip() or
                            self.editor.body_text().strip() or self.editor.items)
            # Never materialise a blank new note merely because preferences or
            # metadata were touched. A pending composer is separately recoverable.
            if self.edit_base is None and not meaningful:
                if pending.strip():
                    if not self.checkpoint(): return False
                    self.saved_status("Pending item recovered · Add to save",0)
                else:
                    self.dirty=False
                    if self.clear_journal(): self.saved_status("New note · not yet saved",0)
                return True
            try:
                candidate=self.editor.collect()
            except Exception as exc:
                recovered=self.checkpoint()
                self.save_failure("Save failed: "+str(exc)+(" · draft recovered" if recovered else " · recovery failed"))
                return False
            if self.edit_base is not None and editable_fields(candidate)==editable_fields(self.edit_base):
                # No change to the note itself, but a partially typed item still needs recovery.
                if pending.strip():
                    if not self.checkpoint(): return False
                    self.saved_status("Pending item recovered · Add to save",0)
                else:
                    self.dirty=False
                    if self.clear_journal(): self.saved_status()
                return True
            recovered=self.checkpoint()
            try:
                saved=self.store.commit_draft(self.edit_base,candidate)
            except Exception as exc:
                self.save_failure("Save failed: "+str(exc)+(" · draft recovered" if recovered else " · recovery failed"))
                return False
            self.current=saved
            self.edit_base=saved
            if hasattr(self,"backups"):self.backups.changed()
            self.selected_ids={saved.id}
            self.editor.update_meta(saved,update_original=True)
            self.dirty=bool(pending.strip())
            self.previous_selection=None
            self.stop_save_timers()
            if self.dirty:
                # Rebase the recovery file after the database transaction. The
                # pre-commit file also remains recoverable across this crash window.
                if self.checkpoint():
                    self.saved_status("Saved locally · pending item recovered",0)
                else:
                    self.save_failure("Note saved locally; pending item recovery failed")
            else:
                if self.clear_journal():
                    self.saved_status("Saved locally" if recovered else "Saved locally · recovery checkpoint failed",
                                      2500 if recovered else 7000)
            if refresh:self.refresh()
            return True
        finally:
            self.save_in_progress=False
            self.stop_save_timers()

    def end_edit(self):
        self.stop_save_timers()
        n=self.edit_base
        if n is not None:
            try: n=self.store.get(n.id) or n
            except Exception:
                self.statusBar().showMessage("Cannot refresh saved note; using the last verified local revision.",10000)
        self.editing=False; self.edit_base=None; self.dirty=False
        if n:self.show_note(n,opening=False)
        else:
            self.previous_selection=None
            self.current=None
            self.selected_ids.clear()
            self.editor_pages.setCurrentIndex(0)
            self.update_actions()

    def finish_edit(self):
        if not self.flush(refresh=False):return
        previous=self.previous_selection if self.edit_base is None else None
        self.previous_selection=None
        self.end_edit()
        if previous:
            self.view,self.tag,search,color,ids=previous
            self.search.blockSignals(True); self.search.setText(search); self.search.blockSignals(False)
            self.color_filter.blockSignals(True); self.color_filter.setCurrentIndex(self.color_filter.findData(color)); self.color_filter.blockSignals(False)
            self.selected_ids=ids
        self.refresh()

    def recover_draft(self):
        try:
            record=self.journal.read()
            if record is None: return
            base,draft,pending,raw_tags=record
            recovery_pending=pending
            if raw_tags is not None:
                try: decode_tags(raw_tags)
                except (ValueError,csv.Error): recovery_pending="invalid tags"
            disposition=self.journal.classify(self.store,base,draft,recovery_pending)
            if disposition=="committed":
                self.clear_journal(); return
            if disposition=="conflict":
                retained=self.journal.retain()
                self.error("Recovery draft conflict","Saved note differs. Recovery retained at "+str(retained))
                return
            box=W.QMessageBox(self)
            box.setWindowTitle("Recover interrupted edit")
            missing=disposition=="missing_folder"
            box.setText("The draft’s folder is no longer available. Resume in Unfiled, discard or keep the recovery file?" if missing else "An unsaved local draft is available. Resume editing or discard it?")
            resume=box.addButton("Resume in Unfiled" if missing else "Resume",enum(W.QMessageBox,"ButtonRole","AcceptRole"))
            discard=box.addButton("Discard",enum(W.QMessageBox,"ButtonRole","DestructiveRole"))
            keep=box.addButton("Keep recovery file",enum(W.QMessageBox,"ButtonRole","RejectRole"))
            box.setDefaultButton(resume); execute(box)
            if box.clickedButton()==discard: self.clear_journal(); return
            if box.clickedButton()!=resume:
                self.statusBar().showMessage("Draft retained: "+str(self.journal.retain()),15000); return
            if missing:draft=replace(draft,folder_id=None)
            saved=self.store.get(draft.id)
            if saved and saved.kind==draft.kind and saved.state==draft.state and editable_fields(saved)==editable_fields(draft):
                base=saved
            if saved and base is not None:
                draft=replace(draft,important=saved.important,due_date=saved.due_date,due_repeat=saved.due_repeat,my_day_date=saved.my_day_date,folder_id=saved.folder_id,calendar_date=saved.calendar_date,calendar_repeat=saved.calendar_repeat,
                              reminder=saved.reminder,reminded=saved.reminded,reminder_rule=saved.reminder_rule,
                              reminder_generation=saved.reminder_generation,reminder_snoozed_until=saved.reminder_snoozed_until)
            self.current=saved if base else draft
            self.edit_base=base
            self.editing=True; self.dirty=True
            self.selected_ids={draft.id} if base else set()
            self.editor.set_note(draft,True)
            if raw_tags is not None: self.editor.tags.setText(raw_tags)
            self.editor.item_input.setText(pending)
            self.editor_pages.setCurrentIndex(1)
            self.refresh()
            self.mark_dirty()
        except Exception as exc:
            try:
                retained=self.journal.retain()
                self.error("Invalid recovery draft",str(exc)+"; retained at "+str(retained))
            except Exception:
                self.journal_blocked=True
                self.error("Recovery draft unavailable",str(exc)+"; unsafe recovery file left untouched.")

    def commit_reader_items(self,items):
        if self.editing or not self.current: return False
        try:
            self.current=self.store.commit_draft(self.current,replace(self.current,items=deepcopy(items)))
            self.editor.update_meta(self.current)
            C.QTimer.singleShot(0,self.refresh)
            return True
        except Exception as exc:
            self.error("Checklist not changed",exc)
            return False

    def toggle_complete(self):
        if not self.current or self.current.state=="trashed": return
        if self.editor.note and self.editor.note.due_repeat:
            return self.complete_repeating(self.current.state=="archived")
        if self.editing:
            self.editor.update_meta(replace(self.editor.note,**completion_fields(self.editor.note,not self.editor.note.completed)))
            self.mark_dirty(); self.update_actions()
        else:
            self.update_current(**completion_fields(self.current,not self.current.completed))

    def complete_repeating(self,stop=False):
        if not self.current or self.journal_blocked:return
        try:
            if not self.flush(refresh=False) or self.journal_blocked:return
            source=self.store.get(self.current.id)
            if not source or not source.due_repeat:return
            day=local_day();following=None if stop else next_task_date(source,day)
            message=("Complete this task and stop repeating?" if stop else "Complete this task and create the next occurrence due "+following+"?" if following else "Complete the final scheduled occurrence?")
            message+="\n\nThe completed note stays in history. Any new occurrence has unchecked items and no calendar or reminder. Uncomplete will not remove a successor."
            if not confirm(self,"Complete recurring task",message):return
            old,new=self.store.complete_task(source,day,stop)
            self.current=old
            if self.editing:self.edit_base=old
            self.editor.update_meta(old,update_original=self.editing);self.refresh()
            self.next_task_id=new.id if new else None;self.next_task_action.setVisible(bool(new))
            self.update_note_submenus()
            self.statusBar().showMessage("Completed; next occurrence due "+new.due_date if new else "Completed; series ended",10000)
        except Exception as exc:self.error("Recurring task not completed",exc)

    def goto_next_task(self):
        if not self.next_task_id or not self.prepare_leave():return
        n=self.store.get(self.next_task_id)
        if n is None or n.state!="active":return
        self.select_view("all")
        if self.view!="all":return
        self.search.clear();self.color_filter.setCurrentIndex(0);self.refresh()
        self.show_note(n)

    def update_edit_commands(self,*args):
        if not hasattr(self,"undo_action"): return
        focused=W.QApplication.focusWidget()
        if self.current and self.editor_pages.currentIndex()==1 and focused in (self.editor.title,self.editor.tags,self.editor.body,self.editor.item_input,self.editor.find_input):
            if isinstance(focused,W.QPlainTextEdit):
                undo=not focused.isReadOnly() and focused.document().isUndoAvailable()
                redo=not focused.isReadOnly() and focused.document().isRedoAvailable()
            else:
                undo=not focused.isReadOnly() and focused.isUndoAvailable()
                redo=not focused.isReadOnly() and focused.isRedoAvailable()
        else:
            eligible=bool(self.current and self.current.kind=="checklist" and self.current.state!="trashed" and self.editor_pages.currentIndex()==1)
            undo=eligible and self.editor.history_pos>0
            redo=eligible and self.editor.history_pos<len(self.editor.history)
        self.undo_action.setEnabled(bool(undo)); self.redo_action.setEnabled(bool(redo))
        if "links" in self.note_actions:
            self.note_actions["links"].setEnabled(bool(self.current and self.current.state!="trashed" and self.editor.live_links()))
        find=bool(self.current and self.editor_pages.currentIndex()==1 and not self.editor.find_bar.isHidden() and self.editor.find_hits)
        self.find_next_action.setEnabled(find); self.find_previous_action.setEnabled(find)
        self.find_close_shortcut.setEnabled(bool(self.current and self.editor_pages.currentIndex()==1 and not self.editor.find_bar.isHidden()))

    def dispatch_undo(self,redo=False):
        widget=W.QApplication.focusWidget()
        if widget in (self.editor.title,self.editor.tags,self.editor.body,self.editor.item_input,self.editor.find_input):
            if hasattr(widget,"undo") and not widget.isReadOnly(): (widget.redo if redo else widget.undo)()
        elif self.current and self.current.kind=="checklist":
            (self.editor.redo if redo else self.editor.undo)()

    def copy_item(self,ident):
        if not self.current or not self.prepare_leave() or not self.current: return
        source=self.store.get(self.current.id)
        if source is None: return
        item=next((i for i in source.items if i["id"]==ident),None)
        if item is None: return
        proposed=next((line.strip() for line in item["text"].splitlines() if line.strip()),"Untitled")
        title,ok=W.QInputDialog.getText(self,"Create text note","Title (original item is retained):",text=proposed)
        if not ok: return
        try:
            n=self.store.copy_item_to_note(source.id,ident,title)
            self.select_view("folder",n.folder_id) if n.folder_id else self.select_view("all")
            self.search.clear(); self.color_filter.setCurrentIndex(0)
            self.show_note(n,focus=True); self.refresh()
        except Exception as exc: self.error("Could not create text note",exc)

    def error(self,title,error):
        plain_message(self,title,str(error),enum(W.QMessageBox,"Icon","Critical"))

    def create(self,kind):
        if not self.prepare_leave() or self.journal_blocked: return
        self.previous_selection=(self.view,self.tag,self.search.text(),self.color_filter.currentData(),set(self.selected_ids))
        from_calendar=self.view=="calendar"
        work_day=local_day() if self.view=="my_day" else None
        folder=self.tag if self.view=="folder" else None
        if self.view not in ("calendar","folder","unfiled","my_day"):self.view,self.tag="all",None
        self.search_timer.stop()
        self.search.blockSignals(True); self.search.clear(); self.search.blockSignals(False)
        self.color_filter.blockSignals(True); self.color_filter.setCurrentIndex(0); self.color_filter.blockSignals(False)
        self.current=replace(Note.new(kind),color=self.default_color,folder_id=folder,calendar_date=self.calendar_day if from_calendar else None,my_day_date=work_day)
        self.edit_base=None; self.editing=True; self.dirty=False
        self.selected_ids.clear()
        self.editor.set_note(self.current,True)
        self.editor_pages.setCurrentIndex(1)
        for b in (self.editor.pin,self.editor.reminder): b.hide()
        self.ensure_editor_width()
        self.refresh()
        self.focus_new_note()

    def focus_new_note(self):
        widget=self.editor.item_input if self.current.kind=="checklist" else self.editor.body
        widget.setFocus()
        self.editor_scroll.ensureWidgetVisible(widget)

    def update_current(self,**changes):
        if not self.current or not self.flush(refresh=False) or not self.current:
            return False
        try:
            current=self.store.get(self.current.id)
            if current is None: return False
            if self.editing and self.edit_base and editable_fields(current)!=editable_fields(self.edit_base):
                self.save_failure("Saved note changed externally; refresh before updating metadata")
                return False
            self.current=self.store.save(replace(current,**changes))
            if self.editing:self.edit_base=self.current
            self.editor.update_meta(self.current,update_original=self.editing)
            self.refresh()
            return True
        except Exception as exc:
            self.error("Could not update note",exc)
            return False

    def toggle_pin(self):
        if self.current and self.current.state=="active":
            self.update_current(pinned=not self.current.pinned)

    def archive(self):
        if len(self.selected_ids)>1:
            states={n.state for n in self.selected_notes()}
            self.batch_dialog("unarchive" if states=={"archived"} else "archive")
            return
        if self.current and self.current.state!="trashed" and self.prepare_leave() and self.current:
            dest="active" if self.current.state=="archived" else "archived"
            if self.update_current(state=dest):
                self.select_view("archive" if dest=="archived" else "all")

    def visible_note_ids(self):
        return [self.notes.item(i).data(ROLE).id for i in range(self.notes.count())
                if isinstance(self.notes.item(i).data(ROLE),Note)]

    def select_visible_id(self,ident):
        try:note=self.store.get(ident) if ident else None
        except Exception as exc:
            self.error("Cannot open note",exc);return False
        if note and ident in self.visible_note_ids():
            self.show_note(note)
            item=next((self.notes.item(i) for i in range(self.notes.count())
                       if isinstance(self.notes.item(i).data(ROLE),Note) and self.notes.item(i).data(ROLE).id==ident),None)
            if item:self.notes.scrollToItem(item)
            return True
        return False

    def after_trash(self,before,removed):
        # Choose the next remaining visible record, then the preceding one;
        # keep the category, query, colour, sorting and calendar selection.
        removed=set(removed)
        index=min((i for i,ident in enumerate(before) if ident in removed),default=0)
        self.current=None;self.selected_ids.clear()
        self.editor_pages.setCurrentIndex(0);self.restore_selection()
        self.refresh(clear_hidden=True)
        visible=set(self.visible_note_ids())
        candidate=next((i for i in before[index:] if i in visible and i not in removed),None)
        if candidate is None:candidate=next((i for i in reversed(before[:index]) if i in visible and i not in removed),None)
        if candidate is None:candidate=next(iter(self.visible_note_ids()),None)
        self.select_visible_id(candidate)

    def trash(self):
        if len(self.selected_ids)>1:
            states={n.state for n in self.selected_notes()}
            self.batch_dialog("restore" if states=={"trashed"} else "trash")
            return
        if self.current and self.prepare_leave() and self.current:
            if self.current.state=="trashed":
                dest=self.current.trashed_from
                if self.update_current(state=dest):
                    self.select_view("archive" if dest=="archived" else "all")
            else:
                before=self.visible_note_ids();ident=self.current.id
                if self.update_current(state="trashed",trashed_from=self.current.state):
                    self.after_trash(before,{ident})

    def duplicate_options(self):
        dialog=W.QDialog(self); dialog.setWindowTitle("Duplicate note")
        layout=W.QVBoxLayout(dialog)
        checked=W.QCheckBox("Keep checked checklist items"); checked.setChecked(True)
        checked.setVisible(self.current.kind=="checklist"); layout.addWidget(checked)
        completed=W.QCheckBox("Keep whole-note completion")
        completed.setVisible(self.current.completed); layout.addWidget(completed)
        buttons=W.QDialogButtonBox(enum(W.QDialogButtonBox,"StandardButton","Ok")|enum(W.QDialogButtonBox,"StandardButton","Cancel"))
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); layout.addWidget(buttons)
        if not execute(dialog): return None
        return checked.isChecked(),completed.isChecked()

    def duplicate(self):
        if not self.current or self.current.state=="trashed" or not self.prepare_leave():
            return
        try:
            if not self.current: return
            options=self.duplicate_options()
            if options is None: return
            n=self.store.duplicate(self.current,*options)
            self.select_view("folder",n.folder_id) if n.folder_id else self.select_view("all")
            self.search.clear()
            self.color_filter.setCurrentIndex(0)
            self.show_note(n,focus=True)
            self.refresh()
        except Exception as exc:
            self.error("Could not duplicate note",exc)

    def delete_permanent(self):
        if len(self.selected_ids)>1:
            self.batch_dialog("delete")
            return
        if not self.current or self.current.state!="trashed":
            return
        expected=self.current
        if confirm(self,"Delete permanently",f"Permanently delete {expected.display_title!r}? A verified recovery point will be created first."):
            try:
                if not self.current or self.current.id!=expected.id:return
                self.backups.stop_job()
                self.store.delete(expected.id,expected=expected)
                self.select_view("trash")
            except Exception as exc:
                self.error("Could not delete note",exc)

    def empty_trash(self):
        if not self.prepare_leave():
            return
        try:
            expected=[n for n in self.store.all() if n.state=="trashed"]
            if not expected:return
            if not confirm(self,"Empty Trash","Permanently delete all notes in Trash? A verified recovery point will be created first."):
                return
            self.backups.stop_job()
            count=self.store.empty_trash(expected=expected)
            self.select_view("trash")
            self.statusBar().showMessage(f"Deleted {count} notes permanently",4000)
        except Exception as exc:
            self.error("Could not empty Trash",exc)

    def selection_snapshot(self):
        intended=set(self.selected_ids)
        editing=self.dirty or bool(self.current and self.editor.item_input.text().strip())
        if not self.prepare_leave():
            return None
        # A just-typed search or newly saved edit can change the visible query.
        # Never silently substitute a smaller or different selection.
        if self.search_timer.isActive() or editing:
            self.search_timer.stop()
            self.refresh(clear_hidden=True)
        if intended != self.selected_ids:
            self.statusBar().showMessage("Selection changed; action cancelled",5000)
            return None
        return [n.id for n in self.selected_notes()] or None

    def selection_unchanged(self,ids):
        if set(ids)!=self.selected_ids:
            self.statusBar().showMessage("Selection changed; action cancelled",5000)
            return False
        return True

    def batch_dialog(self,action):
        ids=self.selection_snapshot()
        if not ids:
            return
        count=len(ids)
        kwargs={}
        if action=="color":
            dialog=W.QDialog(self)
            dialog.setWindowTitle(f"Recolour {count} selected notes")
            layout=W.QVBoxLayout(dialog)
            combo=W.QComboBox()
            for key,(label,color) in self.colors.items():
                combo.addItem(icon_color(color),label,key)
            layout.addWidget(combo)
            buttons=W.QDialogButtonBox(enum(W.QDialogButtonBox,"StandardButton","Ok")|
                                       enum(W.QDialogButtonBox,"StandardButton","Cancel"))
            buttons.accepted.connect(dialog.accept)
            buttons.rejected.connect(dialog.reject)
            layout.addWidget(buttons)
            if not execute(dialog):
                return
            kwargs["color"]=combo.currentData()
        elif action in ("add_tags","remove_tags"):
            title="Add tags" if action=="add_tags" else "Remove tags"
            value,ok=W.QInputDialog.getText(self,title,f"{title} for {count} selected notes (comma-separated):")
            if not ok:
                return
            try:
                kwargs["tags"]=decode_tags(value)
                if not kwargs["tags"]:
                    raise ValueError("Enter at least one tag")
            except (ValueError,csv.Error) as exc:
                self.error("Invalid tags",exc)
                return
        elif action=="delete":
            try:kwargs["expected"]=self.store.selected(ids)
            except Exception as exc:self.error("Selection changed",exc);return
            if not confirm(self,"Delete permanently",f"Permanently delete {count} selected notes? A verified recovery point will be created first."):
                return
        elif action=="trash":
            if not confirm(self,"Move to Trash",f"Move {count} selected notes to Trash?"):
                return
        if not self.selection_unchanged(ids):
            return
        try:
            if action=="delete":self.backups.stop_job()
            before=self.visible_note_ids() if action=="trash" else []
            changed=self.store.batch(ids,action,**kwargs)
            if action=="trash":
                self.after_trash(before,ids)
                self.statusBar().showMessage(f"{changed} of {count} selected notes changed",5000)
                return
            if self.current and self.current.id in ids:
                latest=self.store.get(self.current.id)
                if latest:
                    self.show_note(latest)
                else:
                    self.current=None
            self.refresh(clear_hidden=True)
            self.statusBar().showMessage(f"{changed} of {count} selected notes changed",5000)
        except Exception as exc:
            self.error("Selected notes not changed",exc)

    def context_menu(self,pos):
        item=self.notes.itemAt(pos)
        if not item or not isinstance(item.data(ROLE),Note):
            return
        if not item.isSelected():
            ident=item.data(ROLE).id
            self.notes.setCurrentItem(item,enum(C.QItemSelectionModel,"SelectionFlag","ClearAndSelect"))
            if ident not in self.selected_ids:
                return
        menu=W.QMenu(self)
        self.build_note_surface(menu,extra=True,contextual=True)
        if any(not a.isSeparator() for a in menu.actions()):
            (getattr(menu,"exec",None) or menu.exec_)(self.notes.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def planning_targets(self,field):
        """Capture displayed expectations before any modal or content flush."""
        if self.journal_blocked:return None
        selected=self.selected_notes()
        if len(selected)>1:
            ids=self.selection_snapshot()
            return selected if ids and set(ids)=={n.id for n in selected} else None
        expected=self.editor.note if self.current else None
        if expected is None or expected.state=="trashed":return None
        if not self.flush(refresh=False) or self.journal_blocked or not self.current or self.current.id!=expected.id:return None
        latest=self.store.get(expected.id)
        if latest is not None and (latest.state!=expected.state or getattr(latest,field)!=getattr(expected,field) or
                                   (field=="my_day_date" and latest.completed!=expected.completed)):
            raise ValueError("Note changed; reopen the action")
        return [latest or self.editor.note]

    def toggle_my_day(self):
        if self.editor.note:
            self.set_my_day(not planning_match(self.editor.note,"my_day",self.planning_day))

    def set_my_day(self,add):
        # Carry the day from the rendered action through any pending save.
        day=self.planning_day
        return self.planning_action("my_day_date",day if add else None,day=day)

    def toggle_importance(self):
        if self.editor.note:self.planning_action("important",not self.editor.note.important)

    def due_date_dialog(self):
        try:
            expected=self.planning_targets("due_date")
            if not expected:return
            if any(n.state not in ("active","archived") for n in expected):return
            values={n.due_date for n in expected}
            if len(expected)>1 and any(n.due_repeat for n in expected):raise ValueError("Edit recurring deadlines individually")
            task=expected[0] if len(expected)==1 and self.store.get(expected[0].id) else None
            d=DueDateDialog(self,next(iter(values)) if len(values)==1 else None,len(expected),task=task)
            if execute(d):
                if task and (task.due_repeat or d.result_rule):
                    if not self.current or self.current.id!=task.id or not self.flush(refresh=False):return
                    latest=self.store.set_task_schedule(task,d.result_date,d.result_rule)
                    self.current=latest
                    if self.editing:self.edit_base=latest
                    self.editor.update_meta(latest,update_original=self.editing);self.refresh()
                else:self.planning_action("due_date",d.result_date,expected=expected)
        except Exception as exc:self.error("Could not change due date",exc)

    def planning_action(self,field,value,expected=None,day=None):
        try:
            if self.journal_blocked:return False
            if field=="my_day_date":
                if validate_my_day(day)!=local_day() or value not in (None,day):
                    raise ValueError("The local day changed; reopen the action")
            expected=self.planning_targets(field) if expected is None else expected
            if not expected:return False
            ids=[n.id for n in expected]
            if len(ids)>1:
                if not self.selection_unchanged(ids):return False
            else:
                if not self.current or self.current.id!=ids[0] or not self.flush(refresh=False) or self.journal_blocked:return False
                if not self.current or self.current.id!=ids[0]:return False
                latest=self.store.get(ids[0])
                if latest is None:
                    if not self.editing or self.edit_base is not None or self.editor.note.state!="active":return False
                    if getattr(self.editor.note,field)!=getattr(expected[0],field):raise ValueError("Draft metadata changed")
                    if field=="due_date":value=validate_due_date(value)
                    elif field=="my_day_date":
                        if local_day()!=day:raise ValueError("The local day changed; reopen the action")
                        if self.editor.note.completed or expected[0].completed:raise ValueError("My Day requires an incomplete note")
                        if value is None and self.editor.note.my_day_date!=day:return True
                    elif field!="important" or type(value) is not bool:raise ValueError("Invalid planning field")
                    if getattr(self.editor.note,field)==value:return True
                    updated=replace(self.editor.note,**{field:value})
                    self.current=replace(self.current,**{field:value})
                    self.editor.update_meta(updated)
                    self.mark_dirty();self.update_actions()
                    return self.flush()
                if self.editing and self.edit_base and editable_fields(latest)!=editable_fields(self.edit_base):
                    raise ValueError("Saved content changed; reopen the note")
            if field=="due_date" and value is None and len(expected)==1 and expected[0].due_repeat:
                if not confirm(self,"Clear recurring deadline","Clear the deadline and stop repetition?"):return False
                self.store.set_task_schedule(expected[0],None,None);changed=1
            else:changed=self.store.set_planning(ids,field,value,expected=expected,day=day)
            if changed and self.current and self.current.id in ids:
                latest=self.store.get(self.current.id)
                if self.editing and self.edit_base and editable_fields(latest)!=editable_fields(self.edit_base):
                    # Preserve local editor contents/baseline if a concurrent content
                    # change arrived; the normal edit compare-and-merge will refuse it.
                    metadata={k:getattr(latest,k) for k in ("important","due_date","my_day_date","due_repeat","modified")}
                    self.current=replace(self.current,**metadata)
                    self.edit_base=replace(self.edit_base,**metadata)
                    self.editor.update_meta(replace(self.editor.note,**metadata))
                else:
                    self.current=latest
                    if self.editing:self.edit_base=latest
                    self.editor.update_meta(latest,update_original=self.editing)
            if changed:self.refresh(clear_hidden=True)
            self.statusBar().showMessage(f"{changed} of {len(ids)} notes changed",5000)
            return True
        except Exception as exc:
            self.error("Planning metadata not changed",exc)
            return False

    def calendar_date_dialog(self):
        if not self.current or self.current.state=="trashed" or self.journal_blocked:return
        if not self.flush(refresh=False) or self.journal_blocked or not self.current:return
        source=self.store.get(self.current.id)
        expected=source or (self.editor.note if self.editing and self.edit_base is None else None)
        if not expected or expected.state=="trashed":return
        dialog=DateDialog(self,expected.calendar_date,initial=self.calendar_day if self.view=="calendar" else None,repeat=expected.calendar_repeat)
        if execute(dialog):self.set_calendar_date(dialog.result_date,expected,dialog.result_repeat)

    def set_calendar_date(self,value,expected=None,repeat=_UNSET_REPEAT):
        """Only explicit date changes; preserve live content, relations and reminders."""
        if not self.current or self.current.state=="trashed" or self.journal_blocked:return False
        if not self.flush(refresh=False) or self.journal_blocked or not self.current:return False
        try:
            value=validate_calendar_date(value)
            latest=self.store.get(self.current.id)
            expected=expected or latest or self.editor.note
            if expected.id!=self.current.id or expected.state!=self.current.state:return False
            repeat=canonical_repeat(expected.calendar_repeat if repeat is _UNSET_REPEAT else repeat,value) if value else None
            if latest is None:
                if not self.editing or self.edit_base is not None:return False
                if (self.editor.note.calendar_date,self.editor.note.calendar_repeat)!=(expected.calendar_date,expected.calendar_repeat):raise ValueError("Draft date changed")
                if (value,repeat)==(self.editor.note.calendar_date,self.editor.note.calendar_repeat):return True
                self.current=replace(self.current,calendar_date=value,calendar_repeat=repeat)
                self.editor.update_meta(replace(self.editor.note,calendar_date=value,calendar_repeat=repeat))
                # Don't materialise blank notes; meaningful content and any
                # pending composer will be checkpointed by the existing saver.
                self.mark_dirty();self.update_actions()
                return self.flush()
            if self.editing and self.edit_base and editable_fields(latest)!=editable_fields(self.edit_base):
                raise ValueError("Saved content changed; reopen before editing date")
            self.current=self.store.set_calendar_date(latest.id,expected.state,expected.calendar_date,value,repeat,expected.calendar_repeat)
            if self.editing:self.edit_base=self.current
            self.editor.update_meta(self.current,update_original=self.editing)
            self.refresh()
            if (value,repeat)!=(expected.calendar_date,expected.calendar_repeat):
                self.saved_status("Calendar date: "+date_text(value) if value else "Calendar date removed")
            return True
        except Exception as exc:
            self.error("Could not change calendar date",exc)
            return False

    def skip_calendar_occurrence(self):
        n=self.current;selected_day=self.calendar_day
        if not n or self.view!="calendar" or n.state=="trashed" or not n.calendar_repeat or len(self.selected_ids)!=1:return
        try:
            r=with_exclusion(date.fromisoformat(n.calendar_date),n.calendar_repeat,date.fromisoformat(selected_day))
            if confirm(self,"Skip calendar occurrence",f"Skip the occurrence on {selected_day}? The note and reminder are unchanged."):
                if self.view=="calendar" and self.calendar_day==selected_day:self.set_calendar_date(n.calendar_date,n,r)
        except ValueError as e:self.error("Occurrence not skipped",e)

    def skip_reminder_occurrence(self):
        n=self.reminder_source()
        if not n or not n.reminder_rule or not n.reminder_rule["recurrence"] or n.reminded:return
        try:
            d=nominal_slot(n.reminder_rule,n.reminder)
            if d and confirm(self,"Skip reminder",f"Skip the occurrence on {d.isoformat()}? The note and calendar are unchanged."):
                self.apply_reminder(n,"skip")
        except ValueError as e:self.error("Occurrence not skipped",e)

    def reminder_source(self):
        if not self.current or self.current.state!="active" or not self.flush(refresh=False) or not self.current:return None
        return self.store.get(self.current.id)

    def reminder_dialog(self):
        source=self.reminder_source()
        if not source:return
        d=ReminderDialog(self,source)
        if execute(d):self.apply_reminder(source,d.action,value=d.value(),rule=d.rule_value,minutes=d.minutes)

    def reminder_action(self,action,minutes=None):
        source=self.reminder_source()
        if source:self.apply_reminder(source,action,minutes=minutes)

    def snooze_reminder(self):
        source=self.reminder_source()
        if not source:return
        dialog=SnoozeDialog(self,source)
        if execute(dialog):self.apply_reminder(source,"snooze",minutes=dialog.minutes,value=dialog.value)

    def apply_reminder(self,source,action,**options):
        try:
            if not self.current or self.current.id!=source.id or not self.flush(refresh=False):return False
            saved=self.store.change_reminder(source.id,source.reminder_token,action,**options)
            self.current=saved
            if self.editing:self.edit_base=saved
            self.editor.update_meta(saved,update_original=self.editing)
            self.refresh()
            self.check_reminders()
            return True
        except Exception as exc:
            self.error("Reminder not changed",exc);return False

    def open_due_reminders(self):
        if not self.prepare_leave():return
        self.search_timer.stop()
        self.search.blockSignals(True);self.search.clear();self.search.blockSignals(False)
        self.color_filter.blockSignals(True);self.color_filter.setCurrentIndex(0);self.color_filter.blockSignals(False)
        if self.view=="reminders":
            self.sort.blockSignals(True);self.sort.setCurrentIndex(self.sort.findData("reminder"));self.sort.blockSignals(False)
            self.applied_sort="reminder";self.secondary_sort.hide()
        self.select_view("reminders")

    def present_due(self,due):
        count=len(due)
        self.due_button.setText(f"{count} due reminder"+("s" if count!=1 else ""))
        self.due_button.setToolTip("Open Reminders; acknowledge or snooze individual notes")
        self.due_button.setVisible(bool(count))

    def planning_activation(self,state):
        if state==q("ApplicationState","ApplicationActive"):self.check_planning_day()

    def check_planning_day(self,snapshot=None,day=None):
        day=day or local_day()
        if day==self.planning_day:return
        # The existing 15-second reminder timer also detects date rollover,
        # clock/zone changes and resume; there is no additional polling timer.
        if (self.view in PLANNING_VIEWS or any(n.due_date or n.my_day_date for n in (snapshot if snapshot is not None else self.link_notes))
                or (self.current and (self.current.due_date or self.current.my_day_date))):
            self.refresh(all_notes=snapshot,day=day,backup_change=False)
        else:
            self.planning_day=day;self.delegate.planning_day=day;self.editor.planning_day=day

    def check_reminders(self):
        try:
            snapshot=self.store.all()
            due=self.store.due(notes=snapshot)
            tokens={n.reminder_token for n in due}
            changed=tokens!=self.due_tokens
            self.present_due(due)
            self.due_tokens=tokens
            new=tokens-self.notified_reminders
            if new:
                self.notified_reminders.update(new)
                if self.desktop_notifications and self.tray and W.QSystemTrayIcon.supportsMessages():
                    self.tray.showMessage(APP_NAME+" reminders",f"{len(new)} due reminder"+("s" if len(new)!=1 else "")+". Open Mosayq Pad to review.")
            if changed:
                # Independent schedule metadata can be refreshed without resetting draft widgets.
                if self.editing and self.current and self.edit_base is not None:
                    latest=next((n for n in snapshot if n.id==self.current.id and n.state==self.current.state),None)
                    if latest:
                        fields={k:getattr(latest,k) for k in ("reminder","reminded","reminder_rule","reminder_snoozed_until","reminder_generation")}
                        self.current=replace(self.current,**fields)
                        self.editor.note=replace(self.editor.note,**fields)
                # Update presentation only; no write, no acknowledgement, no modal.
                self.refresh(all_notes=snapshot,backup_change=False)
                if self.current:self.editor.reminder.setText(reminder_label(self.current) or "Set reminder…")
                self.update_actions()
            else:self.check_planning_day(snapshot)
        except Exception as exc:
            self.statusBar().showMessage(f"Reminder error: {exc}",8000)

    def setup_tray(self):
        if self.tray is not None or not W.QSystemTrayIcon.isSystemTrayAvailable():return
        self.tray=W.QSystemTrayIcon(app_icon(),self);self.tray.setToolTip(APP_NAME)
        # Notification transport only; never hide the main window on minimise.
        self.tray.activated.connect(self.tray_click)
        self.tray.show()

    def tray_click(self,reason):
        if reason in (enum(W.QSystemTrayIcon,"ActivationReason","Trigger"),enum(W.QSystemTrayIcon,"ActivationReason","DoubleClick")):
            self.setWindowState(self.windowState() & ~q("WindowState","WindowMinimized"))
            self.show();self.raise_();self.activateWindow()

    def import_text(self):
        if not self.prepare_leave():
            return
        files,_=W.QFileDialog.getOpenFileNames(self,"Import text notes","","Text and Markdown (*.txt *.md *.markdown);;All files (*)")
        if files:
            try:
                folder=self.tag if self.view=="folder" else None
                count=self.store.import_text(files,folder_id=folder)
                self.select_view("folder",folder) if folder else self.select_view("all")
                self.statusBar().showMessage(f"Imported {count} notes",4000)
            except Exception as exc:
                self.error("Text import failed",exc)

    def import_backup(self):
        if not self.prepare_leave():
            return
        path,_=W.QFileDialog.getOpenFileName(self,"Import notes from backup","","Mosayq Pad backup (*.json);;All files (*)")
        if path:
            try:
                records=self.store.read_document(path)
                if any(n.due_repeat for n in records) and not confirm(self,"Import repeating tasks","Imported repeating tasks are independent series. Continue importing?"):return
                count=self.store.import_notes(records)
                self.select_view("all")
                summary=self.store.last_import_summary
                self.statusBar().showMessage(f"Imported {count} notes; existing notes retained · {summary['notes_remapped']} note IDs, {summary['colours_remapped']} colours remapped, {summary['colours_renamed']} renamed · folders: {summary['folders_created']} created, {summary['folders_reused']} reused, {summary['folders_remapped']} remapped, {summary['folders_renamed']} renamed",8000)
            except Exception as exc:
                self.error("Import failed",exc)

    def export_backup(self,selected):
        if not self.flush() or (selected and (not self.current or (self.editing and self.edit_base is None))):
            return
        default="note.json" if selected else "mosayq-pad-backup-"+datetime.now().strftime("%Y%m%d-%H%M%S")+".json"
        path,_=W.QFileDialog.getSaveFileName(self,"Export note" if selected else "Backup all notes",default,"Mosayq Pad backup (*.json)")
        if path:
            try:
                self.store.export(path,[self.current] if selected else None)
                self.statusBar().showMessage(f"Saved {path}",5000)
            except Exception as exc:
                self.error("Export failed",exc)

    def readable_save_path(self,title,default):
        path,selected=W.QFileDialog.getSaveFileName(self,title,default,"Plain text (*.txt);;Markdown (*.md)")
        if not path:
            return None
        target=Path(path)
        if target.suffix.lower() in (".txt",".md"):
            return target,target.suffix.lower()[1:]
        format="md" if "*.md" in selected else "txt"
        target=Path(str(target)+"."+format)
        # Native confirmation may have applied to the extensionless name,
        # not to the final normalised destination.
        if target.exists() and not confirm(self,"Replace existing export",f"Replace {target}?"):
            return None
        return target,format

    def export_scope_dialog(self,individual):
        dialog=W.QDialog(self)
        dialog.setWindowTitle("Export All Notes")
        layout=W.QVBoxLayout(dialog)
        layout.addWidget(W.QLabel("Active notes are always included."))
        archived=W.QCheckBox("Include archived notes")
        archived.setChecked(True)
        trashed=W.QCheckBox("Include notes in Trash")
        trashed.setChecked(False)
        layout.addWidget(archived)
        layout.addWidget(trashed)
        formats=None
        if individual:
            row=W.QHBoxLayout()
            row.addWidget(W.QLabel("File format"))
            formats=W.QComboBox()
            formats.addItem("Plain text (.txt)","txt")
            formats.addItem("Markdown (.md)","md")
            row.addWidget(formats,1)
            layout.addLayout(row)
            label=W.QLabel("A new subfolder will be created in the selected directory.")
            label.setWordWrap(True)
            layout.addWidget(label)
        buttons=W.QDialogButtonBox(enum(W.QDialogButtonBox,"StandardButton","Ok") |
                                   enum(W.QDialogButtonBox,"StandardButton","Cancel"))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if not execute(dialog):
            return None
        return archived.isChecked(),trashed.isChecked(),formats.currentData() if formats else None

    def export_text(self):
        if not self.current or not self.flush() or (self.editing and self.edit_base is None):
            return
        choice=self.readable_save_path("Export current note","note")
        if choice is None:
            return
        path,format=choice
        try:
            self.store.export_text(path,self.current,format)
            self.statusBar().showMessage(f"Saved {path}",5000)
        except Exception as exc:
            self.error("Export failed",exc)

    def export_all(self,individual):
        if not self.flush():
            return
        scope=self.export_scope_dialog(individual)
        if scope is None:
            return
        archived,trashed,format=scope
        try:
            if individual:
                chosen=W.QFileDialog.getExistingDirectory(self,"Choose export directory")
                if not chosen:
                    return
                path,count=self.store.export_all_files(chosen,format,archived,trashed)
            else:
                choice=self.readable_save_path("Export all notes as a single document","mosayq-pad-notes")
                if choice is None:
                    return
                path,format=choice
                count=self.store.export_all_document(path,format,archived,trashed)
            self.statusBar().showMessage(f"Exported {count} notes to {path}",8000)
        except Exception as exc:
            self.error("Export failed",exc)

    def export_selected(self,individual):
        ids=self.selection_snapshot()
        if not ids:
            return
        count=len(ids)
        try:
            if individual:
                label,ok=W.QInputDialog.getItem(self,f"Export {count} selected notes","File format",
                                               ["Plain text (.txt)","Markdown (.md)"],0,False)
                if not ok:
                    return
                format="md" if label.endswith("(.md)") else "txt"
                chosen=W.QFileDialog.getExistingDirectory(self,f"Export {count} selected notes into a new subfolder")
                if not chosen or not self.selection_unchanged(ids):
                    return
                path,actual=self.store.export_selected_files(chosen,ids,format)
            else:
                choice=self.readable_save_path(f"Export {count} selected notes as one document","mosayq-pad-selected")
                if choice is None or not self.selection_unchanged(ids):
                    return
                path,format=choice
                actual=self.store.export_selected_document(path,ids,format)
            self.statusBar().showMessage(f"Exported {actual} selected notes to {path}",8000)
        except Exception as exc:
            self.error("Export selected notes failed",exc)

    def backup_manager(self):
        dialog=BackupManager(self)
        execute(dialog)
        dialog.deleteLater()

    def restore_backup(self):
        if not self.prepare_leave() or self.journal_blocked or self.journal_cleanup_pending:
            return
        path,_=W.QFileDialog.getOpenFileName(self,"Restore backup","","Mosayq Pad backup (*.json);;All files (*)")
        if not path:return
        try:
            notes,created,_=wait_for_read(self,lambda:read_selected(path),"Validating backup structure and contents…")
            self.restore_validated(notes,created)
        except Exception as exc:self.error("Restore failed",exc)

    def restore_validated(self,notes,created=None):
        if not self.prepare_leave() or self.journal_blocked or self.journal_cleanup_pending or self.journal.path.exists():
            self.error("Restore blocked","Resolve the interrupted edit or failed save before restoring.")
            return False
        if not confirm(self,"Restore backup",f"Replace all local notes, colours and folders with {len(notes)} notes and {len(getattr(notes, 'folders', {}))} folders from the backup ({as_local(created)})? A verified recovery point will be created first."):
            return False
        try:
            self.backups.stop_job()
            # The exact validated in-memory records are revalidated by the Store
            # before its reserved transaction; the source path is never reread.
            self.statusBar().showMessage("Restoring notes and creating a safety backup; please wait…");self.statusBar().repaint()
            W.QApplication.setOverrideCursor(q("CursorShape","WaitCursor"))
            try:self.store.import_notes(notes,restore=True)
            finally:W.QApplication.restoreOverrideCursor()
            self.back_stack.clear();self.forward_stack.clear()
            self.editing=False;self.edit_base=None;self.current=None;self.dirty=False
            self.previous_selection=None
            self.notified_reminders={n.reminder_token for n in self.store.due()}
            self.due_tokens=set()
            self.search_timer.stop()
            self.search.blockSignals(True);self.search.clear();self.search.blockSignals(False)
            self.color_filter.blockSignals(True);self.color_filter.setCurrentIndex(0);self.color_filter.blockSignals(False)
            self.select_view("all")
            self.check_reminders()
            self.statusBar().showMessage(f"Restored {len(notes)} notes; verified safety copy retained",7000)
            return True
        except Exception as exc:
            self.statusBar().showMessage("Restore did not complete normally; check the collection.",8000)
            self.error("Restore failed",exc)
            return False

    def open_folder(self):
        G.QDesktopServices.openUrl(C.QUrl.fromLocalFile(str(self.store.path.parent.resolve())))

    def documentation(self):
        path=Path(__file__).resolve().parent.parent / "README.md"
        if path.exists():
            G.QDesktopServices.openUrl(C.QUrl.fromLocalFile(str(path)))
        else:
            self.statusBar().showMessage("README.md not found in the application source.",8000)

    def shortcuts(self):
        return show_shortcuts(self)

    def about(self):
        return show_about(self,APP_ICON_PATH)

    def closeEvent(self,event):
        if not self.prepare_leave():
            event.ignore()
            return
        if hasattr(self,"backups"):self.backups.close()
        for dialog in (self.shortcuts_dialog,self.about_dialog):
            if dialog is not None:dialog.close()
        self.settings.setValue("geometry",self.saveGeometry())
        self.save_pane_settings()
        self.settings.setValue("sort",self.sort.currentData())
        self.settings.sync()
        if self.settings.status()!=enum(C.QSettings,"Status","NoError"):
            plain_message(self,"Preferences","Could not persist window preferences. Notes remain saved.",enum(W.QMessageBox,"Icon","Warning"))
        self.remind_timer.stop()
        try: W.QApplication.instance().focusChanged.disconnect(self.update_edit_commands)
        except (TypeError, RuntimeError): pass
        if self.tray:
            self.tray.hide()
        event.accept()

def failure_message(phase,exc):
    code=getattr(exc,"errno",None) or getattr(exc,"sqlite_errorcode",None)
    heading=f"{phase}: {type(exc).__name__}"+(f" (code {code})" if isinstance(code,int) else "")
    if isinstance(exc,LegacySchema6Error):detail="Schema 6 belongs to the retired 0.1.1–0.1.3 line. Keep the original profile. Use main.py --convert-schema6 SOURCE --data-dir NEW_DIRECTORY after permanently removing any protection on an isolated legacy copy."
    elif isinstance(exc,PermissionError):detail="Check profile/destination access and permissions."
    elif isinstance(exc,FileNotFoundError):detail="Check that the intended profile and drive are available."
    elif isinstance(exc,OSError):detail="Check disk space, file access and device availability; retry after closing other instances."
    elif isinstance(exc,ImportError):detail="Install the package-local runtime dependencies; no recovery is necessary solely for a missing dependency."
    elif isinstance(exc,sqlite3.Error):
        primary=(getattr(exc,"sqlite_errorcode",0) or 0)&255
        if primary in (getattr(sqlite3,"SQLITE_CORRUPT",11),getattr(sqlite3,"SQLITE_NOTADB",26)) or str(exc) in ("database disk image is malformed","file is not a database"):
            detail="Database integrity/format error. Preserve the original. If a verified backup exists, recover into a separate unused data directory."
        elif primary in (getattr(sqlite3,"SQLITE_BUSY",5),getattr(sqlite3,"SQLITE_LOCKED",6)) or str(exc) in ("database is locked","database table is locked"):detail="Database busy or locked; close other instances and retry."
        else:detail="SQLite operation failed; check storage and profile access before considering recovery."
    elif isinstance(exc,ValueError) and phase in ("Open database","Migrate legacy database","Read notes"):
        text=str(exc)
        if text.startswith(("Not a supported","Unsupported","Unexpected database","Invalid palette table")):
            detail="Unsupported database identity/layout/schema. Check the application version against this profile."
        elif text.startswith(("SQLite integrity check failed","Invalid note record","Migration recovery")):
            detail="Database validation failed. Preserve the original. If a verified backup exists, recover into a separate unused data directory."
        elif text.startswith("Unsafe"):detail="Unsafe profile file or link; check the original file/location."
        else:detail="Database validation or migration failed; preserve the original and review the profile."
    elif phase=="Acquire profile lock":detail="Close other instances using this profile; check directory access."
    else:detail="Operation failed; preserve the original profile and retry. Do not replace or delete data based on this message."
    return heading+". "+detail

def configure_application_identity(app):
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(VERSION)
    app.setOrganizationName("brunonlinespace")
    app.setWindowIcon(app_icon())
    if sys.platform.startswith("linux"):
        # Qt Wayland app_id / desktop association must match the installed
        # desktop basename, not the separate reverse-DNS AppStream ID.
        app.setDesktopFileName(DESKTOP_ID)


def fresh_profile_directory(candidate,protected):
    """Require an empty, independent directory without modifying any profile."""
    candidate=Path(candidate)
    resolved=candidate.resolve(strict=True)
    if candidate.is_symlink() or not resolved.is_dir():
        raise ValueError("Choose an empty, ordinary directory.")
    for directory in protected:
        original=Path(directory).resolve()
        if resolved==original or original in resolved.parents or resolved in original.parents:
            raise ValueError("Choose a separate directory, outside the existing profiles.")
    if any(resolved.iterdir()):
        raise ValueError("The new profile directory must be completely empty.")
    return resolved


def choose_fresh_profile(affected,protected):
    """Show exact affected location; never automatically migrate or delete it."""
    from .storage import default_data_dir
    affected=Path(affected).resolve()
    dialog=W.QDialog()
    dialog.setWindowTitle("Legacy Mosayq Pad data")
    layout=W.QVBoxLayout(dialog)
    info=W.QLabel("This profile was created by the retired 0.1.1–0.1.3 line (schema 6). "
                  "It cannot be opened directly. Your original data has not been replaced. "
                  "You can open its folder, start with a separate empty profile, or cancel.")
    info.setWordWrap(True);layout.addWidget(info)
    path=W.QLineEdit(str(affected));path.setReadOnly(True);layout.addWidget(path)
    help_text=W.QLabel("For a fresh normal launch, close all Mosayq Pad instances and preserve "
                       "the affected default or legacy profile by renaming its folder in your file manager. "
                       "If using a custom profile, choose a different folder instead. "
                       "No automatic removal or conversion is performed.")
    help_text.setWordWrap(True);layout.addWidget(help_text)
    buttons=W.QDialogButtonBox()
    open_folder=buttons.addButton("Open data location",enum(W.QDialogButtonBox,"ButtonRole","ActionRole"))
    fresh=buttons.addButton("Start with a new, separate profile",enum(W.QDialogButtonBox,"ButtonRole","ActionRole"))
    cancel=buttons.addButton(enum(W.QDialogButtonBox,"StandardButton","Cancel"))
    cancel.setDefault(True);buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    result=None
    def show_folder():
        if not G.QDesktopServices.openUrl(C.QUrl.fromLocalFile(str(affected))):
            plain_message(dialog,"Open data location","Open this folder manually:\n"+str(affected))
    def choose():
        nonlocal result
        selected=W.QFileDialog.getExistingDirectory(dialog,"Choose or create an empty profile directory",str(affected.parent))
        if not selected:return
        try:
            result=fresh_profile_directory(selected,(*protected,affected,default_data_dir(),legacy_data_dir()))
        except (OSError,ValueError,RuntimeError) as exc:
            plain_message(dialog,"Cannot use this directory",str(exc),enum(W.QMessageBox,"Icon","Warning"))
            return
        dialog.accept()
    open_folder.clicked.connect(show_folder);fresh.clicked.connect(choose)
    dialog.resize(650,dialog.sizeHint().height())
    if execute(dialog)!=enum(W.QDialog,"DialogCode","Accepted"):
        return None
    return result


def run(data_dir,migrate_default=False):
    app=W.QApplication(sys.argv[:1])
    configure_application_identity(app)
    if os.name=="posix":
        os.umask(0o077)
    data_dir=Path(data_dir)
    protected=[data_dir]
    fresh=False
    while True:
        result=run_profile(app,data_dir,migrate_default,fresh=fresh)
        if not isinstance(result,Path):
            return result
        # Locks have been released; leave the rejected profile untouched.
        protected.append(result)
        selected=choose_fresh_profile(result,protected)
        if selected is None:return 1
        data_dir=selected;migrate_default=False;fresh=True


def run_profile(app,data_dir,migrate_default=False,*,fresh=False):
    data_dir=Path(data_dir)
    try:
        if fresh:
            fresh_profile_directory(data_dir,())
        create_private_dir(data_dir)
        for name in ("mosayq-pad.lock","mosaic-pad.lock","settings.ini"):
            validate_internal_file(data_dir/name)
    except (OSError,ValueError) as exc:
        plain_message(None,"Cannot open data directory",failure_message("Prepare data directory",exc),enum(W.QMessageBox,"Icon","Critical"))
        return 1
    lock=C.QLockFile(str(data_dir/"mosayq-pad.lock"))
    if not lock.tryLock(0):
        lock_error=lock.error()
        reason="Close the other instance using this profile." if lock_error==enum(C.QLockFile,"LockError","LockFailedError") else "Check profile permissions and storage availability."
        plain_message(None,APP_NAME,"Cannot acquire profile lock. "+reason,enum(W.QMessageBox,"Icon","Warning"))
        return 1
    store=None
    legacy_lock=C.QLockFile(str(data_dir/"mosaic-pad.lock"))
    migration_lock=None
    migrated=None
    phase="Acquire profile lock"
    try:
        if not legacy_lock.tryLock(0):
            raise ValueError("Close Mosaic Pad before opening its data directory.")
        old=legacy_data_dir()
        if migrate_default and (old/"notes.sqlite3").is_file() and not (data_dir/"notes.sqlite3").exists():
            validate_internal_file(old/"mosaic-pad.lock")
            migration_lock=C.QLockFile(str(old/"mosaic-pad.lock"))
            if not migration_lock.tryLock(0):
                raise ValueError("Close Mosaic Pad before migrating its data; original retained.")
            phase="Migrate legacy database"
            migrated=migrate_legacy_database(old,data_dir)
        phase="Open database"
        if fresh and any(p.name not in ("mosayq-pad.lock","mosaic-pad.lock") for p in data_dir.iterdir()):
            raise ValueError("New profile directory is no longer empty.")
        store=Store(data_dir/"notes.sqlite3")
        phase="Open settings"
        settings_path=data_dir/"settings.ini"
        private_empty_file(settings_path)
        private_existing_file(settings_path)
        settings=C.QSettings(str(settings_path),enum(C.QSettings,"Format","IniFormat"))
        phase="Initialise window"
        window=MainWindow(store,settings)
        window.show()
        if fresh:
            plain_message(window,"Separate profile",
                          "Mosayq Pad is now using a new, empty profile. Existing data was retained.\n\n"
                          "Current data location:\n"+str(data_dir)+"\n\n"
                          "For subsequent launches of this separate profile, pass --data-dir followed by "
                          "the quoted directory path to main.py or the packaged executable.")
        if store.migration_snapshot:
            plain_message(window,"Database upgraded",f"Your notes have been upgraded to schema 11. The verified schema-{store.migration_source_version} recovery database is retained at:\n"+str(store.migration_snapshot)+"\n\nTo roll back, close this app and open a copy of the snapshot in a separate profile using the previous compatible version. The upgraded database is not backward compatible.")
        if migrated is not None:
            window.statusBar().showMessage(f"Migrated {migrated} notes; original Mosaic Pad data retained.",10000)
        elif migrate_default and (old/"notes.sqlite3").is_file() and not (data_dir/".legacy-migration-complete").exists():
            window.statusBar().showMessage("Both data stores exist; using Mosayq Pad data. Original Mosaic Pad data retained.",10000)
        phase="Run application"
        return execute(app)
    except LegacySchema6Error:
        # The migration source differs from the intended destination.
        # Return the actual rejected directory, not the generic default.
        return (old if phase=="Migrate legacy database" else data_dir).resolve()
    except Exception as exc:
        plain_message(None,"Mosayq Pad could not start",failure_message(phase,exc),enum(W.QMessageBox,"Icon","Critical"))
        return 1
    finally:
        if store:
            store.close()
        if migration_lock and migration_lock.isLocked():
            migration_lock.unlock()
        if legacy_lock.isLocked():
            legacy_lock.unlock()
        lock.unlock()
