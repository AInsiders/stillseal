"""Drive both directions of Linux and Android JNI interop with local fixtures."""
import os
from pathlib import Path
import subprocess
import tempfile

from stillseal import archive
from stillseal.service import Service

with tempfile.TemporaryDirectory(prefix="stillseal-android-host-") as sandbox:
    root = Path(sandbox)
    password = "fixture-only transfer vault"
    service = Service(root / "linux")
    service.run("createVault", {"password": password})
    recipient = service.run("generateKey", {"name": "Recipient 🧪"})
    signer = service.run("generateKey", {"name": "Signer"})
    service.run("exportBackup", {"password": password}, {"out": root / "desktop.ssvault"})
    (root / "recipient.id").write_text(recipient, encoding="ascii")
    (root / "signer.id").write_text(signer, encoding="ascii")
    folder = root / "Mixed types"
    folder.mkdir()
    (folder / "empty").mkdir()
    files = {"Case.txt": b"one", "case.txt": b"two", "no-extension": b"data", "posix:beta.bin": bytes(range(256))}
    for name, value in files.items():
        (folder / name).write_bytes(value)
    archive.encrypt(
        "folder", folder, root / "desktop.mla",
        [service.vault.public(recipient)], service.vault.signing(signer),
        workdir=service.vault.directory,
    )
    subprocess.run(["java", "--add-opens", "java.base/java.io=ALL-UNNAMED",
                    "-cp", os.environ["STILLSEAL_ANDROID_CLASSPATH"],
                    "-Djava.library.path=" + os.environ["STILLSEAL_ANDROID_JNI"],
                    "org.stillseal.app.AndroidHostAcceptance", root], check=True)
    recovered = Service(root / "from-android")
    recovered.run("importBackup", {"password": "fixture-only transferred vault"}, {"source":root/"android.ssvault"})
    assert {row["id"] for row in recovered.run("state", {})["identities"]} == {recipient, signer}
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
