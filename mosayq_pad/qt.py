"""PyQt6 preferred; PyQt5 compatibility for development and older desktops."""
try:
    from PyQt6 import QtCore, QtGui, QtWidgets
    QT_MAJOR = 6
except ImportError:
    from PyQt5 import QtCore, QtGui, QtWidgets
    QT_MAJOR = 5

def enum(owner, group, member):
    return getattr(getattr(owner, group, owner), member)

Qt = QtCore.Qt
def q(group, member):
    return enum(Qt, group, member)

def execute(obj):
    return (getattr(obj, "exec", None) or obj.exec_)()

def action_class():
    return getattr(QtGui, "QAction", None) or QtWidgets.QAction
