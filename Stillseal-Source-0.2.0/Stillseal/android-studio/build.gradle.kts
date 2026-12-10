plugins {
    id("com.android.application") version "9.2.1" apply false
}

// OneDrive locks Gradle intermediates on Windows. Keep outputs on a local disk
// so Android Studio Gradle sync and builds can complete.
val localAppData = System.getenv("LOCALAPPDATA")
val projectUnderOneDrive =
    rootDir.invariantSeparatorsPath.contains("OneDrive", ignoreCase = true)
if (!localAppData.isNullOrBlank() && projectUnderOneDrive) {
    val externalRoot = file("$localAppData/AndroidStudioBuilds/StillSeal")
    rootProject.layout.buildDirectory.set(externalRoot.resolve("root"))
    subprojects {
        layout.buildDirectory.set(externalRoot.resolve(name))
    }
}
