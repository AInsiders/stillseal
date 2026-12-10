# Stillseal Android build

This directory builds the standalone **org.stillseal.app** evaluation APK for Android 11 and newer. The minimum SDK is 30, the target SDK is 36 and the package contains native ARM64 and x86-64 libraries. The entry point is `org.stillseal.app.MainActivity`.

## Build tools

Use Linux x86-64, Python 3.11 or newer, and OpenJDK 21 with the compiler module. The distributed APK used JDK 21.0.13. Run the following commands from the source repository root. Use a dedicated SDK directory you own.

```sh
export ANDROID_SDK_ROOT="$PWD/.android-sdk"
python3 android/build.py fetch --sdk "$ANDROID_SDK_ROOT"
```

The fetch command obtains Android SDK Platform 36 revision 2, Build Tools 36.0.0, Bouncy Castle 1.87 and ZXing Core 3.5.4 from Google and Maven Central. It verifies all four downloads against SHA-256 pins recorded in `android/build.py`. It can reuse previously verified archives in `$ANDROID_SDK_ROOT/cache`. Transfer the prepared SDK directory and the application source to build on an offline computer. The build command verifies the compiler inputs and uses the local SDK, dependencies and JNI libraries.

## Build and sign

Use a private signing keystore and keep its password file outside the project. An encrypted PKCS#12 keystore with a single password for the keystore and its key is supported. With your existing key, run:

```sh
python3 android/build.py build --sdk "$ANDROID_SDK_ROOT" \
  --keystore /private/path/release.p12 --alias release \
  --password-file /private/path/release.pass \
  --output "$PWD/Stillseal-Android.apk"
```

To create your own signing identity with OpenJDK, store a randomly generated strong password as one line in a file accessible only to you, then run:

```sh
umask 077
keytool -genkeypair -keystore /private/path/release.p12 -storetype PKCS12 \
  -storepass:file /private/path/release.pass -alias release -keyalg RSA \
  -keysize 3072 -sigalg SHA256withRSA -validity 3650 -dname "CN=Local Stillseal"
```

The build compiles the Java app against Android APIs, uses R8 to remove unused third-party classes, verifies the native ELF architecture and 16 KiB segment alignment, aligns both uncompressed native APK entries to a 16 KiB boundary, and signs with Android's APK Signature Scheme v2/v3. It verifies the APK signature, file integrity, exact packaged library bytes, alignment and manifest permissions before publishing the output. The permission allowlist covers biometric unlock and camera scanning. Its WebView serves packaged assets and uses the device's own Android System WebView.

The distributed evaluation APK has this signing certificate SHA-256 fingerprint:

```text
A2:92:9A:F6:52:12:79:32:ED:81:89:20:9B:E8:B0:C7:03:17:27:35:36:AD:A5:9D:36:2B:4B:48:70:A0:20:6F
```

Verify the certificate from the APK itself with `$ANDROID_SDK_ROOT/build-tools/36.0.0/apksigner verify --verbose --print-certs Stillseal-Android.apk`. The signer key belongs to this evaluation and is kept separately. Android requires matching signatures for in-place updates.

## Rebuild the native libraries

The source bundle includes the prebuilt libraries in `android/lib`. The Rust JNI crate, lockfile and two-ABI build script are under `android/native`. For a full native rebuild, install Rust 1.100.0 and Android NDK r30 (30.0.16248370), set the NDK path, and populate the Cargo cache. The official Linux NDK archive has SHA-256 `753611f410d002cfcd3f3dc2ef49aad532089d3180b436c060a90bf0fcb64df2`. [NDK r30](https://github.com/android/ndk/wiki/Changelog-r30)

```sh
rustup toolchain install 1.100.0
export RUSTUP_TOOLCHAIN=1.100.0
rustup target add aarch64-linux-android x86_64-linux-android
export ANDROID_NDK_HOME=/opt/android-ndk-r30
cargo fetch --locked --manifest-path android/native/Cargo.toml
export CARGO_NET_OFFLINE=true
sh android/native/build.sh
```

After rebuilding, use the APK build command above. For a local MLA source edit, unpack the supplied `bin/mla-d64eac41-source.tar.gz`, point the `mla` dependency in `android/native/Cargo.toml` to that checkout's `mla` crate, update the lockfile for that intentional dependency change, and rebuild. Keep an encrypted vault backup before replacing an installation signed with a different key. Native licensing material and the corresponding MLA/JNI sources are also embedded in the APK under `assets/licenses`.

## Device tests

The separately built device acceptance APK under `android/tests/device` uses Android instrumentation. Install it only on a dedicated test device. It must be signed with the same certificate as the application under test. The application APK contains the app, its offline assets, native libraries and legal material. Test classes and the instrumentation declaration live in the separate test APK.
