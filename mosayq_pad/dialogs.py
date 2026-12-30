"""Native dialogs adapted from the Suite Pythoine Nuxpad 2.4.0 layout."""
import html
import re
from . import APP_NAME, VERSION
from .qt import QtCore as C, QtGui as G, QtWidgets as W, q, enum, QT_MAJOR

_TOKEN=re.compile(r"[a-z0-9]+|[^\w\s+]",re.IGNORECASE)
_ALIASES={"control":"ctrl","ctrl":"ctrl","ctl":"ctrl","escape":"esc","delete":"del","return":"enter"}

def shortcut_tokens(value):
    return tuple(_ALIASES.get(token,token) for token in _TOKEN.findall(value.casefold()))

def shortcut_query_matches(query,tokens):
    requested=shortcut_tokens(query)
    return bool(requested) and all(token in tokens for token in requested)


def shortcut_catalog(window):
    """Recursively retain the live AppMenu taxonomy and all assigned aliases."""
    def collect(menu):
        entries=[]
        for action in menu.actions():
            if action.menu() is not None:entries.extend(collect(action.menu()))
            elif not action.isSeparator():
                for key in action.shortcuts():
                    shortcut=key.toString(enum(G.QKeySequence,"SequenceFormat","NativeText")).strip()
                    if shortcut:entries.append((action.text(),shortcut))
        return entries
    catalog={a.text().replace("&",""):collect(a.menu()) for a in window.menuBar().actions() if a.menu()}
    # Existing scoped interactions are not QAction bindings. Retain their discovery.
    catalog["Navigate"] += [("Search history (search field)","Alt+Down"),
        ("Follow note link in Edit","Ctrl+click"),("Select all visible (note browser)","Ctrl+A"),
        ("Toggle / range selection (note browser)","Ctrl+click / Shift+click"),
        ("Clear multiple selection (note browser)","Esc")]
    catalog["Edit"] += [("Close Find in Note","Esc"),("Add checklist item","Ctrl+Enter")]
    return catalog


def show_shortcuts(window):
    if window.shortcuts_dialog is not None:
        window.shortcuts_dialog.show();window.shortcuts_dialog.raise_();window.shortcuts_dialog.activateWindow()
        return window.shortcuts_dialog
    dialog=W.QDialog(window);dialog.setObjectName("keyboardShortcutsDialog")
    dialog.setAttribute(q("WidgetAttribute","WA_DeleteOnClose"),True)
    dialog.setWindowTitle(f"Keyboard Shortcuts — {APP_NAME}");dialog.setWindowIcon(window.windowIcon())
    dialog.setModal(False);dialog.resize(700,560)
    outer=W.QVBoxLayout(dialog);filter_row=W.QHBoxLayout()
    search=W.QLineEdit(dialog);search.setPlaceholderText("Search commands or shortcuts")
    search.setClearButtonEnabled(True);search.setAccessibleName("Search keyboard shortcuts")
    catalog=shortcut_catalog(window)
    category=W.QComboBox(dialog);category.setObjectName("keyboardShortcutsMenu")
    category.setAccessibleName("Shortcut menu");category.addItems(["All",*catalog]);category.setCurrentIndex(0)
    filter_row.addWidget(search,1);filter_row.addWidget(W.QLabel("Menu:",dialog));filter_row.addWidget(category)
    outer.addLayout(filter_row)
    rows=[];seen=set()
    for menu_name,entries in catalog.items():
        for label,shortcut in entries:
            clean=label.replace("&","").replace("…","").strip()
            if not shortcut or not clean or (clean,shortcut) in seen:continue
            seen.add((clean,shortcut))
            rows.append((menu_name,clean,shortcut,clean.casefold(),shortcut_tokens(shortcut)))
    rows.sort(key=lambda row:row[1].casefold())
    table=W.QTableWidget(len(rows),2,dialog);dialog.table=table
    table.setAlternatingRowColors(True);table.setHorizontalHeaderLabels(["Command","Shortcut"])
    table.horizontalHeader().setStretchLastSection(True);table.verticalHeader().setVisible(False)
    table.setEditTriggers(enum(W.QAbstractItemView,"EditTrigger","NoEditTriggers"))
    table.setSelectionBehavior(enum(W.QAbstractItemView,"SelectionBehavior","SelectRows"))
    for i,(_,label,shortcut,_,_) in enumerate(rows):
        table.setItem(i,0,W.QTableWidgetItem(label));table.setItem(i,1,W.QTableWidgetItem(shortcut))
    table.resizeColumnsToContents();outer.addWidget(table,1)
    no_matches=W.QLabel("No matching shortcuts.",dialog);no_matches.setAlignment(q("AlignmentFlag","AlignCenter"))
    no_matches.hide();outer.addWidget(no_matches)
    def apply_filter():
        query=search.text().strip().casefold();selected=category.currentText();any_visible=False
        for i,(menu_name,_,_,label_search,tokens) in enumerate(rows):
            visible=(selected=="All" or selected==menu_name) and (not query or query in label_search or shortcut_query_matches(query,tokens))
            table.setRowHidden(i,not visible);any_visible=any_visible or visible
        table.setVisible(any_visible);no_matches.setVisible(not any_visible)
    search.textChanged.connect(apply_filter);category.currentTextChanged.connect(apply_filter);apply_filter()
    buttons=W.QDialogButtonBox(enum(W.QDialogButtonBox,"StandardButton","Ok"),dialog)
    buttons.button(enum(W.QDialogButtonBox,"StandardButton","Ok")).setText("OK")
    buttons.accepted.connect(dialog.close);outer.addWidget(buttons)
    dialog.finished.connect(lambda _:setattr(window,"shortcuts_dialog",None))
    window.shortcuts_dialog=dialog;dialog.show();dialog.raise_();dialog.activateWindow()
    search.setFocus(q("FocusReason","ShortcutFocusReason"))
    return dialog


