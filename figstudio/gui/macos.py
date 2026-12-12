"""macOS only: make the menu bar and Dock say "Figure Studio" instead of "Python"."""
from __future__ import annotations

import ctypes
import ctypes.util
import sys


def set_app_name(name: str) -> bool:
    """Patch the running process's bundle name. Call before creating the QApplication."""
    if sys.platform != "darwin":
        return False
    try:
        objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
        ctypes.cdll.LoadLibrary(ctypes.util.find_library("Foundation"))
        objc.objc_getClass.restype = ctypes.c_void_p
        objc.objc_getClass.argtypes = [ctypes.c_char_p]
        objc.sel_registerName.restype = ctypes.c_void_p
        objc.sel_registerName.argtypes = [ctypes.c_char_p]
        send = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))
        send_str = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p)(("objc_msgSend", objc))
        send_2 = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))
        sel = objc.sel_registerName
        bundle = send(objc.objc_getClass(b"NSBundle"), sel(b"mainBundle"))
        info = send(bundle, sel(b"infoDictionary"))
        if not info:
            return False
        nsstring = objc.objc_getClass(b"NSString")
        value = send_str(nsstring, sel(b"stringWithUTF8String:"), name.encode())
        for key in (b"CFBundleName", b"CFBundleDisplayName"):
            send_2(info, sel(b"setObject:forKey:"), value, send_str(nsstring, sel(b"stringWithUTF8String:"), key))
        return True
    except Exception:
        return False
