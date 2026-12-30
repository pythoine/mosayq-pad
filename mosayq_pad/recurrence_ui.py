"""Shared native recurrence editor. No model mutation until caller commits."""
from datetime import date
from .qt import QtCore as C,QtWidgets as W,enum,q
from .recurrence import PRESETS,canonical_repeat,make_rule,validate_repeat,slots,repeat_label,civil

def qdate(d):return C.QDate(d.year,d.month,d.day)

class RecurrenceEditor(W.QWidget):
    changed=C.pyqtSignal()
    def __init__(self,anchor,rule=None,parent=None):
        super().__init__(parent)
        self.anchor=anchor
        self.original_anchor=anchor()
        self.original=canonical_repeat(rule,self.original_anchor)
        layout=W.QVBoxLayout(self);layout.setContentsMargins(0,0,0,0)
        form=W.QFormLayout();layout.addLayout(form)
        self.preset=W.QComboBox();self.preset.setAccessibleName("Repeat")
        for k,v in PRESETS.items():self.preset.addItem(v,k)
        form.addRow("Repeat",self.preset)
        self.details=W.QWidget();detail=W.QFormLayout(self.details);detail.setContentsMargins(0,0,0,0);layout.addWidget(self.details)
        self.custom=W.QWidget();row=W.QHBoxLayout(self.custom);row.setContentsMargins(0,0,0,0)
        self.interval=W.QSpinBox();self.interval.setRange(1,999);self.interval.setAccessibleName("Repeat interval")
        self.frequency=W.QComboBox()
        for k,v in (("daily","days"),("weekly","weeks"),("monthly","months"),("yearly","years")):self.frequency.addItem(v,k)
        row.addWidget(self.interval);row.addWidget(self.frequency);detail.addRow("Every",self.custom)
        self.week=W.QWidget();grid=W.QGridLayout(self.week);grid.setContentsMargins(0,0,0,0)
        self.days=[]
        for i,name in enumerate(("Mon","Tue","Wed","Thu","Fri","Sat","Sun"),1):
            b=W.QCheckBox(name);self.days.append(b);grid.addWidget(b,(i-1)//4,(i-1)%4)
            b.setChecked(i==self.original_anchor.isoweekday());b.toggled.connect(self.update_preview)
        detail.addRow("Weekdays",self.week)
        self.month=W.QWidget();row=W.QHBoxLayout(self.month);row.setContentsMargins(0,0,0,0)
        self.month_mode=W.QComboBox();self.month_mode.addItem("Day of month","date");self.month_mode.addItem("Ordinal weekday","ordinal");row.addWidget(self.month_mode);detail.addRow("Monthly by",self.month)
        self.ordinal_row=W.QWidget();row=W.QHBoxLayout(self.ordinal_row);row.setContentsMargins(0,0,0,0)
        self.ordinal=W.QComboBox()
        for k,v in ((1,"First"),(2,"Second"),(3,"Third"),(4,"Fourth"),(-1,"Last")):self.ordinal.addItem(v,k)
        self.weekday=W.QComboBox()
        for i,name in enumerate(("Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"),1):self.weekday.addItem(name,i)
        self.weekday.setCurrentIndex(self.original_anchor.isoweekday()-1);row.addWidget(self.ordinal);row.addWidget(self.weekday);detail.addRow("Occurrence",self.ordinal_row)
        self.end=W.QComboBox()
        for k,v in (("never","Never"),("date","On date"),("count","After occurrences")):self.end.addItem(v,k)
        detail.addRow("Ends",self.end)
        self.end_date=W.QDateEdit(qdate(self.original_anchor));self.end_date.setCalendarPopup(True);self.end_date.setDateRange(C.QDate(1,1,1),C.QDate(9999,12,31));self.end_date.setDate(qdate(self.original_anchor));detail.addRow("End date",self.end_date)
        self.count=W.QSpinBox();self.count.setRange(1,10000);self.count.setValue(10);detail.addRow("Occurrences",self.count)
        self.exception_box=W.QWidget();v=W.QVBoxLayout(self.exception_box);v.setContentsMargins(0,0,0,0)
        self.exclusions=W.QListWidget();self.exclusions.setMaximumHeight(75);self.exclusions.setAccessibleName("Skipped dates");v.addWidget(self.exclusions)
        row=W.QHBoxLayout();self.skip_date=W.QDateEdit(qdate(self.original_anchor));self.skip_date.setDateRange(C.QDate(1,1,1),C.QDate(9999,12,31));self.skip_date.setDate(qdate(self.original_anchor));self.skip_date.setCalendarPopup(True)
        add=W.QPushButton("Skip date");remove=W.QPushButton("Restore selected");row.addWidget(self.skip_date);row.addWidget(add);row.addWidget(remove);v.addLayout(row);detail.addRow("Exceptions",self.exception_box)
        add.clicked.connect(self.add_skip);remove.clicked.connect(self.remove_skip)
        self.preview=W.QLabel();self.preview.setWordWrap(True);layout.addWidget(self.preview)
        self.detail_form=detail
        self.load(self.original)
        for combo in (self.preset,self.frequency,self.month_mode,self.ordinal,self.weekday,self.end):combo.currentIndexChanged.connect(self.update_preview)
        self.interval.valueChanged.connect(self.update_preview);self.count.valueChanged.connect(self.update_preview);self.end_date.dateChanged.connect(self.update_preview)
        self.update_preview()

    def load(self,r):
        if not r:return
        f=r["frequency"];n=r["interval"]
        k=f if n==1 else "biweekly" if f=="weekly" and n==2 and r["weekdays"]==[self.original_anchor.isoweekday()] else "custom"
        if f=="weekly" and n==1 and r["weekdays"]==[1,2,3,4,5]:k="weekdays"
        elif f=="weekly" and r["weekdays"]!=[self.original_anchor.isoweekday()]:k="custom"
        self.preset.setCurrentIndex(self.preset.findData(k));self.interval.setValue(n);self.frequency.setCurrentIndex(self.frequency.findData(f))
        if f=="weekly":
            for i,b in enumerate(self.days,1):b.setChecked(i in r["weekdays"])
        if f=="monthly":
            self.month_mode.setCurrentIndex(self.month_mode.findData(r["month_mode"]))
            if r["ordinal"] is not None:self.ordinal.setCurrentIndex(self.ordinal.findData(r["ordinal"]));self.weekday.setCurrentIndex(self.weekday.findData(r["weekday"]))
        self.end.setCurrentIndex(self.end.findData(r["end"]["kind"]))
        if r["end"]["kind"]=="date":self.end_date.setDate(qdate(civil(r["end"]["value"])))
        elif r["end"]["kind"]=="count":self.count.setValue(r["end"]["value"])
        self.exclusions.addItems(r["excluded"])

    def raw(self):
        a=self.anchor();key=self.preset.currentData()
        if key=="none":return None
        f=self.frequency.currentData() if key=="custom" else "weekly" if key in ("weekdays","biweekly") else key
        n=self.interval.value() if key=="custom" else 2 if key=="biweekly" else 1
        if key=="weekdays":days=[1,2,3,4,5]
        elif key=="weekly" or key=="biweekly":days=[a.isoweekday()]
        else:days=[i for i,b in enumerate(self.days,1) if b.isChecked()]
        k=self.end.currentData();end={"kind":k,"value":self.end_date.date().toString("yyyy-MM-dd") if k=="date" else self.count.value() if k=="count" else None}
        return make_rule(f,a,n,days if f=="weekly" else None,self.month_mode.currentData(),self.ordinal.currentData(),self.weekday.currentData(),end,[self.exclusions.item(i).text() for i in range(self.exclusions.count())])

    def value(self,allow_exhausted=False):
        r=self.raw();a=self.anchor();validate_repeat(r,a)
        if r is not None and not allow_exhausted and not list(slots(a,r,a,1)):raise ValueError("No eligible occurrence remains")
        if r is None and self.exclusions.count():raise ValueError("Restore skipped dates before changing to one time")
        return r

    def control_signature(self):
        return self.raw(),self.exclusions.count()

    def field_visible(self,w,visible):
        w.setVisible(visible);label=self.detail_form.labelForField(w)
        if label:label.setVisible(visible)

    def update_preview(self,*args):
        key=self.preset.currentData();r=self.raw();f=r["frequency"] if r else None
        self.details.setVisible(r is not None or self.exclusions.count()>0)
        self.field_visible(self.custom,key=="custom")
        self.field_visible(self.week,key=="custom" and f=="weekly")
        self.field_visible(self.month,f=="monthly");self.field_visible(self.ordinal_row,f=="monthly" and self.month_mode.currentData()=="ordinal")
        self.field_visible(self.end,r is not None)
        self.field_visible(self.end_date,r is not None and self.end.currentData()=="date")
        self.field_visible(self.count,r is not None and self.end.currentData()=="count")
        self.field_visible(self.exception_box,r is not None or self.exclusions.count()>0)
        try:
            validated=self.value(allow_exhausted=True)
            upcoming=list(slots(self.anchor(),validated,self.anchor(),5))
            self.preview.setText("Occurrences: "+(", ".join(str(d) for d in upcoming) or "None remaining"))
        except (ValueError,TypeError) as e:self.preview.setText(str(e))
        self.changed.emit()

    def add_skip(self):
        d=self.skip_date.date().toString("yyyy-MM-dd")
        if d in [self.exclusions.item(i).text() for i in range(self.exclusions.count())]:return
        self.exclusions.addItem(d)
        try:self.value(allow_exhausted=True)
        except ValueError as e:
            self.exclusions.takeItem(self.exclusions.count()-1);self.preview.setText(str(e));return
        self.update_preview()

    def remove_skip(self):
        i=self.exclusions.currentRow()
        if i>=0:self.exclusions.takeItem(i)
        self.update_preview()
