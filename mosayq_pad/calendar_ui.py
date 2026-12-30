"""Local civil-date calendar and native date picker. No note writes here."""
from collections import Counter
from datetime import date
import calendar
import html
import re
from .recurrence import occurs_on, canonical_repeat, slots
from .recurrence_ui import RecurrenceEditor
from .qt import QtCore as C, QtGui as G, QtWidgets as W, q, enum, execute

DATE_ROLE=q("ItemDataRole","UserRole")
MARK_ROLE=int(DATE_ROLE)+1

def qt_date(value):
    day=date.fromisoformat(value)
    return C.QDate(day.year,day.month,day.day)

def date_text(value,long=False):
    return C.QLocale().toString(qt_date(value),enum(C.QLocale,"FormatType","LongFormat" if long else "ShortFormat"))

def today():
    return C.QDate.currentDate().toString("yyyy-MM-dd")

def days_for_month(value,first_weekday):
    day=date.fromisoformat(value)
    first=day.replace(day=1)
    start=first.toordinal()-(first.weekday()-first_weekday)%7
    return [date.fromordinal(n).isoformat() if 1<=n<=date.max.toordinal() else None for n in range(start,start+42)]

def step_month(value,delta):
    day=date.fromisoformat(value)
    number=(day.year-1)*12+day.month-1+delta
    if number<0 or number>=9999*12:return value
    y,m=divmod(number,12);y+=1;m+=1
    return date(y,m,min(day.day,calendar.monthrange(y,m)[1])).isoformat()

class DateDialog(W.QDialog):
    def __init__(self,parent,current,*,jump=False,initial=None,repeat=None):
        super().__init__(parent)
        self.setWindowTitle("Go to date" if jump else "Calendar date")
        self.result_date=current
        self.result_repeat=repeat
        self.repeat=None
        layout=W.QVBoxLayout(self)
        self.picker=W.QDateEdit(qt_date(current or initial or today()))
        self.picker.setCalendarPopup(True)
        self.picker.setDateRange(C.QDate(1,1,1),C.QDate(9999,12,31))
        self.picker.setDisplayFormat(re.sub(r"(?<!y)yy(?!y)","yyyy",C.QLocale().dateFormat(enum(C.QLocale,"FormatType","ShortFormat"))))
        self.picker.setDate(qt_date(current or initial or today()))
        self.picker.setAccessibleName("Calendar date")
        layout.addWidget(self.picker)
        if not jump:
            self.recurrence=RecurrenceEditor(lambda:date.fromisoformat(self.picker.date().toString("yyyy-MM-dd")),repeat,self)
            self.repeat=self.recurrence.preset;layout.addWidget(self.recurrence)
            self.initial=(self.picker.date().toString("yyyy-MM-dd"),self.recurrence.control_signature())
            self.picker.dateChanged.connect(self.recurrence.update_preview)
            info=W.QLabel("Changes apply to the whole series. Calendar dates do not set reminders.")
            info.setWordWrap(True);layout.addWidget(info)
        row=W.QHBoxLayout(); reset=W.QPushButton("Today")
        reset.clicked.connect(lambda:self.picker.setDate(qt_date(today())))
        row.addWidget(reset)
        if current and not jump:
            remove=W.QPushButton("Remove date")
            remove.clicked.connect(self.clear_date);row.addWidget(remove)
        row.addStretch();layout.addLayout(row)
        buttons=W.QDialogButtonBox(enum(W.QDialogButtonBox,"StandardButton","Ok")|enum(W.QDialogButtonBox,"StandardButton","Cancel"))
        buttons.button(enum(W.QDialogButtonBox,"StandardButton","Ok")).setText("Go" if jump else "Done")
        buttons.accepted.connect(self.done_date);buttons.rejected.connect(self.reject);layout.addWidget(buttons)
    def done_date(self):
        self.result_date=self.picker.date().toString("yyyy-MM-dd")
        if self.repeat is not None:
            try:
                unchanged=(self.result_date,self.recurrence.control_signature())==self.initial
                original=self.recurrence.original;candidate=self.recurrence.raw()
                exceptions_only=(self.result_date==self.initial[0] and original is not None and candidate is not None and
                    {**original,"excluded":[]}=={**candidate,"excluded":[]})
                self.result_repeat=self.recurrence.value(allow_exhausted=unchanged or exceptions_only)
            except ValueError as e:self.recurrence.preview.setText(str(e));return
        else:self.result_repeat=None
        self.accept()
    def clear_date(self):
        self.result_date=None;self.result_repeat=None;self.accept()

