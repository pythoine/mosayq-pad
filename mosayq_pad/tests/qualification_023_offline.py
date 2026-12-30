"""Linux-only optional qualification: deny AF_INET/AF_INET6 socket creation via libseccomp, assert binding, run unittest. Not a runtime dependency."""
import ctypes as c, errno, socket, os, sys, runpy
lib=c.CDLL("libseccomp.so.2",use_errno=True)
lib.seccomp_init.argtypes=[c.c_uint32];lib.seccomp_init.restype=c.c_void_p
lib.seccomp_syscall_resolve_name.argtypes=[c.c_char_p];lib.seccomp_syscall_resolve_name.restype=c.c_int
class Compare(c.Structure):
    _fields_=[("arg",c.c_uint),("op",c.c_int),("datum_a",c.c_uint64),("datum_b",c.c_uint64)]
lib.seccomp_rule_add_array.argtypes=[c.c_void_p,c.c_uint32,c.c_int,c.c_uint,c.POINTER(Compare)]
lib.seccomp_load.argtypes=[c.c_void_p];lib.seccomp_release.argtypes=[c.c_void_p]
ctx=lib.seccomp_init(0x7fff0000);assert ctx
for family in (socket.AF_INET,socket.AF_INET6):
    cmp=Compare(0,4,int(family),0)
    assert lib.seccomp_rule_add_array(ctx,0x00050000|errno.EPERM,lib.seccomp_syscall_resolve_name(b"socket"),1,c.byref(cmp))==0
assert lib.seccomp_load(ctx)==0;lib.seccomp_release(ctx)
for family in (socket.AF_INET,socket.AF_INET6):
    try:socket.socket(family,socket.SOCK_STREAM)
    except PermissionError:print("Socket denied:",family,flush=True)
    else:raise AssertionError("Network isolation failed")
os.environ["QT_QPA_PLATFORM"]="offscreen";os.environ["PYTHONDONTWRITEBYTECODE"]="1";sys.dont_write_bytecode=True
from mosayq_pad.qt import QT_MAJOR, QtCore as C
assert QT_MAJOR == int(os.environ.get("EXPECTED_QT_MAJOR","6")), "Unexpected Qt fallback"
print("PRIMARY binding:", QT_MAJOR, "PyQt:", C.PYQT_VERSION_STR, "Qt runtime:", C.qVersion(), flush=True)
sys.argv=["unittest"]+sys.argv[1:]
runpy.run_module("unittest",run_name="__main__")
