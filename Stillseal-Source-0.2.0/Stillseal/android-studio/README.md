# StillSeal Android Studio project

Open **this folder** in Android Studio (`File > Open`). Wait for Gradle sync. Select the **app** module and the emulator (Pixel_Chat_Test). Press **Run**.

## Run / Play

The green Run button builds an unsigned StillSeal APK with the existing apktool pipeline, signs it with the standard Android debug keystore, and installs `org.stillseal.rebuilt`. Android Studio then launches `org.stillseal.app.MainActivity`.

Debug signing is automatic. You do not need the evaluation PKCS#12 for Play.

## Generate Signed APK

Use **Build > Generate Signed Bundle / APK**, choose **APK** (not App Bundle), pick the **app** module, and select **your own JKS or PKCS#12 keystore** in the wizard. StillSeal does not hard-code a release key. The evaluation `stillseal-eval.p12` is only for the separate command-line `android/build.py` path.

## Command line (same Gradle project)

From this folder, with Android Studio’s JBR on `JAVA_HOME`:

```bat
gradlew.bat assembleDebug
gradlew.bat installDebug
```

`installDebug` targets `emulator-5554` when that device is online. If an older signer of `org.stillseal.rebuilt` is installed, the build uninstalls it and retries.

Apktool 3.0.3 (`apktool.jar`) and a Python with Pillow are required for the apktool rebuild. On this machine they are in `%USERPROFILE%\Stillseal-build` and recorded in `local.properties` (gitignored).
