"""Windows Explorer file dialog. Qt's own dialog is not used for this chooser."""
import ctypes
from ctypes import wintypes

_OLE32 = None
_COINIT_APARTMENT = 0x2
_CLSCTX_INPROC_SERVER = 0x1
_CHANGED_MODE = 0x80010106
_CANCELLED = 0x800704C7
_SIGDN_FILESYSPATH = 0x80058000
_FOS_OVERWRITEPROMPT = 0x2
_FOS_NOCHANGEDIR = 0x8
_FOS_PICKFOLDERS = 0x20
_FOS_FORCEFILESYSTEM = 0x40
_FOS_PATHMUSTEXIST = 0x800
_FOS_FILEMUSTEXIST = 0x1000
_OPEN = "{DC1C5A9C-E88A-4dde-A5A1-60F82A20AEF7}"
_SAVE = "{C0B4E2F3-BA21-4773-8DBA-335EC946EB8B}"
_OPEN_IFACE = "{D57C7288-D4AD-4768-BE02-9D969532D960}"
_SAVE_IFACE = "{84BCCD23-5FDE-4CDB-AEA4-AF64B83D78AB}"


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", wintypes.BYTE * 8),
    ]


def _ole32():
    global _OLE32
    if _OLE32 is None:
        library = ctypes.WinDLL("ole32", use_last_error=True)
        library.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        library.CoInitializeEx.restype = ctypes.HRESULT
        library.CoUninitialize.argtypes = []
        library.CoUninitialize.restype = None
        library.CLSIDFromString.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(_GUID)]
        library.CLSIDFromString.restype = ctypes.HRESULT
        library.CoCreateInstance.argtypes = [
            ctypes.POINTER(_GUID), ctypes.c_void_p, wintypes.DWORD,
            ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p),
        ]
        library.CoCreateInstance.restype = ctypes.HRESULT
        library.CoTaskMemFree.argtypes = [ctypes.c_void_p]
        library.CoTaskMemFree.restype = None
        _OLE32 = library
    return _OLE32


def _guid(text):
    value = _GUID()
    _ole32().CLSIDFromString(text, ctypes.byref(value))
    return value


def _call(interface, index, restype, argtypes, *args):
    table = ctypes.cast(interface, ctypes.POINTER(ctypes.c_void_p))[0]
    slot = ctypes.cast(table, ctypes.POINTER(ctypes.c_void_p))[index]
    function = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(slot)
    return function(interface, *args)


def _release(interface):
    if interface:
        _call(interface, 2, ctypes.c_ulong, ())


def _cancelled(error):
    code = getattr(error, "winerror", None)
    if code is None:
        return False
    unsigned = code & 0xFFFFFFFF
    return unsigned in (_CANCELLED, 1223) or code in (1223, -2147023673)


def _com_enter():
    try:
        _ole32().CoInitializeEx(None, _COINIT_APARTMENT)
    except OSError as error:
        if (getattr(error, "winerror", 0) & 0xFFFFFFFF) == _CHANGED_MODE:
            return False
        raise
    return True


def _flags(directory, save):
    flags = _FOS_FORCEFILESYSTEM | _FOS_PATHMUSTEXIST | _FOS_NOCHANGEDIR
    if directory:
        return flags | _FOS_PICKFOLDERS
    if save is not None:
        return flags | _FOS_OVERWRITEPROMPT
    return flags | _FOS_FILEMUSTEXIST


def _result_path(dialog):
    item = ctypes.c_void_p()
    _call(dialog, 20, ctypes.HRESULT, (ctypes.POINTER(ctypes.c_void_p),), ctypes.byref(item))
    try:
        name = ctypes.c_wchar_p()
        _call(
            item, 5, ctypes.HRESULT,
            (ctypes.c_uint, ctypes.POINTER(ctypes.c_wchar_p)),
            _SIGDN_FILESYSPATH, ctypes.byref(name),
        )
        try:
            return name.value or ""
        finally:
            if name:
                _ole32().CoTaskMemFree(ctypes.cast(name, ctypes.c_void_p))
    finally:
        _release(item)


def prepare(title, *, directory=False, save=None):
    """Create the Explorer dialog and return it. Caller must release it. None if COM fails."""
    saving = save is not None and not directory
    clsid = _guid(_SAVE if saving else _OPEN)
    iid = _guid(_SAVE_IFACE if saving else _OPEN_IFACE)
    dialog = ctypes.c_void_p()
    _ole32().CoCreateInstance(
        ctypes.byref(clsid), None, _CLSCTX_INPROC_SERVER, ctypes.byref(iid), ctypes.byref(dialog),
    )
    if not dialog:
        return None
    try:
        current = ctypes.c_uint()
        _call(dialog, 10, ctypes.HRESULT, (ctypes.POINTER(ctypes.c_uint),), ctypes.byref(current))
        _call(dialog, 9, ctypes.HRESULT, (ctypes.c_uint,), current.value | _flags(directory, save))
        _call(dialog, 17, ctypes.HRESULT, (wintypes.LPCWSTR,), str(title or "Choose a file"))
        if saving and save:
            _call(dialog, 15, ctypes.HRESULT, (wintypes.LPCWSTR,), str(save))
    except Exception:
        _release(dialog)
        raise
    return dialog


def probe(title="StillSeal"):
    """Create and release open, save, and folder Explorer dialogs without showing them."""
    entered = _com_enter()
    try:
        for kwargs in ({}, {"save": "sealed.mla"}, {"directory": True}):
            dialog = prepare(title, **kwargs)
            if not dialog:
                return False
            _release(dialog)
        return True
    finally:
        if entered:
            _ole32().CoUninitialize()


def pick_path(owner, title, *, directory=False, save=None):
    """Show Explorer. '' if the person cancels. None if the dialog cannot be created."""
    entered = False
    dialog = None
    try:
        entered = _com_enter()
        dialog = prepare(title, directory=directory, save=save)
    except OSError:
        dialog = None
    if not dialog:
        if entered:
            _ole32().CoUninitialize()
        return None
    try:
        hwnd = wintypes.HWND(int(owner or 0))
        try:
            _call(dialog, 3, ctypes.HRESULT, (wintypes.HWND,), hwnd)
        except OSError as error:
            if _cancelled(error):
                return ""
            return None
        try:
            return _result_path(dialog)
        except OSError:
            return ""
    finally:
        _release(dialog)
        if entered:
            _ole32().CoUninitialize()
