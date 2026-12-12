import java.io.ByteArrayOutputStream
import java.time.Duration
import java.util.Properties
import javax.inject.Inject
import org.gradle.process.ExecOperations

plugins {
    id("com.android.application")
}

abstract class InjectedExecOps @Inject constructor(
    val execOps: ExecOperations,
)

val execOps = objects.newInstance(InjectedExecOps::class.java).execOps

fun findStillsealRoot(): File {
    var dir: File? = rootProject.projectDir
    repeat(5) {
        val current = dir ?: return rootProject.projectDir.parentFile
        val android = current.resolve("android")
        val studio = current.resolve("android-studio")
        if (android.isDirectory && (studio.isDirectory || current.resolve("ui").isDirectory)) {
            return current
        }
        dir = current.parentFile
    }
    return rootProject.projectDir.parentFile
}

val stillsealRoot = findStillsealRoot()
val androidDir = stillsealRoot.resolve("android")
val androidStudioDir = stillsealRoot.resolve("android-studio")
val originalApk = androidDir.resolve("original-0.1.3.apk")
val rebuildScript = listOf(
    androidStudioDir.resolve("rebuild_unsigned.py"),
    rootProject.file("rebuild_unsigned.py"),
).firstOrNull { it.isFile } ?: androidStudioDir.resolve("rebuild_unsigned.py")

val localProps = Properties()
listOf(
    rootProject.file("local.properties"),
    androidStudioDir.resolve("local.properties"),
    androidDir.resolve("local.properties"),
).firstOrNull { it.isFile }?.inputStream()?.use { localProps.load(it) }

fun localOrEnv(key: String, env: String): String? =
    localProps.getProperty(key)?.takeIf { it.isNotBlank() }
        ?: System.getenv(env)?.takeIf { it.isNotBlank() }

val sdkDir = localProps.getProperty("sdk.dir")
    ?: System.getenv("ANDROID_SDK_ROOT")
    ?: System.getenv("ANDROID_HOME")
    ?: "${System.getProperty("user.home")}/AppData/Local/Android/Sdk"

fun unsignedApkFor(variantName: String) =
    layout.buildDirectory.file("stillseal/stillseal-unsigned-$variantName.apk")

val unsignedApkProvider = unsignedApkFor("release")
val windows = System.getProperty("os.name").contains("Windows", ignoreCase = true)

fun firstExisting(paths: List<File>): File? = paths.firstOrNull { it.isFile }

val apktoolJar = firstExisting(
    listOfNotNull(
        localOrEnv("stillseal.apktool", "STILLSEAL_APKTOOL")?.let { File(it) },
        File(System.getProperty("user.home"), "Stillseal-build/apktool.jar"),
        File("C:/Users/cellp/Stillseal-build/apktool.jar"),
        androidDir.resolve("apktool.jar"),
    )
) ?: File(System.getProperty("user.home"), "Stillseal-build/apktool.jar")

val pythonExe = firstExisting(
    listOfNotNull(
        localOrEnv("stillseal.python", "STILLSEAL_PYTHON")?.let { File(it) },
        File(System.getProperty("user.home"), "Stillseal-build/studio-python/Scripts/python.exe"),
        File(System.getProperty("user.home"), "Stillseal-build/studio-python/bin/python"),
    )
) ?: File("python")

val buildToolsDir = sequenceOf("36.0.0", "35.0.0", "34.0.0")
    .map { File(sdkDir, "build-tools/$it") }
    .firstOrNull { it.isDirectory }
    ?: File(sdkDir, "build-tools").listFiles()?.filter { it.isDirectory }?.maxByOrNull { it.name }
    ?: File(sdkDir, "build-tools/36.0.0")

val androidJar = sequenceOf("android-36", "android-35")
    .map { File(sdkDir, "platforms/$it/android.jar") }
    .firstOrNull { it.isFile }
    ?: File(sdkDir, "platforms/android-36/android.jar")

val adbExe = File(sdkDir, if (windows) "platform-tools/adb.exe" else "platform-tools/adb")
val apksignerJar = File(buildToolsDir, "lib/apksigner.jar")
val apksignerFile = File(buildToolsDir, if (windows) "apksigner.bat" else "apksigner")
val preferredSerial = localOrEnv("stillseal.adb.serial", "STILLSEAL_ADB_SERIAL") ?: "emulator-5554"

fun javaExe(): File {
    val home = File(System.getProperty("java.home"))
    val name = if (windows) "java.exe" else "java"
    val direct = File(home, "bin/$name")
    if (direct.isFile) return direct
    return File(home, "jre/bin/$name")
}

