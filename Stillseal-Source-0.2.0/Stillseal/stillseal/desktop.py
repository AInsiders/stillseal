"""An offline, local-only Qt shell for the recovered Stillseal interface."""
import ctypes
import errno
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QByteArray, QBuffer, QEvent, QFile, QIODevice, QMimeData, QObject, QSettings, QTimer, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QIcon, QPalette
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import (
    QWebEnginePage, QWebEnginePermission, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor,
    QWebEngineUrlRequestJob, QWebEngineUrlScheme, QWebEngineUrlSchemeHandler,
    qWebEngineChromiumSecurityPatchVersion, qWebEngineChromiumVersion, qWebEngineVersion,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow, QMessageBox, QWidget

from . import archive, shred
from .decryption_keys import DecryptionKeyError
from .service import Service
from .vault import VaultError

HOME_URL = QUrl("app://stillseal/index.html")
CSP = (b"default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; "
       b"connect-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-src 'none'")
MIME = {".html": b"text/html", ".js": b"text/javascript", ".css": b"text/css", ".woff2": b"font/woff2",
        ".webp": b"image/webp", ".svg": b"image/svg+xml", ".png": b"image/png"}
SENSITIVE = {"encrypt", "decrypt", "showQR"}
CLIPBOARD_MARK = "application/x-stillseal-clipboard-owner"


def _json(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"))


def _message(error):
    if isinstance(error, (VaultError, archive.ArchiveError, DecryptionKeyError)):
        return str(error)
    if isinstance(error, FileExistsError):
        return "A file or folder already uses that name. Choose a different destination."
    if isinstance(error, PermissionError):
        return "Access denied. Check the selected file or directory."
    if isinstance(error, OSError) and error.errno == errno.ENOSPC:
        return "The destination ran out of space."
    return "Stillseal could not complete the operation. Check the input and destination."


def block_network_linux():
    """Prevent use of IPv4, IPv6 and packet sockets across the process tree."""
    if sys.platform != "linux":
        return
    lib = ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_syscall_resolve_name.restype = ctypes.c_int
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    lib.seccomp_release.argtypes = [ctypes.c_void_p]

    class Comparison(ctypes.Structure):
        _fields_ = [("arg", ctypes.c_uint), ("op", ctypes.c_int),
                    ("first", ctypes.c_uint64), ("second", ctypes.c_uint64)]

    lib.seccomp_rule_add_array.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint, ctypes.POINTER(Comparison)
    ]
    context = lib.seccomp_init(0x7FFF0000)
    if not context:
        raise VaultError("Linux could not initialize the network sandbox.")
    try:
        for call in (b"socket", b"socketpair"):
            number = lib.seccomp_syscall_resolve_name(call)
            for family in (2, 10, 17):
                rule = Comparison(0, 4, family, 0)
                if number < 0 or lib.seccomp_rule_add_array(context, 0x00050000 | errno.EPERM, number, 1, ctypes.byref(rule)):
                    raise VaultError("Linux could not configure the network sandbox.")
        if lib.seccomp_load(context):
            raise VaultError("Linux could not apply the network sandbox.")
    finally:
        lib.seccomp_release(context)


class Resources(QWebEngineUrlSchemeHandler):
    def requestStarted(self, job):
        url = job.requestUrl()
        name = url.path().lstrip("/")
        if url.host() != "stillseal" or job.requestMethod() != b"GET" or url.hasQuery() or not all(
                re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*", part) for part in name.split("/")):
            job.fail(QWebEngineUrlRequestJob.Error.RequestDenied)
            return
        if name == "qwebchannel.js":
            source = QFile(":/qtwebchannel/qwebchannel.js")
            if not source.open(QIODevice.OpenModeFlag.ReadOnly):
                job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
                return
            data = source.readAll()
        else:
            ui = archive.ROOT / "ui"
            resource = (ui / ("desktop-api.js" if name == "api.js" else name)).resolve()
            if not resource.is_relative_to(ui) or resource.suffix not in MIME or not resource.is_file():
                job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
                return
            contents = resource.read_bytes()
            if name == "index.html":
                contents = contents.replace(b'<script src="./api.js" defer></script>',
                    b'<script src="./qwebchannel.js" defer></script><script src="./api.js" defer></script>')
                contents = contents.replace(b'<link rel="stylesheet" href="./mobile.css" />', b'')
            elif name == "app.js":
                contents = contents.replace(b"Biometric unlock", b"Hardware unlock")
                contents = contents.replace(b"Use biometrics", b"Use a security key")
            data = QByteArray(contents)
        buffer = QBuffer(job)
        buffer.setData(data)
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        job.setAdditionalResponseHeaders({QByteArray(b"Content-Security-Policy"): QByteArray(CSP),
                                         QByteArray(b"Cache-Control"): QByteArray(b"no-store")})
        job.reply(MIME[Path(name).suffix], buffer)


class Offline(QWebEngineUrlRequestInterceptor):
    def interceptRequest(self, info):
        url = info.requestUrl()
        if not ((url.scheme() == "app" and url.host() == "stillseal") or
                (url.scheme() == "data" and url.toString().startswith("data:image/"))):
            info.block(True)


class Page(QWebEnginePage):
    def acceptNavigationRequest(self, url, navigation_type, is_main_frame):
        return bool(is_main_frame and url == HOME_URL)

    def createWindow(self, kind):
        return None

    def javaScriptConsoleMessage(self, level, message, line, source):
        pass


class View(QWebEngineView):
    def __init__(self, native, parent):
        super().__init__(parent)
        self.native = native
        self.setAcceptDrops(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self._disarm_child_drops()

    def _disarm_child_drops(self, widget=None):
        root = self if widget is None else widget
        if root is not self:
            root.setAcceptDrops(False)
        for child in root.findChildren(QWidget):
            child.setAcceptDrops(False)

    def childEvent(self, event):
        super().childEvent(event)
        if event.type() == QEvent.Type.ChildAdded:
            child = event.child()
            if isinstance(child, QWidget):
                self._disarm_child_drops(child)

    def showEvent(self, event):
        super().showEvent(event)
        self._disarm_child_drops()

    def dragEnterEvent(self, event):
        links = event.mimeData().urls()
        if len(links) == 1 and links[0].isLocalFile():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dropEvent(self, event):
        links = event.mimeData().urls()
        if len(links) == 1 and links[0].isLocalFile():
            self.native.drop(links[0].toLocalFile())
            event.acceptProposedAction()
        else:
            event.ignore()


class Bridge(QObject):
    reply = Signal(str, bool, str)
    notify = Signal(str, str)
    completed = Signal(str, int, str, bool, object)
    progress = Signal(int, int, str)

    def __init__(self, window, directory):
        super().__init__(window)
        self.window = window
        self.service = Service(directory)
        self.latest = self.service.vault.status()
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.epoch = 0
        self.busy = False
        self.cancel = threading.Event()
        self.last_activity = time.monotonic()
        self.files = {}
        self.clipboard = QApplication.clipboard()
        self.clip_item = None
        self.clip_timer = QTimer(self)
        self.clip_timer.setSingleShot(True)
        self.clip_timer.timeout.connect(self._clear_clip)
        self.privacy = QTimer(self)
        self.privacy.setInterval(500)
        self.privacy.timeout.connect(self._idle)
        self.privacy.start()
        self.completed.connect(self._complete)
        self.progress.connect(self._progress)

    @Slot(str, str, str, str, str)
    def setThemeColors(self, paper, card, field, ink, accent):
        if not all(re.fullmatch(r"#[0-9a-fA-F]{6}", value) for value in (paper, card, field, ink, accent)):
            return
        self.window.page.setBackgroundColor(QColor(paper))
        role = QPalette.ColorRole
        palette = self.window.palette()
        for color_role, value in (
            (role.Window, paper), (role.Base, field), (role.AlternateBase, card), (role.Button, card),
            (role.WindowText, ink), (role.Text, ink), (role.ButtonText, ink),
            (role.Highlight, accent), (role.HighlightedText, paper), (role.Link, accent),
        ):
            palette.setColor(color_role, QColor(value))
        self.window.setPalette(palette)

    def _clear_clip(self):
        if self.clip_item is not None:
            item = self.clipboard.mimeData()
            if item is not None and bytes(item.data(CLIPBOARD_MARK)) == self.clip_item:
                self.clipboard.clear()
        self.clip_item = None
        self.clip_timer.stop()
        if self.clipboard.supportsSelection() and self.clipboard.ownsSelection():
            self.clipboard.clear(self.clipboard.Mode.Selection)

    def _copy(self, text):
        if not isinstance(text, str) or len(text) > 12 * 1024 ** 2:
            raise VaultError("This text is too large to copy.")
        self._clear_clip()
        value = QMimeData()
        value.setText(text)
        mark = secrets.token_bytes(16)
        value.setData(CLIPBOARD_MARK, mark)
        if os.name == "nt":
            for marker in ("CanIncludeInClipboardHistory", "CanUploadToCloudClipboard"):
                value.setData(f'application/x-qt-windows-mime;value="{marker}"', b"\x00\x00\x00\x00")
        self.clipboard.setMimeData(value)
        self.clip_item = mark
        self.clip_timer.start(45000)

    def _lock(self):
        self.epoch += 1
        self.cancel.set()
        self.files.clear()
        self._clear_clip()
        self.latest = {**self.latest, "unlocked": False, "locked": True, "identities": [], "contacts": []}
        self.notify.emit("lock", "{}")
        self.notify.emit("state", _json(self.latest))
        self.executor.submit(self.service.vault.lock)

    def _idle(self):
        if self.latest["unlocked"] and time.monotonic() - self.last_activity >= 300:
            self._lock()

    def _register(self, value):
        path = archive.safe_local(value)
        info = path.stat()
        if not stat.S_ISREG(info.st_mode):
            raise VaultError("Choose a regular file.")
        if len(self.files) >= 32:
            self.files.pop(next(iter(self.files)))
        token = secrets.token_hex(16)
        self.files[token] = path
        return {"kind": "file", "name": path.name,
                "size": info.st_size, "token": token}

    def drop(self, value):
        if not self.busy:
            try:
                record = self._register(value)
            except Exception as error:
                record = {"error": _message(error)}
            self.notify.emit("drop", _json(record))

    def _pick(self, title, *, directory=False, save=None):
        if os.name == "nt":
            from .windows_picker import pick_path
            chosen = pick_path(int(self.window.winId()), title, directory=directory, save=save)
            if chosen is not None:
                return chosen
        if directory:
            return QFileDialog.getExistingDirectory(self.window, title)
        if save is not None:
            return QFileDialog.getSaveFileName(self.window, title, save)[0]
        return QFileDialog.getOpenFileName(self.window, title)[0]

    def _paths(self, op, data):
        if op in {"importPrivate", "importPublic", "importBackup", "importIdentityBackup"}:
            value = self._pick("Choose a key or vault backup")
            return {"source": Path(value)} if value else None
        defaults = {"exportBackup": "Stillseal-backup.ssvault", "exportIdentityBackup": "Stillseal-key.ssvault",
                    "exportPublic": "recipient.mlapub", "saveText": "sealed.txt" if data.get("encrypted") else "message.txt"}
        if op in defaults:
            value = self._pick("Save as", save=defaults[op])
            return {"out": Path(value)} if value else None
        if op in {"encrypt", "decrypt"} and data.get("mode") != "text":
            source = self.files.get(data.get("token"))
            if source is None:
                raise VaultError("Select the source file again.")
            if op == "encrypt":
                value = self._pick("Save encrypted archive", save="sealed.mla")
            else:
                value = self._pick("Choose where to restore the file or folder", directory=True)
            return {"source": source, "out": Path(value)} if value else None
        return {}

    @Slot(str, str, str)
    def request(self, ident, op, raw):
        claimed = False
        try:
            if len(raw) > 75 * 1024 ** 2:
                raise VaultError("The request exceeds the supported size.")
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise VaultError("Invalid request.")
            if op == "lockVault":
                self._lock()
                self.reply.emit(ident, True, "true")
                return
            if op == "cancel":
                self.cancel.set()
                self.reply.emit(ident, True, "true")
                return
            if op == "touch":
                self._idle()
                self.last_activity = time.monotonic()
                if self.latest["unlocked"] and not self.busy:
                    self.executor.submit(self.service.vault.touch)
                self.reply.emit(ident, True, "true")
                return
            if self.busy:
                if op == "state":
                    self.reply.emit(ident, True, _json(self.latest))
                    return
                raise VaultError("Wait for the current operation to finish.")
            self._idle()
            self.last_activity = time.monotonic()
            if op == "copy":
                if not self.latest["unlocked"]:
                    raise VaultError("Unlock your vault first.")
                self._copy(data.get("text"))
                self.reply.emit(ident, True, "true")
                return
            claimed = self.busy = True
            epoch = self.epoch
            if op == "pickInput":
                if data.get("mode") == "folder":
                    raise VaultError("Choose a file or text. Folder encryption is not available.")
                title = "Choose input"
                value = self._pick(title, directory=False)
                result = self._register(value) if value and epoch == self.epoch else None
                self.busy = False
                self.reply.emit(ident, True, _json(result))
                return
            paths = self._paths(op, data)
            if paths is None or epoch != self.epoch:
                self.busy = False
                self.reply.emit(ident, True, "null")
                return
            if (op == "encrypt" and data.get("shredOriginal") is True and data.get("mode") == "file"
                    and paths.get("source") is not None and paths.get("out") is not None):
                if not self._confirm_shred(paths["source"], paths["out"]):
                    self.busy = False
                    self.reply.emit(ident, True, "null")
                    return
            self.cancel = threading.Event()
            cancel = self.cancel
            last_signal = 0.0

            def update(done, total, message=None):
                nonlocal last_signal
                now = time.monotonic()
                if message or (now - last_signal > 0.1 and total > 0):
                    last_signal = now
                    percent = min(99, done * 100 // total) if total else 0
                    self.progress.emit(epoch, percent, message or "")

            def perform():
                try:
                    result = self.service.run(op, data, paths, cancel, update)
                    ok = True
                except Exception as error:
                    result = _message(error)
                    ok = False
                self.completed.emit(ident, epoch, op, ok, result)

            self.executor.submit(perform)
        except Exception as error:
            if claimed:
                self.busy = False
            self.reply.emit(ident, False, _json(_message(error)))

    @Slot(int, int, str)
    def _progress(self, epoch, percent, message):
        if epoch == self.epoch:
            payload = {"percent": percent}
            if message:
                payload["message"] = message
            self.notify.emit("progress", _json(payload))

    def _confirm_shred(self, source, destination):
        box = QMessageBox(self.window)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Shred original after encryption?")
        box.setText("Overwrite the original file after the archive is saved and verified?")
        box.setInformativeText(shred.confirm_text(source, Path(destination).resolve()))
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        return box.exec() == QMessageBox.StandardButton.Yes

    @Slot(str, int, str, bool, object)
    def _complete(self, ident, epoch, op, success, value):
        self.busy = False
        if epoch != self.epoch:
            self.reply.emit(ident, False, _json("The vault was locked."))
            return
        state = self.service.vault.status()
        if self.latest["unlocked"] and not state["unlocked"]:
            self._clear_clip()
            self.files.clear()
            self.notify.emit("lock", "{}")
        self.latest = state
        self.notify.emit("state", _json(state))
        if success and op in SENSITIVE and not state["unlocked"]:
            success, value = False, "Unlock the vault to view this result."
        self.reply.emit(ident, success, _json(value))

    def shutdown(self):
        self._lock()
        self.executor.shutdown(wait=True)


class MainWindow(QMainWindow):
    def __init__(self, directory):
        super().__init__()
        self.setWindowTitle("StillSeal")
        self.resize(1180, 820)
        self.setMinimumSize(390, 450)
        self.setWindowIcon(QIcon(str(archive.ROOT / "ui/assets/logo.png")))
        self.native = Bridge(self, directory)
        self.profile = QWebEngineProfile(self)
        self.profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.NoCache)
        self.profile.setSpellCheckEnabled(False)
        self.profile.downloadRequested.connect(lambda item: item.cancel())
        self.interceptor = Offline(self.profile)
        self.profile.setUrlRequestInterceptor(self.interceptor)
        self.resources = Resources(self.profile)
        self.profile.installUrlSchemeHandler(b"app", self.resources)
        self.view = View(self.native, self)
        self.page = Page(self.profile, self.view)
        self.page.setBackgroundColor(QColor("#0c161e"))
        self.page.permissionRequested.connect(self._permission)
        self.view.setPage(self.page)
        self.page.loadFinished.connect(lambda *_: self.view._disarm_child_drops())
        self.channel = QWebChannel(self.page)
        self.channel.registerObject("native", self.native)
        self.page.setWebChannel(self.channel)
        self.setCentralWidget(self.view)
        settings = self.page.settings()
        for name in ("JavascriptCanOpenWindows", "JavascriptCanAccessClipboard", "JavascriptCanPaste",
                     "LocalStorageEnabled", "LocalContentCanAccessRemoteUrls", "LocalContentCanAccessFileUrls",
                     "HyperlinkAuditingEnabled", "PluginsEnabled", "ScreenCaptureEnabled", "DnsPrefetchEnabled",
                     "NavigateOnDropEnabled", "AllowRunningInsecureContent", "BackForwardCacheEnabled"):
            settings.setAttribute(getattr(QWebEngineSettings.WebAttribute, name), False)
        self.view.setUrl(HOME_URL)

    def _permission(self, request):
        if (request.origin().scheme() == HOME_URL.scheme() and request.origin().host() == HOME_URL.host()
                and request.permissionType() == QWebEnginePermission.PermissionType.MediaVideoCapture
                and QMessageBox.question(self, "Scan a public key", "Allow camera access for this scan?",
                                         defaultButton=QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes):
            request.grant()
        else:
            request.deny()

    def closeEvent(self, event):
        self.native.shutdown()
        from shiboken6 import delete
        self.page.setWebChannel(None)
        delete(self.page)
        super().closeEvent(event)


def main():
    os.umask(0o077)
    if (qWebEngineVersion(), qWebEngineChromiumVersion(), qWebEngineChromiumSecurityPatchVersion()) != (
        "6.140.0", "140.0.7339.264", "157.0.8103.50",
    ):
        app = QApplication([sys.argv[0]])
        QMessageBox.critical(None, "StillSeal could not start", "Install the complete build with its verified renderer.")
        return 1
    for name in ("QTWEBENGINE_REMOTE_DEBUGGING", "QTWEBENGINE_DISABLE_SANDBOX"):
        os.environ.pop(name, None)
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (
        "--disable-background-networking --disable-component-update --disable-sync --no-pings "
        "--disable-crash-reporter --disable-breakpad --disable-logging --disable-quic "
        "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"
    )
    if sys.platform == "linux":
        import resource
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    scheme = QWebEngineUrlScheme(b"app")
    scheme.setSyntax(QWebEngineUrlScheme.Syntax.Host)
    scheme.setFlags(QWebEngineUrlScheme.Flag.SecureScheme)
    QWebEngineUrlScheme.registerScheme(scheme)
    try:
        block_network_linux()
    except (OSError, VaultError) as error:
        app = QApplication([sys.argv[0]])
        QMessageBox.critical(None, "StillSeal could not start", _message(error))
        return 1
    with tempfile.TemporaryDirectory(prefix="stillseal-settings-") as temporary:
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        for form in (QSettings.Format.NativeFormat, QSettings.Format.IniFormat):
            QSettings.setPath(form, QSettings.Scope.UserScope, temporary)
        return _show()


def _show():
    app = QApplication([sys.argv[0]])
    app.setApplicationName("StillSeal")
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    palette = QPalette()
    for role, color in (
        (QPalette.ColorRole.Window, "#101a24"), (QPalette.ColorRole.Base, "#0e1822"),
        (QPalette.ColorRole.Button, "#17202a"), (QPalette.ColorRole.WindowText, "#e6eaf0"),
        (QPalette.ColorRole.Text, "#e6eaf0"), (QPalette.ColorRole.ButtonText, "#e6eaf0"),
        (QPalette.ColorRole.Highlight, "#0092ff"), (QPalette.ColorRole.HighlightedText, "#041018"),
    ):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    default = Path(os.environ.get("LOCALAPPDATA", Path.home())) if os.name == "nt" else (
        Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    )
    try:
        window = MainWindow(default / "stillseal-rebuilt")
    except (OSError, VaultError) as error:
        QMessageBox.critical(None, "StillSeal could not start", _message(error))
        return 1
    window.show()
    return app.exec()
