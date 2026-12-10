"""Post a local-file QDropEvent and confirm Encrypt shows the dropped name."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time

from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWebEngineCore import QWebEngineUrlScheme
from PySide6.QtWidgets import QApplication, QWidget

from stillseal.desktop import MainWindow, block_network_linux


def wait(app, test, detail, timeout=12):
    start = time.monotonic()
    while not test():
        if time.monotonic() - start > timeout:
            raise AssertionError(f"Timed out while checking {detail}")
        app.processEvents()
        time.sleep(0.02)


def js(window, app, expression):
    result = []
    window.page.runJavaScript("JSON.stringify((" + expression + ") ?? null)", result.append)
    wait(app, lambda: result, expression[:85])
    return json.loads(result[0])


def drop_target(view, pos):
    child = view.childAt(pos)
    widget = child or view
    while widget is not None:
        if widget.acceptDrops():
            return widget
        widget = widget.parentWidget()
    return None


def post_file_drop(app, widget, path, pos):
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(path))])
    point = pos if isinstance(pos, QPoint) else QPoint(int(pos.x()), int(pos.y()))
    enter = QDragEnterEvent(point, Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton,
                            Qt.KeyboardModifier.NoModifier)
    drop = QDropEvent(QPointF(point), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton,
                      Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(widget, enter)
    QApplication.sendEvent(widget, drop)
    app.processEvents()
    return mime


def child_drop_flags(view):
    rows = []
    for child in view.findChildren(QWidget):
        rows.append((type(child).__name__, child.acceptDrops(), child.objectName() or ""))
    return rows


def run():
    os.umask(0o077)
    scheme = QWebEngineUrlScheme(b"app")
    scheme.setSyntax(QWebEngineUrlScheme.Syntax.Host)
    scheme.setFlags(QWebEngineUrlScheme.Flag.SecureScheme)
    QWebEngineUrlScheme.registerScheme(scheme)
    block_network_linux()
    app = QApplication([])
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    notes = []
    with tempfile.TemporaryDirectory(prefix="stillseal-drop-") as scratch:
        dropped = Path(scratch) / "drop-sample.txt"
        dropped.write_text("fixture drop payload\n", encoding="utf-8")
        window = MainWindow(Path(scratch) / "vault")
        window.resize(1140, 850)
        window.show()
        wait(app, lambda: js(window, app, "!!document.querySelector('#nav-encrypt')"), "page ready")
        window.view._disarm_child_drops()
        app.processEvents()
        flags = child_drop_flags(window.view)
        notes.append(f"view.acceptDrops={window.view.acceptDrops()}")
        notes.append("children=" + ", ".join(f"{name}:{accepts}" for name, accepts, _ in flags) or "none")
        swallowing = [name for name, accepts, _ in flags if accepts]
        if swallowing:
            raise AssertionError("WebEngine children still accept drops: " + ", ".join(swallowing))
        center = window.view.rect().center()
        target = drop_target(window.view, center)
        notes.append(f"qt-drop-target={type(target).__name__ if target else None}")
        if target is not window.view:
            raise AssertionError("Qt drop routing did not land on View")
        post_file_drop(app, window.view, dropped, center)
        wait(app, lambda: "drop-sample.txt" in (js(window, app, "document.querySelector('#pick-input')?.innerText || ''")),
             "Encrypt shows dropped name")
        shown = js(window, app, "document.querySelector('#pick-input')?.innerText || ''")
        files = window.native.files
        if not any(path.name == dropped.name for path in files.values()):
            raise AssertionError(f"Bridge did not store the dropped file: {files}")
        notes.append("posted QDropEvent: page shows " + shown.replace("\n", " | "))
        notes.append(f"bridge tokens={len(files)}")
        window.close()
        app.processEvents()
    print("Drag-drop verification passed.")
    for line in notes:
        print(line)


if __name__ == "__main__":
    try:
        run()
    except Exception as error:
        print("Drag-drop verification failed:", error, file=sys.stderr)
        raise
