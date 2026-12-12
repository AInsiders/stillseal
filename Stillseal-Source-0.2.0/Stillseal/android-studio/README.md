# StillSeal Android Studio project

Open **this folder** (`Stillseal/android-studio`) in Android Studio with **File > Open**. Wait for Gradle sync. Select the **app** module and the emulator (Pixel_Chat_Test). Press **Run**.

If you already have the `android` apktool folder open, **File > Sync Project with Gradle Files** also works: that folder is a Gradle entry that uses this same `:app` module.

This project uses **Android Gradle Plugin 9.2.1** and **Gradle 9.4.1** (the same pair Android Studio 2026.1.2 syncs for other apps on this machine).

## Run / Play

The green Run button builds an unsigned StillSeal APK with the existing apktool pipeline, signs it with the standard Android debug keystore, and installs `org.stillseal.rebuilt.debug` (debuggable so Studio can attach). Android Studio then launches `org.stillseal.app.MainActivity`. That debug package is separate from the Play/evaluation package `org.stillseal.rebuilt`, so a Studio Run does not replace the user’s vault. Release APKs stay non-debuggable.

Debug signing is automatic. You do not need the evaluation PKCS#12 for Play.

## Generate Signed APK

Use **Build > Generate Signed Bundle / APK**, choose **APK** (not App Bundle), pick the **app** module, and select **your own JKS or PKCS#12 keystore** in the wizard. StillSeal does not hard-code a release key. The evaluation `stillseal-eval.p12` is only for the separate command-line `android/build.py` path.

## Command line (same Gradle project)

From this folder, with Android Studio’s JBR on `JAVA_HOME`:

```bat
gradlew.bat assembleDebug
gradlew.bat installDebug
```

`installDebug` targets `emulator-5554` when that device is online. If the installed package has a different signer, the task fails with a signer-mismatch message and does **not** uninstall anything. Uninstall or reset the app yourself only if you intend to replace it.

Apktool 3.0.3 (`apktool.jar`) and a Python with Pillow are required for the apktool rebuild. On this machine they are in `%USERPROFILE%\Stillseal-build` and recorded in `local.properties` (gitignored).
