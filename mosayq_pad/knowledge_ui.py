"""Native dialogs for explicit link resolution and colour catalogue changes."""
import uuid
from .qt import QtCore as C, QtGui as G, QtWidgets as W, q, enum, execute
from .knowledge import palette_document,validate_palette
from .storage import COLORS

ROLE=q("ItemDataRole","UserRole")
OK=enum(W.QDialogButtonBox,"StandardButton","Ok")
APPLY=enum(W.QDialogButtonBox,"StandardButton","Apply")
CANCEL=enum(W.QDialogButtonBox,"StandardButton","Cancel")

def swatch_icon(value):
    pix=G.QPixmap(18,18); pix.fill(G.QColor(value)); return G.QIcon(pix)

class LinkResolver(W.QDialog):
    def __init__(self,parent,label,state,candidates,palette,date):
        super().__init__(parent)
        self.setWindowTitle("Resolve note link")
        self.resize(500,320 if candidates else 150)
        self.choice=None
        root=W.QVBoxLayout(self)
        info=W.QLabel(f"[[{label}]] — "+{"missing":"No matching note","ambiguous":"Multiple matching notes",
                     "bound":"Choose a different target","unavailable":"Previous target unavailable","unique":"Matching note"}[state])
        info.setTextFormat(q("TextFormat","PlainText")); info.setWordWrap(True); root.addWidget(info)
        self.targets=W.QListWidget(); self.targets.setAccessibleName("Matching notes")
        for n in candidates:
            name,swatch=palette[n.color]
            row=W.QListWidgetItem(swatch_icon(swatch),f"{n.display_title}\n{'Checklist' if n.kind=='checklist' else 'Text'} · {name} · {n.state.title()} · {date(n.modified)}")
            row.setData(ROLE,n.id); self.targets.addItem(row)
        self.targets.setVisible(bool(candidates)); root.addWidget(self.targets,1)
        buttons=W.QHBoxLayout()
        self.open_button=W.QPushButton("Open selected"); self.open_button.setEnabled(False)
        self.open_button.setVisible(bool(candidates))
        self.targets.currentItemChanged.connect(lambda item,old:self.open_button.setEnabled(item is not None))
        self.open_button.clicked.connect(self.choose_existing)
        self.targets.itemDoubleClicked.connect(lambda item:self.choose_existing())
        buttons.addWidget(self.open_button)
        for kind,label_ in (("text","Create text note"),("checklist","Create checklist")):
            b=W.QPushButton(label_); b.clicked.connect(lambda checked=False,k=kind:self.choose_new(k)); buttons.addWidget(b)
        cancel=W.QPushButton("Cancel"); cancel.clicked.connect(self.reject); buttons.addWidget(cancel)
        root.addLayout(buttons)

    def choose_existing(self):
        item=self.targets.currentItem()
        if item is not None: self.choice=("existing",item.data(ROLE)); self.accept()

    def choose_new(self,kind):
        self.choice=("new",kind); self.accept()

