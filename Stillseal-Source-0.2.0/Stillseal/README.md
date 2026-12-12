# StillSeal 1.0

StillSeal is an offline encryption vault for Windows, Linux and Android. This release reconstructs the app from the previously distributed Stillseal Android 0.1.3 package. It reuses the packaged dark interface and the supplied native engine source and rebuilds the desktop integration.

**Evaluation release.** Production approval requires an independent audit of the application, exact cryptographic dependencies and platform packaging. Confirm the SHA-256 file before installing. The Windows installer is unsigned. The Android APK uses a new evaluation signer and a separate package ID so the previous app can stay installed during recovery.

## Install and open

- On 64-bit Windows, run the setup executable and open StillSeal through the Start menu. Setup installs the bundled Python and Qt runtimes and registers application filters through Windows Filtering Platform. Setup requires administrator access and the Windows Base Filtering Engine service. Windows Defender Firewall, antivirus and PowerShell are unnecessary for launch. The launcher checks the filters before starting.
- On Linux x86-64, extract the archive and launch StillSeal in the extracted folder. Keep the accompanying _internal directory. The bundle uses glibc 2.39 or later, the normal graphical session libraries, and libseccomp.so.2. Its process tree cannot create IPv4, IPv6 or packet sockets.
- On Android 11 or newer, install the signed APK. The native library supports 64-bit ARM and x86-64. StillSeal has its own local vault. Save a backup file from the original installation if you have a vault there. Load that backup file into the new installation before making a fresh vault.

## Use StillSeal

1. First launch opens **Keys** until a vault and a key exist. Create a vault password and write it down. StillSeal cannot reset it. If you do not have a vault yet, you can load a backup file you saved before from that setup screen. Then **Make my key** and share the public key (text, QR, or file). Open a key to **Rotate**, **Revoke**, or **Delete** it. Revoke keeps the key so older files still open. Delete removes that key from this vault. Open a contact to **Delete contact**.
2. In **Contacts**, add someone from a public key file, paste their public key text, or scan a looping public-key QR code. The number of codes follows the size of that public key. The scanner shows how many parts it has collected and which ones are still missing. Compare the full safety code with them through an independent trusted channel.
3. In **Encrypt**, choose text or a file. Choose who can open this and optionally sign with a key. Drop a regular file into Encrypt to encrypt its bytes regardless of its extension. Folder encryption is not available. A progress bar reports encrypt, decrypt, unzip and shred; Android also updates the foreground-service notification. Single-file encryption can optionally shred the original after the archive is saved and verified. That option is off by default. It uses the Gutmann 35-pass sequence. Desktop overwrites local magnetic disks only and skips SSDs, OneDrive, network shares, and copy-on-write volumes. Android still offers the option on flash storage, warns that copies may remain, and skips the original when it cannot open a real overwriteable path. Android encryption continues in a foreground service if you leave the app; Android 13 and later may ask for notification permission so that progress can stay visible.
4. In **Decrypt**, paste the complete encrypted text or open an encrypted archive. Use **Let StillSeal choose** or pick a key from the same style of picker as Encrypt. Revoked keys remain selectable until you delete them. Signed archives require that the sender’s verification key be saved. Existing folder archives unzip automatically into the folder you choose (desktop native folder dialog; Android Storage Access Framework). Legacy USTAR folder archives still restore.
5. Open **Settings** to choose a theme color (Blue, Green, Red, Purple, Pink, Orange, or Yellow). The color applies across screens, including backgrounds, navigation, panels, and controls. **Save or load a backup**: **Save a backup file** keeps a locked copy of your keys, contacts, and settings. This phone or computer does not change. **Load a backup file** removes the vault on this phone or computer, then puts the backup’s keys, contacts, and settings here instead. The backup file itself is not deleted. If a vault already exists, loading asks **Load this backup file?** first. Write down the backup password. StillSeal cannot reset it. The color is stored in the encrypted vault payload, so loading a backup file brings that color back. Old backups without a color default to Blue. At the bottom of Settings, **Erase this device’s vault** removes the vault on this device (keys, contacts, and settings) after you type `WIPE ME`. That cannot be undone except by loading a backup file you already saved. From a key’s details, **Save a copy of this key** writes a locked file for that one key. **Load a key backup** adds that key to the vault here. Those actions do not remove the rest of the vault. Single-key backups include the selected key and the current theme color.

The application locks after five minutes of inactivity. Android also locks when the app goes into the background or the screen turns off, except while an encrypt or decrypt job is running in the foreground service. The clipboard timer expires after 45 seconds. Locking clears StillSeal’s clipboard entry when the operating system allows access. The desktop app preserves another program’s replacement clipboard item.

Version 1 payloads keep the portable StillSeal layout. Version 2 uses the same records and adds extended file names, including names that differ by case or Unicode normalization. Windows and Android give incompatible names safe aliases when restoring. The encrypted archive keeps the original names and the app reports any adjustments. The application handles regular files and directories, including nested archives, hidden and extensionless files, and empty directories. It rejects links and special files.

## Build from this source bundle

The source bundle includes the original APK needed for Android reconstruction, the official MLA source embedded in that APK, Android additions and bytecode patches, and the desktop source. Signing keys are stored separately. Asset notices are under ui/licenses. The Qt/Python wheel distributions have their own licenses. Original StillSeal code is proprietary (Copyright (c) 2026 A.Insiders Network. All rights reserved); see [LICENSE](../../LICENSE) at the repository root.

To rebuild the desktop app, use Python 3.12 or 3.13, install requirements.txt in a virtual environment and build the native engine with Rust 1.100.1 or compatible. The application checks that Qt WebEngine reports 6.140.0 and Chromium security patch level 157.0.8103.50.

\`\`\`sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cargo build --locked --release --manifest-path engine/Cargo.toml
install -m 755 engine/target/release/stillseal-engine bin/
.venv/bin/python -m stillseal
\`\`\`

For a Linux bundle, install PyInstaller 6.21.0 in the build environment and run tools/build_linux.py with the output archive path. Windows packaging uses tools/windows/package.py with a prepared Windows x64 embeddable Python 3.13.17 runtime, the pinned Windows wheel dependencies and a Windows build of the Rust executable. Supply MinGW and NSIS 3.11 in the packaging environment. Some MinGW distributions require the constants in tools/windows/wfp_constants.h. The build environment needs network access only when downloading its dependencies.

For Android, use Apktool 3.0.3, Android SDK Platform 36, Build Tools 36.0.0, OpenJDK 21, Python 3.11 or later and a PKCS#12 signing key. The build verifies the original APK and decoder checksums, applies the patches, compiles the Java additions, preserves and compares both original native libraries, aligns the archive and verifies the signature. Run android/build.py --help for the input paths.

A Python SDK for the same archives (no vault or UI) lives at [`sdk`](../../sdk). Copyright (c) 2026 A.Insiders Network. All rights reserved; see [`sdk/LICENSE`](../../sdk/LICENSE).

[Security boundaries and verification](SECURITY.md)