class DayDelegate(W.QStyledItemDelegate):
    def paint(self,painter,option,index):
        value=index.data(DATE_ROLE)
        if not value:return super().paint(painter,option,index)
        rect=option.rect
        opt=W.QStyleOptionViewItem(option);self.initStyleOption(opt,index)
        opt.text=""
        style=opt.widget.style() if opt.widget else W.QApplication.style()
        style.drawControl(enum(W.QStyle,"ControlElement","CE_ItemViewItem"),opt,painter,opt.widget)
        selected=bool(option.state & enum(W.QStyle,"StateFlag","State_Selected"))
        role=enum(G.QPalette,"ColorRole","HighlightedText" if selected else "Text")
        ink=option.palette.color(role)
        if not selected and value[:7]!=self.parent().month[:7]:
            ink=option.palette.color(enum(G.QPalette,"ColorGroup","Disabled"),enum(G.QPalette,"ColorRole","Text"))
        painter.save();painter.setClipRect(rect)
        painter.setPen(ink);font=G.QFont(option.font)
        is_today=value==today();font.setBold(is_today);font.setUnderline(is_today);painter.setFont(font)
        marks=index.data(MARK_ROLE) or []
        count=sum(n for _,_,n in marks)
        number=str(int(value[-2:]))
        line=painter.fontMetrics().height()
        painter.drawText(rect.adjusted(3,1,-3,0),q("AlignmentFlag","AlignTop")|q("AlignmentFlag","AlignLeft"),number)
        if count:
            small=G.QFont(option.font)
            if small.pointSizeF()>8:small.setPointSizeF(max(8,small.pointSizeF()-1.5))
            painter.setFont(small)
            ct=str(count)
            if painter.fontMetrics().horizontalAdvance(ct)>rect.width()-13:
                ct="99+" if count>99 else str(count)
            cw=painter.fontMetrics().horizontalAdvance(ct)
            # Counts sit on the marker line, never next to (or over) a date.
            painter.drawText(rect.adjusted(0,0,-2,-1),q("AlignmentFlag","AlignBottom")|q("AlignmentFlag","AlignRight"),ct)
            max_dots=max(1,min(4,(rect.width()-cw-7)//7))
            shown=marks[:max_dots]
            for i,(_,swatch,_) in enumerate(shown):
                painter.setPen(G.QPen(ink,0.65));painter.setBrush(G.QColor(swatch))
                painter.drawEllipse(C.QRectF(rect.x()+3+i*7,rect.bottom()-8,5.5,5.5))
        painter.restore()

class MonthGrid(W.QTableWidget):
    day_requested=C.pyqtSignal(str)
    def __init__(self,parent):
        super().__init__(6,7,parent)
        self.month=today()
        self.setAccessibleName("Monthly calendar")
        self.setEditTriggers(enum(W.QAbstractItemView,"EditTrigger","NoEditTriggers"))
        self.setSelectionMode(enum(W.QAbstractItemView,"SelectionMode","SingleSelection"))
        self.setSelectionBehavior(enum(W.QAbstractItemView,"SelectionBehavior","SelectItems"))
        self.verticalHeader().hide()
        self.horizontalHeader().setSectionResizeMode(enum(W.QHeaderView,"ResizeMode","Stretch"))
        self.horizontalHeader().setMinimumSectionSize(24)
        self.verticalHeader().setSectionResizeMode(enum(W.QHeaderView,"ResizeMode","Stretch"))
        self.verticalHeader().setMinimumSectionSize(27)
        self.setWordWrap(False)
        self.setItemDelegate(DayDelegate(self))
        self.setFixedHeight(self.horizontalHeader().sizeHint().height()+6*max(30,self.fontMetrics().height()+12)+4)
        self.setSizePolicy(enum(W.QSizePolicy,"Policy","Expanding"),enum(W.QSizePolicy,"Policy","Preferred"))
        self.currentCellChanged.connect(self.cell_changed)
    def cell_changed(self,row,col,*_):
        item=self.item(row,col)
        if item and item.data(DATE_ROLE):
            self.day_requested.emit(item.data(DATE_ROLE))
    def keyPressEvent(self,event):
        keys={q("Key","Key_Left"):-1,q("Key","Key_Right"):1,q("Key","Key_Up"):-7,q("Key","Key_Down"):7}
        item=self.currentItem()
        current=item.data(DATE_ROLE) if item else self.month
        key=event.key()
        if key in keys:
            ordinal=date.fromisoformat(current).toordinal()+keys[key]
            if 1<=ordinal<=date.max.toordinal(): self.day_requested.emit(date.fromordinal(ordinal).isoformat())
            return
        if key in (q("Key","Key_PageUp"),q("Key","Key_PageDown")):
            self.day_requested.emit(step_month(current,-1 if key==q("Key","Key_PageUp") else 1));return
        super().keyPressEvent(event)

class CalendarPane(W.QWidget):
    day_requested=C.pyqtSignal(str)
    archive_requested=C.pyqtSignal(bool)
    def __init__(self,parent=None):
        super().__init__(parent)
        self.selected=today();self.grouped={};self.colors={};self.include_archived=False
        layout=W.QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(4)
        head=W.QHBoxLayout();head.setSpacing(3)
        self.previous=W.QToolButton(text="‹");self.previous.setAccessibleName("Previous month");self.previous.setToolTip("Previous month")
        self.next=W.QToolButton(text="›");self.next.setAccessibleName("Next month");self.next.setToolTip("Next month")
        self.month_label=W.QToolButton();self.month_label.setSizePolicy(enum(W.QSizePolicy,"Policy","Ignored"),enum(W.QSizePolicy,"Policy","Preferred"));self.month_label.setMinimumWidth(76)
        self.month_label.setToolTip("Go to date")
        self.today_btn=W.QToolButton(text="Today");self.today_btn.setAccessibleName("Go to today")
        head.addWidget(self.previous);head.addWidget(self.month_label,1);head.addWidget(self.next);head.addWidget(self.today_btn);layout.addLayout(head)
        self.table=MonthGrid(self);layout.addWidget(self.table)
        self.archive_check=W.QCheckBox("Include archived");layout.addWidget(self.archive_check)
        self.agenda=W.QLabel();self.agenda.setWordWrap(True);self.agenda.setTextFormat(q("TextFormat","PlainText"));layout.addWidget(self.agenda)
        self.previous.clicked.connect(lambda:self.day_requested.emit(step_month(self.selected,-1)))
        self.next.clicked.connect(lambda:self.day_requested.emit(step_month(self.selected,1)))
        self.today_btn.clicked.connect(lambda:self.day_requested.emit(today()))
        self.month_label.clicked.connect(self.jump)
        self.table.day_requested.connect(self.day_requested.emit)
        self.archive_check.toggled.connect(self.archive_requested.emit)
        self.render(self.selected,[],{},False)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.update_month_label()

    def update_month_label(self):
        full=C.QLocale().toString(qt_date(self.selected),"MMMM yyyy")
        short=C.QLocale().toString(qt_date(self.selected),"MMM yyyy")
        self.month_label.setText(full if self.month_label.fontMetrics().horizontalAdvance(full)+10<=self.month_label.width() else short)
        self.month_label.setAccessibleName("Go to date, "+full)
        self.month_label.setToolTip("Go to date: "+full)

    def jump(self):
        dialog=DateDialog(self,self.selected,jump=True)
        if execute(dialog):self.day_requested.emit(dialog.result_date)
    def render(self,selected,notes,colors,include_archived):
        self.selected=selected;self.colors=colors;self.include_archived=include_archived
        grouped={}
        local=C.QLocale();start=int(local.firstDayOfWeek().value if hasattr(local.firstDayOfWeek(),"value") else local.firstDayOfWeek())-1
        days=[(v,date.fromisoformat(v)) for v in days_for_month(selected,start) if v]
        for n in notes:
            if not n.calendar_date:continue
            if n.calendar_repeat is None:
                grouped.setdefault(n.calendar_date,[]).append(n)
            else:
                anchor=date.fromisoformat(n.calendar_date)
                for day in slots(anchor,n.calendar_repeat,days[0][1],42):
                    if day>days[-1][1]:break
                    grouped.setdefault(day.isoformat(),[]).append(n)
        self.grouped=grouped
        self.redraw()
    def redraw(self):
        local=C.QLocale();start=int(local.firstDayOfWeek().value if hasattr(local.firstDayOfWeek(),"value") else local.firstDayOfWeek())-1
        self.update_month_label()
        self.previous.setEnabled(step_month(self.selected,-1)!=self.selected)
        self.next.setEnabled(step_month(self.selected,1)!=self.selected)
        self.archive_check.blockSignals(True);self.archive_check.setChecked(self.include_archived);self.archive_check.blockSignals(False)
        table=self.table;table.month=self.selected
        table.blockSignals(True)
        table.setHorizontalHeaderLabels([local.standaloneDayName((start+i)%7+1,enum(C.QLocale,"FormatType","NarrowFormat")) for i in range(7)])
        table.clearContents()
        for i,value in enumerate(days_for_month(self.selected,start)):
            item=W.QTableWidgetItem(str(int(value[-2:])) if value else "")
            if not value:
                item.setFlags(q("ItemFlag","NoItemFlags"))
            else:
                notes=self.grouped.get(value,[])
                counts=Counter(n.color for n in notes)
                marks=[(name,swatch,counts[k]) for k,(name,swatch) in self.colors.items() if counts[k]]
                description=date_text(value,True)+(" · Today" if value==today() else "")+f" · {len(notes)} note"+("s" if len(notes)!=1 else "")
                recurring=sum(n.calendar_repeat is not None for n in notes)
                if recurring:description+=f" · {recurring} repeating"
                if marks: description+=" · "+", ".join(f"{name}: {n}" for name,_,n in marks)
                item.setData(DATE_ROLE,value);item.setData(MARK_ROLE,marks)
                item.setData(q("ItemDataRole","AccessibleTextRole"),description)
                item.setToolTip("<span>"+html.escape(description)+"</span>")
                item.setFlags(q("ItemFlag","ItemIsEnabled")|q("ItemFlag","ItemIsSelectable"))
            table.setItem(i//7,i%7,item)
            if value==self.selected:table.setCurrentItem(item)
        table.blockSignals(False)
        n=len(self.grouped.get(self.selected,[]))
        self.agenda.setText(date_text(self.selected,True)+f" · {n} note"+("s" if n!=1 else ""))
        table.viewport().update()
