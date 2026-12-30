"""Platform-owned palette simulation for offscreen GUI tests only."""
from contextlib import contextmanager
from mosayq_pad.qt import QtGui as G,enum

@contextmanager
def platform_palette(app,mode):
    original=G.QPalette(app.palette())
    style=app.style().objectName()
    pal=G.QPalette(original)
    if mode!="System":
        dark=mode=="Dark"
        colours={"Window":"#222222" if dark else "#f5f5f5","WindowText":"#ffffff" if dark else "#111111",
            "Base":"#101010" if dark else "#ffffff","Text":"#eeeeee" if dark else "#111111",
            "Button":"#333333" if dark else "#eeeeee","ButtonText":"#eeeeee" if dark else "#111111",
            "Highlight":"#6442aa" if dark else "#204b85","HighlightedText":"#ffffff",
            "Link":"#99ccff" if dark else "#163c78","AlternateBase":"#282828" if dark else "#ededed"}
        for role,value in colours.items():pal.setColor(enum(G.QPalette,"ColorRole",role),G.QColor(value))
    try:
        # Impersonate platform changes, not an app feature.
        app.setPalette(pal);app.processEvents()
        yield pal
        assert app.style().objectName()==style
        assert app.palette()==pal
    finally:app.setPalette(original);app.processEvents()
