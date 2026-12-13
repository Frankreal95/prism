"""Isolated macOS PDF export using the installed LibreOfficeKit C API."""
import ctypes as c
import os
import sys
from pathlib import Path

CONTENTS = Path("/Applications/LibreOffice.app/Contents")


# Only the stable prefix of the two LibreOfficeKit.h method tables is needed.
class Office(c.Structure):
    _fields_ = [
        ("size", c.c_size_t),
        ("destroy", c.CFUNCTYPE(None, c.c_void_p)),
        ("load", c.CFUNCTYPE(c.c_void_p, c.c_void_p, c.c_char_p)),
        ("error", c.CFUNCTYPE(c.c_char_p, c.c_void_p)),
    ]


class Document(c.Structure):
    _fields_ = [
        ("size", c.c_size_t),
        ("destroy", c.CFUNCTYPE(None, c.c_void_p)),
        ("save_as", c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_char_p, c.c_char_p, c.c_char_p)),
    ]


def export_pdf(source, target):
    os.environ.update(SAL_USE_VCLPLUGIN="svp",
                      URE_BOOTSTRAP="vnd.sun.star.pathname:" + str(CONTENTS / "Resources/fundamentalrc"))
    lib = c.CDLL(str(CONTENTS / "Frameworks/libmergedlo.dylib"), mode=c.RTLD_GLOBAL)
    init = lib.libreofficekit_hook_2
    init.restype = c.c_void_p
    init.argtypes = [c.c_char_p, c.c_char_p]
    handle = init(os.fsencode(CONTENTS / "MacOS"), (target.parent / "kit-profile").as_uri().encode())
    if not handle:
        raise RuntimeError("LibreOfficeKit initialization failed")
    office = c.cast(handle, c.POINTER(c.POINTER(Office))).contents.contents
    try:
        doc = office.load(handle, source.resolve().as_uri().encode())
        if not doc:
            raise RuntimeError(office.error(handle))
        methods = c.cast(doc, c.POINTER(c.POINTER(Document))).contents.contents
        try:
            if not methods.save_as(doc, target.as_uri().encode(), b"pdf", None):
                raise RuntimeError(office.error(handle))
        finally:
            methods.destroy(doc)
    finally:
        office.destroy(handle)


if __name__ == "__main__":
    export_pdf(Path(sys.argv[1]), Path(sys.argv[2]))
