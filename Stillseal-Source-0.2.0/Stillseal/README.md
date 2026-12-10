# StillSeal 0.2.6

StillSeal is an offline encryption vault for Windows, Linux and Android. This release reconstructs the app from the previously distributed Stillseal Android 0.1.3 package. It reuses the packaged dark interface and the supplied native engine source and rebuilds the desktop integration.

**Evaluation release.** Production approval requires an independent audit of the application, exact cryptographic dependencies and platform packaging. Confirm the SHA-256 file before installing. The Windows installer is unsigned. The Android APK uses a new evaluation signer and a separate package ID so the previous app can stay installed during recovery.

## Install and open

- On 64-bit Windows, run the setup executable and open StillSeal through the Start menu. Setup installs the bundled Python and Qt runtimes and registers application filters through Windows Filtering Platform. Setup requires administrator access and the Windows Base Filtering Engine service. Windows Defender Firewall, antivirus and PowerShell are unnecessary for launch. The launcher checks the filters before starting.
- On Linux x86-64, extract the archive and launch StillSeal in the extracted folder. Keep the accompanying _internal directory. The bundle uses glibc 2.39 or later, the normal graphical session libraries, and libseccomp.so.2. Its process tree cannot create IPv4, IPv6 or packet sockets.
- On Android 11 or newer, install the signed APK. The native library supports 64-bit ARM and x86-64. StillSeal has its own local vault. Export a full encrypted vault backup from the original installation if you have a vault there. Restore that backup into the new installation before making a fresh vault.

## Use StillSeal

1. In **Key Vault**, create a vault or restore a full encrypted backup. To receive encrypted content, generate an identity and export its public key. Keep a separate backup protected by a strong password.
2. In **Contacts**, add public keys from files or scan a looping public-key QR code. The scanner shows how many parts it has collected. Compare the full SHA-256 fingerprint with the recipient through an independent trusted channel.
3. In **Encrypt**, choose text, a file or a folder. Select one or more recipients and optionally sign with a separate signing key in your identity. Drop a regular file into Encrypt to encrypt its bytes regardless of its extension. On Android, open the folder in the system picker and tap **Use this folder**. The selection includes every file and subfolder, including empty folders. Android reserves the internal storage root and the top-level Downloads folder. When saving, choose a location outside the selected folder. StillSeal zips the whole folder, then encrypts that zip (`stillseal.json` pack `zip`, payload `stillseal.folder.zip`). The plaintext zip is staged in a private local folder (the vault directory, not the archive destination and not OneDrive) and is removed after encryption, including on failure. A leftover staging file from a crash is deleted the next time StillSeal starts. A progress bar reports zip, encrypt, decrypt, unzip and shred; Android also updates the foreground-service notification. Single-file encryption can optionally shred the original after the archive is saved and verified. That option is off by default. It uses the Gutmann 35-pass sequence. Desktop overwrites local magnetic disks only and skips SSDs, OneDrive, network shares, and copy-on-write volumes. Android still offers the option on flash storage, warns that copies may remain, and skips the original when it cannot open a real overwriteable path. Folders are not shredded. Android encryption continues in a foreground service if you leave the app; Android 13 and later may ask for notification permission so that progress can stay visible.
4. In **Decrypt**, paste the complete encrypted text or open an encrypted archive. Use **Match automatically** or choose a single private key from the same style of picker as Encrypt. Retired identities remain selectable. Signed archives require that the sender’s verification key be saved. Folder archives unzip automatically into the folder you choose (desktop native folder dialog; Android Storage Access Framework). Legacy USTAR folder archives still restore.
5. Open **Settings** to choose a theme color (Blue, Green, Red, Purple, Pink, Orange, or Yellow). The color applies across screens, including backgrounds, navigation, panels, and controls. The color is stored in the encrypted vault payload, so restoring a key backup restores it. Old backups without a color default to Blue. At the bottom of Settings, **Wipe local vault file** removes the local vault/database file on this device (identities, contacts, and settings stored in that file) after you type `WIPE ME`. That cannot be undone except by restoring a backup you already exported. Single-identity backups include the selected identity and the current theme color.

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