class PaletteDialog(W.QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.owner=parent
        self.setWindowTitle("Colour management");self.resize(500,420)
        self.baseline=dict(parent.store.palette); self.palette=dict(self.baseline)
        self.replacement={}
        self.default=parent.default_color
        root=W.QVBoxLayout(self)
        self.list=W.QListWidget();self.list.setAccessibleName("Colour categories")
        self.list.currentItemChanged.connect(self.update_buttons);root.addWidget(self.list,1)
        row=W.QHBoxLayout()
        for key,label,slot in (("add","Add…",self.add),("rename","Rename…",self.rename),("swatch","Colour…",self.recolour),
                               ("up","Up",lambda:self.move(-1)),("down","Down",lambda:self.move(1)),("remove","Remove…",self.remove)):
            button=W.QPushButton(label); setattr(self,key+"_button",button)
            button.clicked.connect(slot);row.addWidget(button)
        root.addLayout(row)
        form=W.QFormLayout(); self.default_combo=W.QComboBox();self.default_combo.setAccessibleName("Default colour")
        self.default_combo.currentIndexChanged.connect(self.default_changed)
        form.addRow("Default colour",self.default_combo);root.addLayout(form)
        self.buttons=W.QDialogButtonBox(OK|APPLY|CANCEL);root.addWidget(self.buttons)
        self.buttons.button(APPLY).clicked.connect(self.apply)
        self.buttons.accepted.connect(self.accept_changes);self.buttons.rejected.connect(self.reject)
        self.refresh()

    def current(self):
        item=self.list.currentItem();return item.data(ROLE) if item else None

    def update_buttons(self,*args):
        if not hasattr(self,"remove_button"):return
        k=self.current(); row=self.list.currentRow()
        self.rename_button.setEnabled(bool(k));self.swatch_button.setEnabled(bool(k))
        self.up_button.setEnabled(row>0);self.down_button.setEnabled(0<=row<len(self.palette)-1)
        self.remove_button.setEnabled(bool(k and k!="neutral"))

    def refresh(self,key=None):
        key=key or self.current()
        self.list.blockSignals(True);self.list.clear()
        self.default_combo.blockSignals(True);self.default_combo.clear()
        for k,(name,swatch) in self.palette.items():
            item=W.QListWidgetItem(swatch_icon(swatch),name);item.setData(ROLE,k);self.list.addItem(item)
            if k==key:self.list.setCurrentItem(item)
            self.default_combo.addItem(swatch_icon(swatch),name,k)
        if self.list.currentRow()<0:self.list.setCurrentRow(0)
        if self.default not in self.palette:self.default="neutral"
        self.default_combo.setCurrentIndex(self.default_combo.findData(self.default))
        self.default_combo.blockSignals(False);self.list.blockSignals(False);self.update_buttons()

    def default_changed(self,*args):
        if self.default_combo.currentData() in self.palette:self.default=self.default_combo.currentData()

    def candidate(self,k,name,swatch):
        updated=dict(self.palette);updated[k]=(name,swatch)
        try:self.palette=validate_palette(palette_document(updated),COLORS)
        except ValueError as exc:self.owner.error("Invalid colour",exc);return False
        self.refresh(k);return True

    def add(self):
        name,ok=W.QInputDialog.getText(self,"New colour","Name")
        if not ok:return
        colour=W.QColorDialog.getColor(G.QColor("#8996a7"),self,"Choose colour")
        if colour.isValid():self.candidate(str(uuid.uuid4()),name,colour.name())

    def rename(self):
        k=self.current()
        if not k:return
        name,ok=W.QInputDialog.getText(self,"Rename colour","Name",text=self.palette[k][0])
        if ok:self.candidate(k,name,self.palette[k][1])

    def recolour(self):
        k=self.current()
        if not k:return
        colour=W.QColorDialog.getColor(G.QColor(self.palette[k][1]),self,"Choose colour")
        if colour.isValid():self.candidate(k,self.palette[k][0],colour.name())

    def move(self,delta):
        k=self.current(); row=self.list.currentRow()
        if not k or not 0<=row+delta<len(self.palette):return
        ordered=list(self.palette.items());ordered.insert(row+delta,ordered.pop(row))
        self.palette=dict(ordered);self.refresh(k)

    def remove(self):
        k=self.current()
        if not k or k=="neutral":return
        rows=[(n,v[0]) for n,v in self.palette.items() if n!=k]
        try:notes=self.owner.store.all()
        except Exception as exc:self.owner.error("Cannot read notes",exc);return
        counts={s:sum(n.color==k and n.state==s for n in notes) for s in ("active","archived","trashed")}
        display=", ".join(f"{v} {s}" for s,v in counts.items())
        labels=[name for _,name in rows]
        name,ok=W.QInputDialog.getItem(self,"Remove colour",f"Replacement colour for {self.palette[k][0]} ({display}):",labels,0,False)
        if not ok:return
        target=next(n for n,v in rows if v==name)
        self.replacement={old:target if dest==k else dest for old,dest in self.replacement.items()}
        if k in self.baseline:self.replacement[k]=target
        del self.palette[k]
        if self.default==k:self.default=target
        self.refresh(target)

    def apply(self):
        if not self.owner.apply_catalogue(self.baseline,self.palette,self.replacement,self.default):return False
        self.baseline=dict(self.owner.store.palette);self.palette=dict(self.baseline);self.replacement.clear()
        self.default=self.owner.default_color;self.refresh();return True

    def accept_changes(self):
        if self.apply():self.accept()
