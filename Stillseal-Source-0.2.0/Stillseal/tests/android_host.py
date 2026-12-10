"""Drive both directions of Linux and Android JNI interop with local fixtures."""
import os
from pathlib import Path
import subprocess
import tempfile

from stillseal.service import Service

with tempfile.TemporaryDirectory(prefix="stillseal-android-host-") as sandbox:
    root = Path(sandbox)
    password = "fixture-only transfer vault"
    service = Service(root / "linux")
    service.run("createVault", {"password": password})
    recipient = service.run("generateKey", {"name": "Recipient 🧪"})
    signer = service.run("generateKey", {"name": "Signer"})
    category = service.run("savePasswordCategory", {"name": "Desktop 🗝"})
    row = service.run("savePassword", {"entry": {"title": "Only a fixture", "categoryId": category,
                       "password": "initial 🧪 fixture", "favorite": True}})
    service.run("exportBackup", {"password": password}, {"out": root / "desktop.ssvault"})
    (root / "recipient.id").write_text(recipient, encoding="ascii")
    (root / "signer.id").write_text(signer, encoding="ascii")
    folder = root / "Mixed types"
    folder.mkdir()
    (folder / "empty").mkdir()
    files = {"Case.txt": b"one", "case.txt": b"two", "no-extension": b"data", "posix:beta.bin": bytes(range(256))}
    for name, value in files.items():
        (folder / name).write_bytes(value)
    service.run("encrypt", {"mode":"folder", "recipientIds":[recipient], "signerId":signer},
                {"source":folder,"out":root/"desktop.mla"})
    subprocess.run(["java", "--add-opens", "java.base/java.io=ALL-UNNAMED",
                    "-cp", os.environ["STILLSEAL_ANDROID_CLASSPATH"],
                    "-Djava.library.path=" + os.environ["STILLSEAL_ANDROID_JNI"],
                    "org.stillseal.app.AndroidHostAcceptance", root], check=True)
    recovered = Service(root / "from-android")
    recovered.run("importBackup", {"password": "fixture-only transferred vault"}, {"source":root/"android.ssvault"})
    assert recovered.run("listPasswords", {})["categories"][0]["name"] == "Mobile 🧪"
    assert recovered.run("getPassword", {"id": row})["notes"] == "Modified on Android 🗝"
    assert recovered.run("getPassword", {"id": row})["fields"][0]["value"] == "  test  "
    output = root / "recovered-folder"
    output.mkdir()
    result = recovered.run("decrypt", {"mode":"file","privateKeyId":recipient},
                           {"source":root/"android.mla","out":output})
    assert result["signerFingerprint"] == signer
    assert (Path(result["path"]) / "empty").is_dir()
    for name, value in files.items():
        assert (Path(result["path"]) / name).read_bytes() == value
    recovered.vault.lock()
    service.vault.lock()
    print("Linux and Android JNI signed streaming archive and vault recovery passed both ways.")
