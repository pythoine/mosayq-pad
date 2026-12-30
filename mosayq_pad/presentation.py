"""Native presentation helpers. No storage or command-routing responsibilities."""
from .qt import QtCore as C, QtGui as G, QtWidgets as W, q, enum, action_class

ROLE=q("ItemDataRole","UserRole")
_BASE=int(getattr(ROLE,"value",ROLE))
NAV_SECTION=_BASE+20
NAV_HEADER=_BASE+21
NAV_LABEL=_BASE+22
NAV_COUNT=_BASE+23
NAV_INDENT=_BASE+24
NAV_COLLAPSED=_BASE+25
SECTIONS=("notes","planning","folders","tags","storage")
SECTION_LABELS={"notes":"Notes","planning":"Planning","folders":"Folders","tags":"Tags","storage":"Storage"}
QAction=action_class()
QActionGroup=getattr(G,"QActionGroup",None) or W.QActionGroup


class SidebarDelegate(W.QStyledItemDelegate):
    """Use the native item style, with independent title/count geometry."""
    def paint(self,painter,option,index):
        opt=W.QStyleOptionViewItem(option)
        self.initStyleOption(opt,index)
        style=opt.widget.style() if opt.widget else W.QApplication.style()
        rect=C.QRect(opt.rect)
        label=index.data(NAV_LABEL)
        if label is None:
            return super().paint(painter,option,index)
        count=index.data(NAV_COUNT)
        header=bool(index.data(NAV_HEADER))
        indent=int(index.data(NAV_INDENT) or 0)
        selected=bool(opt.state & enum(W.QStyle,"StateFlag","State_Selected"))
        painter.save()
        painter.setClipRect(rect)
        base=W.QStyleOptionViewItem(opt)
        base.text="";base.icon=G.QIcon()
        style.drawControl(enum(W.QStyle,"ControlElement","CE_ItemViewItem"),base,painter,opt.widget)
        margin=4
        left=rect.left()+margin+indent
        right=rect.right()-margin
        fm=G.QFontMetrics(opt.font)
        painter.setFont(opt.font)
        if count is not None:
            number=str(count)
            width=fm.horizontalAdvance(number)+3
            color=opt.palette.color(enum(G.QPalette,"ColorRole","HighlightedText" if selected else "Text"))
            painter.setPen(color)
            painter.drawText(C.QRect(max(left,right-width+1),rect.top(),width,rect.height()),
                             q("AlignmentFlag","AlignRight")|q("AlignmentFlag","AlignVCenter"),number)
            right-=width+6
        if header:
            primitive=enum(W.QStyle,"PrimitiveElement","PE_IndicatorArrowRight" if index.data(NAV_COLLAPSED) else "PE_IndicatorArrowDown")
            arrow=W.QStyleOption()
            arrow.rect=C.QRect(left,rect.center().y()-5,10,10)
            arrow.palette=opt.palette;arrow.state=opt.state
            style.drawPrimitive(primitive,arrow,painter,opt.widget)
            left+=16
        elif not opt.icon.isNull():
            icon_size=min(16,rect.height()-4)
            opt.icon.paint(painter,C.QRect(left,rect.center().y()-icon_size//2,icon_size,icon_size))
            left+=icon_size+5
        painter.setPen(opt.palette.color(enum(G.QPalette,"ColorRole","HighlightedText" if selected else "Text")))
        width=max(0,right-left+1)
        painter.drawText(C.QRect(left,rect.top(),width,rect.height()),
                         q("AlignmentFlag","AlignLeft")|q("AlignmentFlag","AlignVCenter"),
                         fm.elidedText(str(label),q("TextElideMode","ElideRight"),width))
        painter.restore()


class CompactToolButton(W.QToolButton):
    """A native tool button that elides long labels instead of widening a pane."""
    def __init__(self,text="",parent=None,maximum=180):
        super().__init__(parent)
        self.setText(text)
        self.setMaximumWidth(maximum)
        self.setSizePolicy(enum(W.QSizePolicy,"Policy","Preferred"),enum(W.QSizePolicy,"Policy","Fixed"))
        self._maximum=maximum

    def sizeHint(self):
        size=super().sizeHint()
        return C.QSize(min(size.width(),self._maximum),size.height())

    def minimumSizeHint(self):
        size=self.sizeHint()
        return C.QSize(min(size.width(),66),size.height())

    def paintEvent(self,event):
        option=W.QStyleOptionToolButton()
        self.initStyleOption(option)
        reserve=24 if self.menu() else 14
        if not option.icon.isNull():reserve+=option.iconSize.width()+4
        # Native sizeHint includes the actual style-specific arrow/margins.
        # Do not elide if the original label already fits its native hint.
        native=super().sizeHint().width()
        if self.width()<native:
            reserve=max(8,native-self.fontMetrics().horizontalAdvance(option.text))
            option.text=self.fontMetrics().elidedText(option.text,q("TextElideMode","ElideRight"),max(0,self.width()-reserve))
        painter=W.QStylePainter(self)
        painter.drawComplexControl(enum(W.QStyle,"ComplexControl","CC_ToolButton"),option)
        painter.end()


def fill_choice_menu(menu,combo,labels=None):
    """One set of radio actions, backed by the existing combo state and signals."""
    menu.clear()
    group=QActionGroup(menu);group.setExclusive(True)
    for i in range(combo.count()):
        key=combo.itemData(i)
        label=labels.get(key,combo.itemText(i)) if labels else combo.itemText(i)
        action=QAction(str(label).replace("&","&&"),group)
        action.setCheckable(True);action.setChecked(i==combo.currentIndex())
        if not combo.itemIcon(i).isNull():action.setIcon(combo.itemIcon(i))
        action.setEnabled(combo.isEnabled())
        action.triggered.connect(lambda checked=False,index=i:combo.setCurrentIndex(index))
        menu.addAction(action)
    # The group owns the actions; replace and destroy the old one on rebuild.
    previous=getattr(menu,"_choice_group",None)
    menu._choice_group=group
    if previous is not None:previous.deleteLater()


def bind_choice_menu(menu,combo,labels=None):
    def populate():
        fill_choice_menu(menu,combo,labels)
    menu.aboutToShow.connect(populate)
    populate()
    return menu


class ResponsiveNoteActions(W.QWidget):
    """Two native button groups share a row whenever their natural sizes fit."""
    def __init__(self,left,right,parent=None):
        super().__init__(parent)
        self.left=left;self.right=right
        self.row=W.QBoxLayout(enum(W.QBoxLayout,"Direction","LeftToRight"),self)
        self.row.setContentsMargins(0,0,0,0);self.row.setSpacing(6)
        self.row.addWidget(left,0,q("AlignmentFlag","AlignLeft"))
        self.row.addWidget(right,0,q("AlignmentFlag","AlignRight"))
        self.setSizePolicy(enum(W.QSizePolicy,"Policy","Expanding"),enum(W.QSizePolicy,"Policy","Preferred"))
        self._queued=False
        self.reflow()

    def minimumSizeHint(self):
        return C.QSize(max(self.left.minimumSizeHint().width(),self.right.minimumSizeHint().width()),
                       max(self.left.minimumSizeHint().height(),self.right.minimumSizeHint().height()))

    def reflow(self):
        self._queued=False
        both=not self.left.isHidden() and not self.right.isHidden()
        desired=self.left.sizeHint().width()+self.right.sizeHint().width()+self.row.spacing()
        direction=enum(W.QBoxLayout,"Direction","TopToBottom" if both and self.width()<desired else "LeftToRight")
        if self.row.direction()!=direction:
            self.row.setDirection(direction)
            self.updateGeometry()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.reflow()

    def event(self,event):
        result=super().event(event)
        if event.type()==enum(C.QEvent,"Type","LayoutRequest") and hasattr(self,"_queued") and not self._queued:
            self._queued=True
            C.QTimer.singleShot(0,self.reflow)
        return result