android {
    namespace = "org.stillseal.rebuilt"
    compileSdk = 36
    defaultConfig {
        applicationId = "org.stillseal.rebuilt"
        minSdk = 30
        targetSdk = 36
        versionCode = 9
        versionName = "1.0"
    }
    signingConfigs {
        named("debug") {
            enableV4Signing = false
        }
    }
    buildTypes {
        debug {
            applicationIdSuffix = ".debug"
            signingConfig = signingConfigs.getByName("debug")
            isMinifyEnabled = false
        }
        release {
            isMinifyEnabled = false
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildFeatures {
        buildConfig = false
        resValues = false
        aidl = false
        shaders = false
    }
    lint {
        abortOnError = false
        checkReleaseBuilds = false
    }
    packaging {
        jniLibs {
            useLegacyPackaging = true
        }
    }
}

val debugSigning = android.signingConfigs.getByName("debug")
val debugKeystoreFile: File = debugSigning.storeFile
    ?: File(System.getProperty("user.home"), ".android/debug.keystore")

fun registerRebuild(variantName: String, applicationId: String) =
    tasks.register<Exec>("rebuildStillsealUnsigned${variantName.replaceFirstChar { it.uppercase() }}") {
        group = "build"
        description = "Rebuild the unsigned StillSeal $variantName APK with apktool (no signing)."
        workingDir = stillsealRoot
        val unsigned = unsignedApkFor(variantName)
        commandLine(
            pythonExe.absolutePath,
            rebuildScript.absolutePath,
            "--android-dir", androidDir.absolutePath,
            "--base", originalApk.absolutePath,
            "--apktool", apktoolJar.absolutePath,
            "--build-tools", buildToolsDir.absolutePath,
            "--android-jar", androidJar.absolutePath,
            "--output", unsigned.get().asFile.absolutePath,
            "--java", javaExe().absolutePath,
            "--application-id", applicationId,
        )
        environment("JAVA_HOME", System.getProperty("java.home"))
        inputs.file(rebuildScript)
        inputs.file(originalApk)
        inputs.file(apktoolJar)
        inputs.property("applicationId", applicationId)
        listOf(
            androidDir.resolve("src"),
            androidDir.resolve("stubs"),
            stillsealRoot.resolve("ui"),
        ).forEach { dir ->
            if (dir.isDirectory) inputs.dir(dir)
        }
        val applyPatches = androidDir.resolve("apply_patches.py")
        val applyFilename = androidDir.resolve("apply_filename_patches.py")
        if (applyPatches.isFile) inputs.file(applyPatches)
        if (applyFilename.isFile) inputs.file(applyFilename)
        outputs.file(unsigned)
        timeout.set(Duration.ofMinutes(12))
        doFirst {
            unsigned.get().asFile.parentFile.mkdirs()
            require(apktoolJar.isFile) {
                "Apktool 3.0.3 JAR not found. Set stillseal.apktool in local.properties (see android-studio/README.md)."
            }
            require(pythonExe.isFile || pythonExe.name == "python") {
                "Python with Pillow not found. Set stillseal.python in local.properties."
            }
        }
    }

val rebuildUnsignedDebug = registerRebuild("debug", "org.stillseal.rebuilt.debug")
val rebuildUnsignedRelease = registerRebuild("release", "org.stillseal.rebuilt")
val rebuildUnsigned = rebuildUnsignedRelease

data class StillsealSigning(
    val storeFile: File?,
    val storePassword: String,
    val keyAlias: String,
    val keyPassword: String,
    val storeType: String?,
    val enableV1: Boolean,
    val enableV2: Boolean,
)

fun injected(name: String): String? =
    (project.findProperty("android.injected.signing.$name") as String?)?.takeIf { it.isNotBlank() }

fun boolInjected(name: String, default: Boolean): Boolean {
    val raw = project.findProperty("android.injected.signing.$name")?.toString() ?: return default
    return raw.equals("true", ignoreCase = true) || raw == "1"
}

fun signingFor(variantName: String): StillsealSigning {
    val injectedStore = injected("store.file")
    if (injectedStore != null) {
        return StillsealSigning(
            storeFile = File(injectedStore),
            storePassword = injected("store.password") ?: "",
            keyAlias = injected("key.alias") ?: "",
            keyPassword = injected("key.password") ?: injected("store.password") ?: "",
            storeType = injected("store.type"),
            enableV1 = boolInjected("v1-enabled", false),
            enableV2 = boolInjected("v2-enabled", true),
        )
    }
    if (variantName.contains("debug", ignoreCase = true)) {
        return StillsealSigning(
            storeFile = debugKeystoreFile,
            storePassword = debugSigning.storePassword ?: "android",
            keyAlias = debugSigning.keyAlias ?: "androiddebugkey",
            keyPassword = debugSigning.keyPassword ?: "android",
            storeType = debugSigning.storeType ?: "JKS",
            enableV1 = false,
            enableV2 = true,
        )
    }
    val releaseConfig = android.signingConfigs.findByName("release")
    if (releaseConfig?.storeFile != null) {
        return StillsealSigning(
            storeFile = releaseConfig.storeFile,
            storePassword = releaseConfig.storePassword ?: "",
            keyAlias = releaseConfig.keyAlias ?: "",
            keyPassword = releaseConfig.keyPassword ?: releaseConfig.storePassword ?: "",
            storeType = releaseConfig.storeType,
            enableV1 = false,
            enableV2 = true,
        )
    }
    return StillsealSigning(null, "", "", "", null, false, true)
}

fun signerPrefix(): List<String> {
    if (apksignerJar.isFile) {
        return listOf(javaExe().absolutePath, "-jar", apksignerJar.absolutePath)
    }
    return if (windows && apksignerFile.extension.equals("bat", ignoreCase = true)) {
        listOf("cmd.exe", "/c", apksignerFile.absolutePath)
    } else {
        listOf(apksignerFile.absolutePath)
    }
}

fun writeStillsealApk(dest: File, variantName: String) {
    val unsigned = unsignedApkFor(variantName).get().asFile
    val signing = signingFor(variantName)
    dest.parentFile.mkdirs()
    var ks = signing.storeFile
    if (ks != null && !ks.isFile && variantName.contains("debug", ignoreCase = true)) {
        ks.parentFile.mkdirs()
        val keytool = File(System.getProperty("java.home"), if (windows) "bin/keytool.exe" else "bin/keytool")
        execOps.exec {
            commandLine(
                keytool.absolutePath,
                "-genkeypair",
                "-keystore", ks.absolutePath,
                "-storepass", "android",
                "-alias", "androiddebugkey",
                "-keypass", "android",
                "-keyalg", "RSA",
                "-keysize", "2048",
                "-validity", "10000",
                "-dname", "CN=Android Debug,O=Android,C=US",
            )
        }
    }
    if (ks == null || !ks.isFile) {
        unsigned.copyTo(dest, overwrite = true)
        logger.lifecycle("StillSeal: wrote unsigned {} (choose a keystore in Build > Generate Signed APK)", dest.name)
        return
    }
    val signedTmp = File(dest.parentFile, dest.nameWithoutExtension + "-stillseal-signed.apk")
    if (signedTmp.exists()) signedTmp.delete()
    val args = signerPrefix().toMutableList()
    args += listOf("sign", "--ks", ks.absolutePath)
    if (!signing.storeType.isNullOrBlank()) {
        args += listOf("--ks-type", signing.storeType)
    }
    args += listOf(
        "--ks-pass", "env:STILLSEAL_KS_PASS",
        "--key-pass", "env:STILLSEAL_KEY_PASS",
        "--ks-key-alias", signing.keyAlias,
        "--v1-signing-enabled", signing.enableV1.toString(),
        "--v2-signing-enabled", signing.enableV2.toString(),
        "--v3-signing-enabled", "true",
        "--v4-signing-enabled", "false",
        "--out", signedTmp.absolutePath,
        unsigned.absolutePath,
    )
    execOps.exec {
        commandLine(args)
        environment("JAVA_HOME", System.getProperty("java.home"))
        environment("STILLSEAL_KS_PASS", signing.storePassword)
        environment("STILLSEAL_KEY_PASS", signing.keyPassword)
    }
    execOps.exec {
        commandLine(signerPrefix() + listOf("verify", "--verbose", signedTmp.absolutePath))
        environment("JAVA_HOME", System.getProperty("java.home"))
    }
    signedTmp.copyTo(dest, overwrite = true)
    signedTmp.delete()
    logger.lifecycle("StillSeal: signed {} with {} ({})", dest.name, ks.name, variantName)
}

fun apkFilesFrom(task: Task): List<File> =
    task.outputs.files.files.flatMap { file ->
        when {
            file.isDirectory -> file.walkTopDown().filter { it.isFile && it.extension.equals("apk", ignoreCase = true) }.toList()
            file.isFile && file.extension.equals("apk", ignoreCase = true) -> listOf(file)
            else -> emptyList()
        }
    }

fun stillsealApkDestinations(variantName: String): List<File> {
    val build = layout.buildDirectory.get().asFile
    val capitalized = variantName.replaceFirstChar { it.uppercase() }
    return listOf(
        build.resolve("outputs/apk/$variantName/app-$variantName.apk"),
        build.resolve("intermediates/apk/$variantName/app-$variantName.apk"),
        build.resolve("intermediates/apk/$variantName/package$capitalized/app-$variantName.apk"),
    )
}

fun overwriteStillsealApks(variantName: String, extra: List<File> = emptyList()) {
    val dests = LinkedHashMap<String, File>()
    (stillsealApkDestinations(variantName) + extra).forEach { dest ->
        dests[dest.canonicalFile.absolutePath] = dest
    }
    dests.values.forEach { dest ->
        dest.parentFile.mkdirs()
        writeStillsealApk(dest, variantName)
    }
}

tasks.matching { it.name == "packageDebug" || it.name == "packageRelease" }.configureEach {
    val variantName = if (name.endsWith("Release")) "release" else "debug"
    dependsOn(if (variantName == "release") rebuildUnsignedRelease else rebuildUnsignedDebug)
    inputs.file(unsignedApkFor(variantName))
    doLast {
        overwriteStillsealApks(variantName, apkFilesFrom(this))
    }
}

tasks.matching { it.name == "assembleDebug" || it.name == "assembleRelease" }.configureEach {
    val variantName = if (name.endsWith("Release")) "release" else "debug"
    dependsOn(if (variantName == "release") rebuildUnsignedRelease else rebuildUnsignedDebug)
    doLast {
        overwriteStillsealApks(variantName)
    }
}

fun adbOutput(vararg args: String): Pair<Int, String> {
    val stdout = ByteArrayOutputStream()
    val result = execOps.exec {
        commandLine(listOf(adbExe.absolutePath) + args.toList())
        standardOutput = stdout
        errorOutput = stdout
        isIgnoreExitValue = true
    }
    return result.exitValue to stdout.toString(Charsets.UTF_8)
}

fun onlineSerials(): Set<String> {
    val (_, text) = adbOutput("devices")
    return text.lineSequence()
        .map { it.trim() }
        .filter { it.contains("\tdevice") }
        .map { it.split("\t").first() }
        .filter { it.isNotBlank() }
        .toSet()
}

fun resolveInstallSerial(): String {
    val fromIde = project.hasProperty("android.injected.invoked.from.ide")
    val devices = onlineSerials()
    if (fromIde) {
        val injectedDevice = project.findProperty("android.injected.device.serial") as String?
            ?: project.findProperty("android.device") as String?
        if (!injectedDevice.isNullOrBlank()) return injectedDevice
    }
    if (preferredSerial in devices) return preferredSerial
    if ("emulator-5554" in devices) return "emulator-5554"
    devices.firstOrNull { it.startsWith("emulator-") }?.let { return it }
    val envSerial = System.getenv("ANDROID_SERIAL")?.takeIf { it.isNotBlank() }
    if (envSerial != null && envSerial in devices) return envSerial
    return preferredSerial
}

tasks.matching { it.name == "bundle" || it.name == "bundleDebug" || it.name == "bundleRelease" }.configureEach {
    enabled = false
    doFirst {
        error("StillSeal is packaged as an APK via apktool. Use Build > Generate Signed Bundle / APK and choose APK.")
    }
}

tasks.matching { it.name == "installDebug" || it.name == "installRelease" }.configureEach {
    doFirst {
        val serial = resolveInstallSerial()
        val variantFolder = if (name.contains("Release", ignoreCase = true)) "release" else "debug"
        val apkDir = layout.buildDirectory.get().asFile.resolve("outputs/apk/$variantFolder")
        val apk = apkDir.listFiles()?.firstOrNull { it.extension.equals("apk", ignoreCase = true) }
            ?: apkDir.resolve("app-$variantFolder.apk")
        if (!apk.isFile) {
            logger.lifecycle("StillSeal: APK not yet at {}, AGP install will use its artifact", apk)
            return@doFirst
        }
        logger.lifecycle("StillSeal: installing {} on {}", apk.name, serial)
        val (_, text) = adbOutput("-s", serial, "install", "-r", "-d", apk.absolutePath)
        if (text.contains("INSTALL_FAILED_UPDATE_INCOMPATIBLE") || text.contains("signatures do not match")) {
            error(
                "StillSeal: signer mismatch for the installed package. The installed app was NOT uninstalled, " +
                    "so the on-device vault is unchanged. Uninstall the existing app yourself only if you intend " +
                    "to replace it, then install again. Debug builds use applicationId org.stillseal.rebuilt.debug " +
                    "so they do not replace org.stillseal.rebuilt."
            )
        }
        if (!text.contains("Success")) {
            logger.warn("StillSeal pre-install on {}: {}", serial, text.trim())
        }
    }
}
