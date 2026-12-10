# StillSeal

StillSeal is an offline encryption vault for Windows, Linux, and Android.

## Downloads

Installers are published on the [Releases](https://github.com/AInsiders/stillseal/releases) page.

- **Windows:** [stillseal_windows.exe](https://github.com/AInsiders/stillseal/releases/latest/download/stillseal_windows.exe)
- **Android:** [stillseal_android.apk](https://github.com/AInsiders/stillseal/releases/latest/download/stillseal_android.apk) — package `org.stillseal.rebuilt`. Uninstall first only if a different signer is already installed; the build never uninstalls the app for you.
- **Linux:** [stillseal_linux](https://github.com/AInsiders/stillseal/releases/latest/download/stillseal_linux) graphical installer and [stillseal_linux.tar.xz](https://github.com/AInsiders/stillseal/releases/latest/download/stillseal_linux.tar.xz). Needs glibc 2.39 or later and `libseccomp2`. Download both files into the same folder, then run `stillseal_linux`.
- **SDK:** [stillseal_sdk.zip](https://github.com/AInsiders/stillseal/releases/latest/download/stillseal_sdk.zip) — Python API and CLI for the same archive format. It does not replace the apps. See [`sdk/README.md`](sdk/README.md).

Version 0.2.7 adds **Revoke** and **Delete** for vault identities, and **Delete contact** for the address book. Encrypt is **text or file only**; folder encryption is removed. Existing folder archives still decrypt. Gutmann shred and in-app progress bars remain.

## Source

Application source is under [`Stillseal-Source-0.2.0/Stillseal`](Stillseal-Source-0.2.0/Stillseal). The developer SDK source is under [`sdk`](sdk).

## License

StillSeal original code is proprietary, including the apps and the StillSeal SDK. Copyright (c) 2026 A.Insiders Network. All rights reserved.
You may view this public repository. Copying, modification, distribution, sublicensing, or sale is not granted except with written permission. A GitHub fork, clone, or download of `stillseal_sdk.zip` is not a grant to ship StillSeal, the SDK, or derivatives. See [LICENSE](LICENSE) and [sdk/LICENSE](sdk/LICENSE). Third-party components keep their own licenses (see `Stillseal-Source-0.2.0/Stillseal/ui/licenses`).
