"""Drive the actual desktop WebEngine page and native application bridge."""
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import time

from PySide6.QtCore import Qt
from PySide6.QtWebEngineCore import QWebEngineUrlScheme
from PySide6.QtWidgets import QApplication

from stillseal.desktop import MainWindow, block_network_linux

PASSWORD = "fixture-only key vault and login"


def run():
    os.umask(0o077)
    scheme = QWebEngineUrlScheme(b"app")
    scheme.setSyntax(QWebEngineUrlScheme.Syntax.Host)
    scheme.setFlags(QWebEngineUrlScheme.Flag.SecureScheme)
    QWebEngineUrlScheme.registerScheme(scheme)
    if sys.platform == "linux":
        block_network_linux()
        try:
            socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        except PermissionError:
            pass
        else:
            raise AssertionError("An offline socket was allowed")
    app = QApplication([])
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    with tempfile.TemporaryDirectory(prefix="stillseal-gui-") as scratch:
        window = MainWindow(Path(scratch) / "vault")
        window.resize(1140, 850)
        window.show()

        def wait(test, detail):
            start = time.monotonic()
            while not test():
                if time.monotonic() - start > 8:
                    raise AssertionError(f"Timed out while checking {detail}")
                app.processEvents()
                time.sleep(0.015)

        def js(expression):
            result = []
            window.page.runJavaScript("JSON.stringify((" + expression + ") ?? null)", result.append)
            wait(lambda: result, expression[:85])
            return json.loads(result[0])

        def visible(selector):
            return js("!!document.querySelector(" + json.dumps(selector) + ")?.getClientRects().length")

        def click(selector):
            wait(lambda: visible(selector), selector)
            assert js("""(() => {const el = document.querySelector(""" + json.dumps(selector) + """);
                if (el.disabled) return false;
                el.click(); return true;})()"""), selector

        def fill(selector, value):
            assert js("""(() => {const el = document.querySelector(""" + json.dumps(selector) + """);
                el.value = """ + json.dumps(value) + """;
                el.dispatchEvent(new Event('input',{bubbles:true})); return true;})()""")

        def request(op, value):
            js("""(window.qaReply = null, window.stillseal.request(""" + json.dumps(op) + "," + json.dumps(value)
               + """).then(result => window.qaReply = {ok:true,result},
                    err => window.qaReply = {ok:false,message:err.message}), true)""")
            wait(lambda: js("window.qaReply !== null"), op)
            answer = js("window.qaReply")
            assert answer["ok"], answer.get("message")
            return answer["result"]

        try:
            wait(lambda: visible("#nav-encrypt") and visible("#nav-settings") and visible("#nav-vault"), "primary navigation")
            wait(lambda: js("document.querySelector('#page-title') && ['Keys','Encrypt'].includes(document.querySelector('#page-title').textContent)"), "setup or encrypt home")
            wait(lambda: js("document.querySelector('#vault-status').innerText.includes('Not set up')"), "native startup state")
            assert js("getComputedStyle(document.documentElement).colorScheme") == "dark"
            request("createVault", {"password": PASSWORD})
            click("#nav-settings")
            surfaces = []
            for color in ("blue", "green", "red", "purple", "pink", "orange", "yellow"):
                choice = f'.accent-choice[data-accent="{color}"]'
                click(choice)
                wait(lambda: js(f"document.querySelector('{choice}').getAttribute('aria-pressed') === 'true'"),
                     color + " theme")
                surfaces.append(js("""['html', '.sidebar', '.panel', '.accent-choice', 'dialog'].map(
                    selector => getComputedStyle(document.querySelector(selector)).backgroundColor)"""))
                paper = js("""document.querySelector('meta[name="theme-color"]').content""")
                wait(lambda: window.page.backgroundColor().name() == paper, "desktop theme")
                assert window.palette().window().color().name() == paper
            assert all(len(set(colors)) == len(surfaces) for colors in zip(*surfaces))
            assert js("""new Set(Array.from(document.querySelectorAll('.accent-swatch'),
                el => getComputedStyle(el).backgroundColor)).size""") == len(surfaces)
            receiver = request("generateKey", {"name": "Recipient"})
            request("generateKey", {"name": "Other key"})
            click("#nav-encrypt")
            fill("#source-text", "Signed fixture text")
            click("#pick-recipients")
            click(f'[data-recipient="{receiver}"]')
            click("#dialog-submit")
            click("#sign-archive")
            click("#run-action")
            wait(lambda: visible("#result-text"), "encrypted text")
            armor = js("document.querySelector('#result-text').value")
            assert "BEGIN MLA ARCHIVE" in armor and "Signed fixture text" not in armor

            click("#nav-decrypt")
            fill("#source-text", armor)
            click("#pick-private-key")
            assert js("document.querySelector('[name=privateKey]:checked').value") == ""
            wait(lambda: js("Array.from(document.querySelectorAll('[name=privateKey]')).length") == 3, "key options")
            js("document.querySelectorAll('[name=privateKey]')[2].checked = true")
            click("#dialog-submit")
            click("#run-action")
            wait(lambda: visible("#operation-error"), "wrong key rejected")
            assert not visible("#result-text")
            click("#pick-private-key")
            js("Array.from(document.querySelectorAll('[name=privateKey]')).find(r => r.value === " +
               json.dumps(receiver) + ").checked = true")
            click("#dialog-submit")
            click("#run-action")
            wait(lambda: visible("#result-text"), "explicit matching identity")
            assert js("document.querySelector('#result-text').value") == "Signed fixture text"

            click("#copy-result")
            wait(lambda: "BEGIN MLA ARCHIVE" not in app.clipboard().text()
                 and app.clipboard().text() == "Signed fixture text", "native clipboard")
            click("#nav-vault")
            assert not visible("#open-passwords")
            click("#lock-vault")
            wait(lambda: not app.clipboard().text(), "clipboard cleared on lock")
            window.resize(410, 720)
            app.processEvents()
            assert js("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
        finally:
            window.close()
            app.processEvents()
    print("Qt WebEngine GUI acceptance passed.")


if __name__ == "__main__":
    run()