def show_about(window,icon_path):
    if window.about_dialog is not None:
        window.about_dialog.show();window.about_dialog.raise_();window.about_dialog.activateWindow()
        return window.about_dialog
    dialog=W.QDialog(window);dialog.setAttribute(q("WidgetAttribute","WA_DeleteOnClose"),True)
    dialog.setWindowTitle(f"About — {APP_NAME}");dialog.setWindowIcon(window.windowIcon());dialog.setModal(False)
    dialog.setMinimumSize(640,480);dialog.resize(640,480)
    layout=W.QVBoxLayout(dialog);layout.setContentsMargins(24,22,24,18);layout.setSpacing(10)
    logo=W.QLabel(dialog);logo.setAlignment(q("AlignmentFlag","AlignCenter"));pixmap=G.QPixmap(str(icon_path))
    if not pixmap.isNull():
        logo.setPixmap(pixmap.scaled(112,112,q("AspectRatioMode","KeepAspectRatio"),q("TransformationMode","SmoothTransformation")))
        layout.addWidget(logo)
    def label(text,rich=False,wrap=False):
        w=W.QLabel(text,dialog);w.setAlignment(q("AlignmentFlag","AlignCenter"))
        if rich:w.setTextFormat(q("TextFormat","RichText"))
        w.setWordWrap(wrap);layout.addWidget(w);return w
    label(f"<h2>{APP_NAME}</h2>",True);label(f"Version {VERSION}")
    label("<b>Friendly. Fast. Focused.</b>",True)
    label("An offline, colour-organised notes and checklists application, inspired by ColorNote and Microsoft To Do.",wrap=True)
    location=html.escape(str(window.store.path.parent.resolve()))
    repo="https://github.com/pythoine/mosayq-pad"
    details=label(f'<a href="{repo}">{repo}</a><br>'
        f'Built with Python and PyQt{QT_MAJOR}.<br>'
        f'<b>Current data location:</b> {location}<br><br>'
        'Copyright © 2026 Bruno Machado (<a href="https://github.com/brunonlinespace/">brunonlinespace</a>)<br>'
        'Licensed under the GNU General Public License v3 or later.',True,True)
    # Native platform palette, including link and visited-link contrast.
    details.setOpenExternalLinks(True);details.setTextInteractionFlags(q("TextInteractionFlag","TextBrowserInteraction"))
    buttons=W.QDialogButtonBox(enum(W.QDialogButtonBox,"StandardButton","Ok"),dialog)
    buttons.accepted.connect(dialog.close);layout.addWidget(buttons)
    dialog.finished.connect(lambda _:setattr(window,"about_dialog",None))
    window.about_dialog=dialog;dialog.show()
    return dialog
