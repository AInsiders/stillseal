"""Apply narrow, verifiable hooks to the original Android bytecode and resources."""
from pathlib import Path
import shutil
import sys

from PIL import Image, ImageDraw

project = Path(__file__).resolve().parents[1]
target = Path(sys.argv[1])
package_id = sys.argv[2] if len(sys.argv) > 2 else "org.stillseal.rebuilt"
if package_id not in ("org.stillseal.rebuilt", "org.stillseal.rebuilt.debug"):
    raise ValueError("Unexpected Android applicationId")
source = target / "smali/org/stillseal/app"

LAUNCHER_BG = (0x0C, 0x16, 0x1E, 255)
ADAPTIVE_XML = """<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon
  xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@color/launcher_background" />
    <foreground android:drawable="@drawable/mark" />
</adaptive-icon>
"""


def replace(path, old, new):
    prior = path.read_text()
    if prior.count(old) != 1:
        raise ValueError(f"Unexpected original code at {path.name}: {old[:60]}")
    path.write_text(prior.replace(old, new))


def _contain(src, box, canvas_size, background):
    canvas = Image.new("RGBA", (canvas_size, canvas_size), background)
    ratio = src.width / src.height
    if ratio > 1:
        width = box
        height = max(1, int(round(box / ratio)))
    else:
        height = box
        width = max(1, int(round(box * ratio)))
    resized = src.resize((width, height), Image.Resampling.LANCZOS)
    x = (canvas_size - width) // 2
    y = (canvas_size - height) // 2
    canvas.alpha_composite(resized, (x, y))
    return canvas


def _circle_mask(size):
    scale = 4
    big = Image.new("L", (size * scale, size * scale), 0)
    ImageDraw.Draw(big).ellipse((0, 0, size * scale - 1, size * scale - 1), fill=255)
    return big.resize((size, size), Image.Resampling.LANCZOS)


def _apply_circle(image):
    red, green, blue, alpha = image.split()
    mask = _circle_mask(image.size[0])
    alpha = Image.composite(alpha, Image.new("L", image.size, 0), mask)
    return Image.merge("RGBA", (red, green, blue, alpha))


def install_launcher_icons(tree):
    """Rebuild launcher mipmaps from the current UI logo so apktool rebuilds stay in sync."""
    logo = Image.open(project / "ui" / "assets" / "logo.png").convert("RGBA")
    bbox = logo.getbbox()
    if bbox is None:
        raise ValueError("ui/assets/logo.png has no visible pixels")
    logo = logo.crop(bbox)
    densities = (("mdpi", 1), ("hdpi", 1.5), ("xhdpi", 2), ("xxhdpi", 3), ("xxxhdpi", 4))
    old_mark = tree / "res" / "drawable" / "mark.xml"
    if old_mark.exists():
        old_mark.unlink()
    for name, scale in densities:
        foreground_size = int(round(108 * scale))
        safe = int(round(66 * scale))
        foreground = _contain(logo, safe, foreground_size, (0, 0, 0, 0))
        drawable = tree / "res" / f"drawable-{name}"
        drawable.mkdir(parents=True, exist_ok=True)
        foreground.save(drawable / "mark.png", "PNG")
        legacy_size = int(round(48 * scale))
        content = int(round(40 * scale))
        legacy = _contain(logo, content, legacy_size, LAUNCHER_BG)
        mipmap = tree / "res" / f"mipmap-{name}"
        mipmap.mkdir(parents=True, exist_ok=True)
        legacy.save(mipmap / "ic_launcher.png", "PNG")
        _apply_circle(legacy).save(mipmap / "ic_launcher_round.png", "PNG")
    anydpi = tree / "res" / "mipmap-anydpi"
    anydpi.mkdir(parents=True, exist_ok=True)
    (anydpi / "ic_launcher.xml").write_text(ADAPTIVE_XML, encoding="utf-8")
    (anydpi / "ic_launcher_round.xml").write_text(ADAPTIVE_XML, encoding="utf-8")
    replace(
        tree / "res/values/colors.xml",
        '    <color name="window_background">#121816</color>\n</resources>\n',
        '    <color name="window_background">#0c161e</color>\n'
        '    <color name="launcher_background">#0c161e</color>\n</resources>\n',
    )
    replace(
        tree / "res/values/public.xml",
        '    <public type="color" name="window_background" id="0x7f010002" />',
        '    <public type="color" name="window_background" id="0x7f010002" />\n'
        '    <public type="color" name="launcher_background" id="0x7f010003" />',
    )
    replace(
        tree / "res/values/public.xml",
        '    <public type="mipmap" name="ic_launcher" id="0x7f030000" />',
        '    <public type="mipmap" name="ic_launcher" id="0x7f030000" />\n'
        '    <public type="mipmap" name="ic_launcher_round" id="0x7f030001" />',
    )


vault = source / "Vault.smali"
bridge = source / "AppBridge.smali"
replace(
    bridge,
    "    invoke-virtual {v1}, Lorg/stillseal/app/Vault;->privateKeys()[[B",
    """    iget-object v2, p1, Lorg/stillseal/app/AppBridge$Job;->data:Lorg/json/JSONObject;
    const-string v3, "privateKeyId"
    invoke-virtual {v2, v3}, Lorg/json/JSONObject;->opt(Ljava/lang/String;)Ljava/lang/Object;
    move-result-object v2
    invoke-virtual {v1, v2}, Lorg/stillseal/app/Vault;->selectedPrivateKeys(Ljava/lang/Object;)[[B""",
)
with vault.open("a") as out:
    out.write("""
.method public declared-synchronized selectedPrivateKeys(Ljava/lang/Object;)[[B
    .locals 2
    monitor-enter p0
    :select_begin
    invoke-direct {p0}, Lorg/stillseal/app/Vault;->require()V
    iget-object v0, p0, Lorg/stillseal/app/Vault;->state:Lorg/json/JSONObject;
    const-string v1, "identities"
    invoke-virtual {v0, v1}, Lorg/json/JSONObject;->getJSONObject(Ljava/lang/String;)Lorg/json/JSONObject;
    move-result-object v0
    invoke-static {v0, p1}, Lorg/stillseal/app/DecryptionKeys;->select(Lorg/json/JSONObject;Ljava/lang/Object;)[[B
    move-result-object v0
    :select_end
    .catchall {:select_begin .. :select_end} :select_error
    monitor-exit p0
    return-object v0
    :select_error
    move-exception v0
    monitor-exit p0
    throw v0
.end method

.method public declared-synchronized settingsOp(Ljava/lang/String;Lorg/json/JSONObject;)Ljava/lang/Object;
    .locals 3
    monitor-enter p0
    :settings_begin
    const-string v0, "wipeVault"
    invoke-virtual {v0, p1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v0
    if-eqz v0, :settings_records
    const-string v0, "confirm"
    invoke-virtual {p2, v0}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v0
    invoke-virtual {p0, v0}, Lorg/stillseal/app/Vault;->wipe(Ljava/lang/String;)V
    sget-object v2, Ljava/lang/Boolean;->TRUE:Ljava/lang/Boolean;
    goto :settings_complete
    :settings_records
    invoke-direct {p0}, Lorg/stillseal/app/Vault;->require()V
    iget-object v0, p0, Lorg/stillseal/app/Vault;->state:Lorg/json/JSONObject;
    invoke-static {p1}, Lorg/stillseal/app/SettingsRecords;->writes(Ljava/lang/String;)Z
    move-result v1
    if-eqz v1, :settings_operate
    invoke-static {v0}, Lorg/stillseal/app/Vault;->copy(Lorg/json/JSONObject;)Lorg/json/JSONObject;
    move-result-object v0
    :settings_operate
    invoke-static {v0, p1, p2}, Lorg/stillseal/app/SettingsRecords;->operate(Lorg/json/JSONObject;Ljava/lang/String;Lorg/json/JSONObject;)Ljava/lang/Object;
    move-result-object v2
    if-eqz v1, :settings_complete
    iget-object v1, p0, Lorg/stillseal/app/Vault;->header:Lorg/json/JSONObject;
    invoke-direct {p0, v0, v1}, Lorg/stillseal/app/Vault;->commit(Lorg/json/JSONObject;Lorg/json/JSONObject;)V
    :settings_complete
    :settings_end
    .catchall {:settings_begin .. :settings_end} :settings_error
    monitor-exit p0
    return-object v2
    :settings_error
    move-exception v0
    monitor-exit p0
    throw v0
.end method

.method public declared-synchronized wipe(Ljava/lang/String;)V
    .locals 2
    monitor-enter p0
    :wipe_begin
    invoke-direct {p0}, Lorg/stillseal/app/Vault;->require()V
    invoke-static {p1}, Lorg/stillseal/app/SettingsRecords;->requireWipe(Ljava/lang/String;)V
    iget-object v0, p0, Lorg/stillseal/app/Vault;->file:Ljava/io/File;
    invoke-virtual {v0}, Ljava/io/File;->delete()Z
    invoke-virtual {v0}, Ljava/io/File;->exists()Z
    move-result v1
    if-eqz v1, :wipe_removed
    const-string v0, "StillSeal could not remove the local vault."
    invoke-static {v0}, Lorg/stillseal/app/Vault;->bad(Ljava/lang/String;)Ljava/io/IOException;
    move-result-object v0
    throw v0
    :wipe_removed
    const/4 v1, 0x0
    iput-boolean v1, p0, Lorg/stillseal/app/Vault;->headerRead:Z
    iput-boolean v1, p0, Lorg/stillseal/app/Vault;->hasDevice:Z
    invoke-virtual {p0}, Lorg/stillseal/app/Vault;->lock()V
    :wipe_end
    .catchall {:wipe_begin .. :wipe_end} :wipe_error
    monitor-exit p0
    return-void
    :wipe_error
    move-exception v0
    monitor-exit p0
    throw v0
.end method

.method private replaceFresh(Ljava/lang/String;Lorg/json/JSONObject;)V
    .locals 3
    const/16 v0, 0x20
    invoke-static {v0}, Lorg/stillseal/app/VaultEnvelope;->random(I)[B
    move-result-object v0
    :replace_fresh_begin
    invoke-static {p1, v0}, Lorg/stillseal/app/VaultEnvelope;->newHeader(Ljava/lang/String;[B)Lorg/json/JSONObject;
    move-result-object p1
    invoke-static {p1, p2, v0}, Lorg/stillseal/app/VaultEnvelope;->pack(Lorg/json/JSONObject;Lorg/json/JSONObject;[B)[B
    move-result-object v1
    const/4 v2, 0x0
    invoke-direct {p0, v1, v2}, Lorg/stillseal/app/Vault;->publish([BZ)V
    invoke-direct {p0, p1, p2, v0, v1}, Lorg/stillseal/app/Vault;->install(Lorg/json/JSONObject;Lorg/json/JSONObject;[B[B)V
    :replace_fresh_end
    .catchall {:replace_fresh_begin .. :replace_fresh_end} :replace_fresh_error
    invoke-static {v0}, Lorg/stillseal/app/VaultEnvelope;->erase([B)V
    return-void
    :replace_fresh_error
    move-exception p0
    invoke-static {v0}, Lorg/stillseal/app/VaultEnvelope;->erase([B)V
    throw p0
.end method
""")
replace(vault, """    invoke-virtual {p0}, Lorg/json/JSONObject;->length()I

    move-result p1

    const/4 v1, 0x2

    if-ne p1, v1, :cond_8

    invoke-static {p0}, Lorg/stillseal/app/Vault;->union""", """    invoke-static {p0}, Lorg/stillseal/app/SettingsRecords;->validateState(Lorg/json/JSONObject;)V

    const/4 v1, 0x2

    invoke-static {p0}, Lorg/stillseal/app/Vault;->union""")
replace(vault, """    invoke-static {p1, p2}, Lorg/stillseal/app/Vault;->openBackup([BLjava/lang/String;)Lorg/json/JSONObject;

    move-result-object p1

    const-string p2, "identities" """.rstrip(),
        """    invoke-static {p1, p2}, Lorg/stillseal/app/Vault;->openBackup([BLjava/lang/String;)Lorg/json/JSONObject;

    move-result-object p1

    invoke-static {p1}, Lorg/stillseal/app/SettingsRecords;->capture(Lorg/json/JSONObject;)V

    const-string p2, "identities" """.rstrip())
replace(
    vault,
    """    invoke-virtual {v1, p1, v2}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;

    .line 495
    invoke-static {p2, v0}, Lorg/stillseal/app/Vault;->portable(Ljava/lang/String;Lorg/json/JSONObject;)[B""",
    """    invoke-virtual {v1, p1, v2}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;

    .line 495
    iget-object v1, p0, Lorg/stillseal/app/Vault;->state:Lorg/json/JSONObject;
    invoke-static {v0, v1}, Lorg/stillseal/app/SettingsRecords;->copySettings(Lorg/json/JSONObject;Lorg/json/JSONObject;)V
    invoke-static {p2, v0}, Lorg/stillseal/app/Vault;->portable(Ljava/lang/String;Lorg/json/JSONObject;)[B""",
)
replace(
    vault,
    """    invoke-virtual {v1, p1, p2}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;

    .line 523
    iget-object p2, p0, Lorg/stillseal/app/Vault;->header:Lorg/json/JSONObject;

    invoke-direct {p0, v0, p2}, Lorg/stillseal/app/Vault;->commit(Lorg/json/JSONObject;Lorg/json/JSONObject;)V""",
    """    invoke-virtual {v1, p1, p2}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;

    .line 523
    invoke-static {v0}, Lorg/stillseal/app/SettingsRecords;->applyCaptured(Lorg/json/JSONObject;)V
    iget-object p2, p0, Lorg/stillseal/app/Vault;->header:Lorg/json/JSONObject;

    invoke-direct {p0, v0, p2}, Lorg/stillseal/app/Vault;->commit(Lorg/json/JSONObject;Lorg/json/JSONObject;)V""",
)
replace(
    vault,
    """    .line 342
    :cond_5
    monitor-exit p0

    return-object v0

    :goto_5
    :try_start_3
    monitor-exit p0""",
    """    .line 342
    :cond_5
    iget-object v1, p0, Lorg/stillseal/app/Vault;->state:Lorg/json/JSONObject;
    invoke-static {v0, v1}, Lorg/stillseal/app/SettingsRecords;->attachStatus(Lorg/json/JSONObject;Lorg/json/JSONObject;)V
    monitor-exit p0

    return-object v0

    :goto_5
    :try_start_3
    monitor-exit p0""",
)
replace(bridge, """    packed-switch v10, :pswitch_data_0

    .line 625""", """    packed-switch v10, :pswitch_data_0

    iget-object v5, p1, Lorg/stillseal/app/AppBridge$Job;->op:Ljava/lang/String;
    invoke-static {v5}, Lorg/stillseal/app/SettingsRecords;->handles(Ljava/lang/String;)Z
    move-result v6
    if-eqz v6, :public_text_recovered
    iget-object p0, p0, Lorg/stillseal/app/AppBridge;->vault:Lorg/stillseal/app/Vault;
    invoke-virtual {p0, v5, v3}, Lorg/stillseal/app/Vault;->settingsOp(Ljava/lang/String;Lorg/json/JSONObject;)Ljava/lang/Object;
    move-result-object p0
    return-object p0
    :public_text_recovered
    invoke-static {v5}, Lorg/stillseal/app/PublicKeyText;->handles(Ljava/lang/String;)Z
    move-result v6
    if-eqz v6, :unsupported_recovered
    iget-object p0, p0, Lorg/stillseal/app/AppBridge;->vault:Lorg/stillseal/app/Vault;
    invoke-static {p0, v5, v3}, Lorg/stillseal/app/PublicKeyText;->operate(Lorg/stillseal/app/Vault;Ljava/lang/String;Lorg/json/JSONObject;)Ljava/lang/Object;
    move-result-object p0
    return-object p0
    :unsupported_recovered

    .line 625""")
bridge.write_text(bridge.read_text().replace('"0.1.3"', '"1.0"'))
replace(
    vault,
    """.method public declared-synchronized restore([BLjava/lang/String;)V
    .locals 1

    monitor-enter p0

    .line 509
    :try_start_0
    iget-object v0, p0, Lorg/stillseal/app/Vault;->file:Ljava/io/File;

    invoke-virtual {v0}, Ljava/io/File;->exists()Z

    move-result v0

    if-nez v0, :cond_0

    .line 510
    invoke-static {p1, p2}, Lorg/stillseal/app/Vault;->openBackup([BLjava/lang/String;)Lorg/json/JSONObject;

    move-result-object p1

    invoke-direct {p0, p2, p1}, Lorg/stillseal/app/Vault;->fresh(Ljava/lang/String;Lorg/json/JSONObject;)V
    :try_end_0
    .catchall {:try_start_0 .. :try_end_0} :catchall_0

    .line 511
    monitor-exit p0

    return-void

    :catchall_0
    move-exception p1

    goto :goto_0

    .line 509
    :cond_0
    :try_start_1
    const-string p1, "A vault already exists on this device."

    invoke-static {p1}, Lorg/stillseal/app/Vault;->bad(Ljava/lang/String;)Ljava/io/IOException;

    move-result-object p1

    throw p1

    .line 511
    :goto_0
    monitor-exit p0
    :try_end_1
    .catchall {:try_start_1 .. :try_end_1} :catchall_0

    throw p1
.end method""",
    """.method public declared-synchronized restore([BLjava/lang/String;)V
    .locals 1

    monitor-enter p0

    :try_start_0
    invoke-static {p1, p2}, Lorg/stillseal/app/Vault;->openBackup([BLjava/lang/String;)Lorg/json/JSONObject;

    move-result-object p1

    iget-object v0, p0, Lorg/stillseal/app/Vault;->file:Ljava/io/File;

    invoke-virtual {v0}, Ljava/io/File;->exists()Z

    move-result v0

    if-nez v0, :restore_create

    invoke-direct {p0}, Lorg/stillseal/app/Vault;->require()V

    invoke-direct {p0, p2, p1}, Lorg/stillseal/app/Vault;->replaceFresh(Ljava/lang/String;Lorg/json/JSONObject;)V

    goto :restore_done

    :restore_create
    invoke-direct {p0, p2, p1}, Lorg/stillseal/app/Vault;->fresh(Ljava/lang/String;Lorg/json/JSONObject;)V

    :restore_done
    :try_end_0
    .catchall {:try_start_0 .. :try_end_0} :catchall_0

    monitor-exit p0

    return-void

    :catchall_0
    move-exception p1

    monitor-exit p0

    throw p1
.end method""",
)
manifest = target / "AndroidManifest.xml"
replace(manifest, 'package="org.stillseal.app"', f'package="{package_id}"')
if package_id.endswith(".debug"):
    replace(manifest, 'android:debuggable="false"', 'android:debuggable="true"')
replace(manifest, 'android:icon="@mipmap/ic_launcher"',
        'android:icon="@mipmap/ic_launcher" android:roundIcon="@mipmap/ic_launcher_round"')
replace(manifest, 'android:name=".MainActivity"', 'android:name="org.stillseal.app.MainActivity"')
replace(manifest, 'android:name=".IsolatedReader"', 'android:name="org.stillseal.app.IsolatedReader"')
replace(
    manifest,
    """            <intent-filter>
                <action android:name="android.intent.action.MAIN"/>
                <category android:name="android.intent.category.LAUNCHER"/>
            </intent-filter>""",
    """            <intent-filter>
                <action android:name="android.intent.action.MAIN"/>
                <category android:name="android.intent.category.LAUNCHER"/>
            </intent-filter>
            <intent-filter>
                <action android:name="android.intent.action.SEND"/>
                <category android:name="android.intent.category.DEFAULT"/>
                <data android:mimeType="*/*"/>
            </intent-filter>
            <intent-filter>
                <action android:name="android.intent.action.SEND_MULTIPLE"/>
                <category android:name="android.intent.category.DEFAULT"/>
                <data android:mimeType="*/*"/>
            </intent-filter>""",
)
replace(
    manifest,
    '    <uses-permission android:name="android.permission.USE_BIOMETRIC"/>',
    '    <uses-permission android:name="android.permission.USE_BIOMETRIC"/>\n'
    '    <uses-permission android:name="android.permission.POST_NOTIFICATIONS"/>\n'
    '    <uses-permission android:name="android.permission.FOREGROUND_SERVICE"/>\n'
    '    <uses-permission android:name="android.permission.FOREGROUND_SERVICE_DATA_SYNC"/>',
)
replace(
    manifest,
    '        <service android:exported="false" android:isolatedProcess="true" android:name="org.stillseal.app.IsolatedReader" android:process=":archive_reader" android:stopWithTask="true"/>',
    '        <service android:exported="false" android:isolatedProcess="true" android:name="org.stillseal.app.IsolatedReader" android:process=":archive_reader" android:stopWithTask="true"/>\n'
    '        <service android:exported="false" android:foregroundServiceType="dataSync" android:name="org.stillseal.app.EncryptKeepAliveService" android:stopWithTask="false"/>',
)
replace(target / "apktool.yml", "versionCode: 4\n  versionName: 0.1.3", "versionCode: 9\n  versionName: 1.0")
replace(target / "res/values/strings.xml", ">Stillseal</string>", ">StillSeal</string>")
ops = target / "smali/org/stillseal/app/ArchiveOps.smali"
replace(ops, ".method private static read(", ".method static read(")
replace(ops, ".method private static snapshot(", ".method static snapshot(")
replace(ops, ".method private static declared-synchronized release(", ".method static declared-synchronized release(")
replace(ops, ".method private static declared-synchronized temp(", ".method static declared-synchronized temp(")
replace(
    target / "smali/org/stillseal/app/ArchiveOps$ReadResult.smali",
    "    accessFlags = 0x1a",
    "    accessFlags = 0x18",
)
replace(
    bridge,
    """.method private execute(Lorg/stillseal/app/AppBridge$Job;)V
    .locals 2

    .line 479
    iget-object v0, p0, Lorg/stillseal/app/AppBridge;->worker:Ljava/util/concurrent/ExecutorService;""",
    """.method private execute(Lorg/stillseal/app/AppBridge$Job;)V
    .locals 2

    invoke-static {p0, p1}, Lorg/stillseal/app/JobKeepAlive;->begin(Lorg/stillseal/app/AppBridge;Lorg/stillseal/app/AppBridge$Job;)V

    .line 479
    iget-object v0, p0, Lorg/stillseal/app/AppBridge;->worker:Ljava/util/concurrent/ExecutorService;""",
)
replace(
    bridge,
    """    invoke-direct/range {v2 .. v7}, Lorg/stillseal/app/AppBridge$$ExternalSyntheticLambda14;-><init>(Lorg/stillseal/app/AppBridge;Lorg/stillseal/app/AppBridge$Job;ZLjava/lang/Object;Lorg/json/JSONObject;)V

    invoke-virtual {v0, v2}, Landroid/os/Handler;->post(Ljava/lang/Runnable;)Z

    return-void
.end method""",
    """    invoke-direct/range {v2 .. v7}, Lorg/stillseal/app/AppBridge$$ExternalSyntheticLambda14;-><init>(Lorg/stillseal/app/AppBridge;Lorg/stillseal/app/AppBridge$Job;ZLjava/lang/Object;Lorg/json/JSONObject;)V

    invoke-virtual {v0, v2}, Landroid/os/Handler;->post(Ljava/lang/Runnable;)Z

    invoke-static {}, Lorg/stillseal/app/JobKeepAlive;->end()V

    return-void
.end method""",
)
replace(
    bridge,
    """    :pswitch_10
    invoke-direct {p0, p1}, Lorg/stillseal/app/AppBridge;->encrypt(Lorg/stillseal/app/AppBridge$Job;)Ljava/lang/Object;

    move-result-object p0

    return-object p0""",
    """    :pswitch_10
    invoke-direct {p0, p1}, Lorg/stillseal/app/AppBridge;->encrypt(Lorg/stillseal/app/AppBridge$Job;)Ljava/lang/Object;

    move-result-object v0

    invoke-static {p0, p1, v0}, Lorg/stillseal/app/ShredAfterEncrypt;->afterEncrypt(Lorg/stillseal/app/AppBridge;Lorg/stillseal/app/AppBridge$Job;Ljava/lang/Object;)Ljava/lang/Object;

    move-result-object p0

    return-object p0""",
)
replace(
    bridge,
    """    iput-object p2, p1, Lorg/stillseal/app/AppBridge$Job;->tree:Landroid/net/Uri;

    .line 387
    :goto_0
    invoke-direct {p0, p1}, Lorg/stillseal/app/AppBridge;->execute(Lorg/stillseal/app/AppBridge$Job;)V

    return-void""",
    """    invoke-static {p0, p1, p2}, Lorg/stillseal/app/FolderPicker;->retryDestination(Lorg/stillseal/app/AppBridge;Lorg/stillseal/app/AppBridge$Job;Landroid/net/Uri;)Z
    move-result v0
    if-eqz v0, :destination_ready
    return-void
    :destination_ready
    iput-object p2, p1, Lorg/stillseal/app/AppBridge$Job;->tree:Landroid/net/Uri;

    .line 387
    :goto_0
    invoke-static {p0, p1}, Lorg/stillseal/app/ShredAfterEncrypt;->confirmThenExecute(Lorg/stillseal/app/AppBridge;Lorg/stillseal/app/AppBridge$Job;)Z

    move-result v0

    if-eqz v0, :cond_execute_now

    return-void

    :cond_execute_now
    invoke-direct {p0, p1}, Lorg/stillseal/app/AppBridge;->execute(Lorg/stillseal/app/AppBridge$Job;)V

    return-void""",
)
replace(
    bridge,
    """.method lockForPrivacy()V
    .locals 2

    .line 786
    const-string v0, ""

    const/4 v1, 0x1

    invoke-direct {p0, v0, v1}, Lorg/stillseal/app/AppBridge;->lock(Ljava/lang/String;Z)V

    return-void
.end method""",
    """.method lockForPrivacy()V
    .locals 2

    iget-object v0, p0, Lorg/stillseal/app/AppBridge;->active:Lorg/stillseal/app/AppBridge$Job;

    invoke-static {v0}, Lorg/stillseal/app/JobKeepAlive;->protects(Lorg/stillseal/app/AppBridge$Job;)Z

    move-result v0

    if-eqz v0, :cond_lock

    return-void

    :cond_lock
    .line 786
    const-string v0, ""

    const/4 v1, 0x1

    invoke-direct {p0, v0, v1}, Lorg/stillseal/app/AppBridge;->lock(Ljava/lang/String;Z)V

    return-void
.end method""",
)
replace(
    bridge,
    """    iget v0, p0, Lorg/stillseal/app/AppBridge;->picker:I

    if-gez v0, :cond_0

    iget-boolean v0, p0, Lorg/stillseal/app/AppBridge;->biometric:Z

    if-nez v0, :cond_0

    const-string v0, ""

    const/4 v1, 0x0

    invoke-direct {p0, v0, v1}, Lorg/stillseal/app/AppBridge;->lock(Ljava/lang/String;Z)V""",
    """    iget v0, p0, Lorg/stillseal/app/AppBridge;->picker:I

    if-gez v0, :cond_0

    iget-boolean v0, p0, Lorg/stillseal/app/AppBridge;->biometric:Z

    if-nez v0, :cond_0

    iget-object v0, p0, Lorg/stillseal/app/AppBridge;->active:Lorg/stillseal/app/AppBridge$Job;

    invoke-static {v0}, Lorg/stillseal/app/JobKeepAlive;->protects(Lorg/stillseal/app/AppBridge$Job;)Z

    move-result v0

    if-nez v0, :cond_0

    const-string v0, ""

    const/4 v1, 0x0

    invoke-direct {p0, v0, v1}, Lorg/stillseal/app/AppBridge;->lock(Ljava/lang/String;Z)V""",
)
replace(
    bridge,
    """    iget-object v1, p0, Lorg/stillseal/app/AppBridge;->active:Lorg/stillseal/app/AppBridge$Job;

    if-eqz v1, :cond_1

    iget-object v1, v1, Lorg/stillseal/app/AppBridge$Job;->cancel:Ljava/util/concurrent/atomic/AtomicBoolean;

    invoke-virtual {v1, v0}, Ljava/util/concurrent/atomic/AtomicBoolean;->set(Z)V

    .line 837""",
    """    iget-object v1, p0, Lorg/stillseal/app/AppBridge;->active:Lorg/stillseal/app/AppBridge$Job;

    if-eqz v1, :cond_1

    invoke-static {v1}, Lorg/stillseal/app/JobKeepAlive;->protects(Lorg/stillseal/app/AppBridge$Job;)Z

    move-result v2

    if-nez v2, :cond_1

    iget-object v1, v1, Lorg/stillseal/app/AppBridge$Job;->cancel:Ljava/util/concurrent/atomic/AtomicBoolean;

    invoke-virtual {v1, v0}, Ljava/util/concurrent/atomic/AtomicBoolean;->set(Z)V

    .line 837""",
)
payload = target / "smali/org/stillseal/app/Payload.smali"
# Keep the ZIP owned by the encrypt call, including failures before the pipe writer starts.
encrypt_args = ("Landroid/content/Context;Ljava/lang/String;Ljava/lang/String;Landroid/net/Uri;"
                "Ljava/util/List;[BLandroid/net/Uri;Ljava/lang/String;Lorg/stillseal/app/ArchiveOps$Progress;"
                "Ljava/util/concurrent/atomic/AtomicBoolean;")
encrypt_signature = f"encrypt({encrypt_args})Lorg/json/JSONObject;"
replace(ops, f".method public static {encrypt_signature}", f""".method public static {encrypt_signature}
    .locals 1
    invoke-static/range {{p0 .. p9}}, Lorg/stillseal/app/FolderZip;->{encrypt_signature}
    move-result-object v0
    return-object v0
.end method

.method static encryptWithStage({encrypt_args}Ljava/io/File;)Lorg/json/JSONObject;""")
replace(ops, '''"Landroid/net/Uri;",
            "Ljava/lang/String;",
            "Lorg/stillseal/app/ArchiveOps$Progress;",
            "Ljava/util/concurrent/atomic/AtomicBoolean;",''', '''"Landroid/net/Uri;",
            "Ljava/lang/String;",
            "Lorg/stillseal/app/ArchiveOps$Progress;",
            "Ljava/util/concurrent/atomic/AtomicBoolean;",
            "Ljava/io/File;",''')

# Pass the context through to ZIP extraction so both passes use the app cache.
read_args = ("Ljava/io/InputStream;JLorg/stillseal/app/Payload$Receiver;"
             "Ljava/util/concurrent/atomic/AtomicBoolean;")
read_method = f"read({read_args})Lorg/stillseal/app/Payload;"
read_with_context = f"read({read_args}Landroid/content/Context;)Lorg/stillseal/app/Payload;"
replace(payload, f".method static {read_method}", f".method static {read_with_context}")
replace(ops, '''    .line 335
    const-string p0, "SHA-256"''', '''    move-object v9, v4

    .line 335
    const-string p0, "SHA-256"''')
replace(ops, f"""    move-object/from16 p1, p4

    move-object/from16 v7, p5

    invoke-static {{v4, v5, v6, p1, v7}}, Lorg/stillseal/app/Payload;->{read_method}""",
        f"""    move-object/from16 v7, p4
    move-object/from16 v8, p5
    invoke-static/range {{v4 .. v9}}, Lorg/stillseal/app/Payload;->{read_with_context}""")
replace(
    payload,
    ".field signer:Ljava/lang/String;",
    ".field signer:Ljava/lang/String;\n.field packed:Z\n.field zip:Ljava/io/File;\n.field zipSize:J",
)
replace(
    payload,
    """    const-string v1, "entries"

    .line 192
    invoke-virtual {p0, v1, v0}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;

    move-result-object p0

    .line 193
    invoke-virtual {p0}, Lorg/json/JSONObject;->toString()Ljava/lang/String;""",
    """    const-string v1, "entries"

    .line 192
    invoke-virtual {p0, v1, v0}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;

    move-result-object p0

    if-eqz v4, :folder_pack_done

    const-string v1, "pack"

    const-string v2, "zip"

    invoke-virtual {p0, v1, v2}, Lorg/json/JSONObject;->put(Ljava/lang/String;Ljava/lang/Object;)Lorg/json/JSONObject;

    move-result-object p0

    :folder_pack_done
    .line 193
    invoke-virtual {p0}, Lorg/json/JSONObject;->toString()Ljava/lang/String;""",
)
replace(
    payload,
    """    .line 186
    :cond_1
    new-instance v1, Lorg/json/JSONObject;

    invoke-direct {v1}, Lorg/json/JSONObject;-><init>()V""",
    """    .line 186
    :cond_1
    iget-object v4, p0, Lorg/stillseal/app/Payload;->kind:Ljava/lang/String;

    const-string v5, "folder"

    invoke-virtual {v5, v4}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v4

    new-instance v1, Lorg/json/JSONObject;

    invoke-direct {v1}, Lorg/json/JSONObject;-><init>()V""",
)
replace(
    payload,
    """    const/4 v6, 0x4

    const/4 v7, 0x1

    const/4 v8, 0x2

    const/4 v9, 0x3

    sparse-switch v5, :sswitch_data_0""",
    """    const/4 v6, 0x4

    const/4 v7, 0x1

    const/4 v8, 0x2

    const/4 v9, 0x3

    const/4 v10, 0x5

    sparse-switch v5, :sswitch_data_0""",
)
replace(
    payload,
    """    :sswitch_4
    const-string v5, "entries"

    invoke-virtual {v4, v5}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v4

    if-eqz v4, :cond_0

    move v4, v6

    goto :goto_2

    :cond_0""",
    """    :sswitch_4
    const-string v5, "entries"

    invoke-virtual {v4, v5}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v4

    if-eqz v4, :cond_0

    move v4, v6

    goto :goto_2

    :sswitch_5
    const-string v5, "pack"

    invoke-virtual {v4, v5}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v4

    if-eqz v4, :cond_0

    move v4, v10

    goto :goto_2

    :cond_0""",
)
replace(
    payload,
    """    if-eq v4, v9, :cond_6

    if-ne v4, v6, :cond_5

    .line 258
    invoke-virtual {v3}, Landroid/util/JsonReader;->beginArray()V""",
    """    if-eq v4, v9, :cond_6

    if-ne v4, v6, :ss_pack_field

    .line 258
    invoke-virtual {v3}, Landroid/util/JsonReader;->beginArray()V""",
)
replace(
    payload,
    """    .line 271
    :cond_5
    invoke-static {}, Lorg/stillseal/app/Payload;->invalid()Ljava/io/IOException;

    move-result-object p0

    throw p0""",
    """    :ss_pack_field
    if-ne v4, v10, :cond_5

    invoke-static {v3}, Lorg/stillseal/app/Payload;->string(Landroid/util/JsonReader;)Ljava/lang/String;

    move-result-object v4

    const-string v5, "zip"

    invoke-virtual {v4, v5}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v4

    if-eqz v4, :ss_pack_ok

    invoke-static {}, Lorg/stillseal/app/Payload;->invalid()Ljava/io/IOException;

    move-result-object p0

    throw p0

    :ss_pack_ok
    const/4 v4, 0x1

    iput-boolean v4, v1, Lorg/stillseal/app/Payload;->packed:Z

    goto/16 :goto_0

    .line 271
    :cond_5
    invoke-static {}, Lorg/stillseal/app/Payload;->invalid()Ljava/io/IOException;

    move-result-object p0

    throw p0""",
)
replace(
    payload,
    """    :cond_d
    invoke-virtual {v3}, Landroid/util/JsonReader;->endObject()V

    .line 275
    invoke-interface {v2}, Ljava/util/Set;->size()I

    move-result p0

    const/4 v0, 0x5

    if-ne p0, v0, :cond_e""",
    """    :cond_d
    invoke-virtual {v3}, Landroid/util/JsonReader;->endObject()V

    iget-boolean p0, v1, Lorg/stillseal/app/Payload;->packed:Z

    if-eqz p0, :ss_keys

    iget-object p0, v1, Lorg/stillseal/app/Payload;->kind:Ljava/lang/String;

    const-string v0, "folder"

    invoke-virtual {v0, p0}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result p0

    if-eqz p0, :ss_keys

    invoke-static {}, Lorg/stillseal/app/Payload;->invalid()Ljava/io/IOException;

    move-result-object p0

    throw p0

    :ss_keys
    .line 275
    invoke-interface {v2}, Ljava/util/Set;->size()I

    move-result p0

    iget-boolean v0, v1, Lorg/stillseal/app/Payload;->packed:Z

    if-eqz v0, :ss_five

    const/4 v0, 0x6

    goto :ss_cmp

    :ss_five
    const/4 v0, 0x5

    :ss_cmp
    if-ne p0, v0, :cond_e""",
)
replace(
    payload,
    """        0x323b94 -> :sswitch_3
        0x337a8b -> :sswitch_2
        0x12962093 -> :sswitch_1""",
    """        0x323b94 -> :sswitch_3
        0x337a8b -> :sswitch_2
        0x346099 -> :sswitch_5
        0x12962093 -> :sswitch_1""",
)
replace(
    payload,
    """    invoke-interface {v0, v3}, Lorg/stillseal/app/Payload$Receiver;->start(Lorg/stillseal/app/Payload;)V

    const/4 v6, 0x0

    move v7, v6

    .line 395
    :goto_1""",
    """    invoke-static {v1, v3}, Lorg/stillseal/app/FolderZip;->shouldUnpack(Ljava/io/DataInputStream;Lorg/stillseal/app/Payload;)Z
    move-result v6
    if-nez v6, :size_checked
    iget-wide v9, v3, Lorg/stillseal/app/Payload;->total:J
    cmp-long v7, v9, p1
    if-gtz v7, :cond_8

    :size_checked
    invoke-interface {v0, v3}, Lorg/stillseal/app/Payload$Receiver;->start(Lorg/stillseal/app/Payload;)V
    if-eqz v6, :legacy_read

    move-object/from16 v6, p4
    move-object/from16 v7, p5
    invoke-static {v1, v3, v0, v6, v7}, Lorg/stillseal/app/FolderZip;->read(Ljava/io/DataInputStream;Lorg/stillseal/app/Payload;Lorg/stillseal/app/Payload$Receiver;Ljava/util/concurrent/atomic/AtomicBoolean;Landroid/content/Context;)V

    return-object v3

    :legacy_read
    const/4 v6, 0x0

    move v7, v6

    .line 395
    :goto_1""",
)
replace(
    payload,
    """.method write(Landroid/content/Context;[B[BLjava/io/OutputStream;Ljava/util/concurrent/atomic/AtomicBoolean;)V
    .locals 10

    .line 325
    array-length v0, p2""",
    """.method write(Landroid/content/Context;[B[BLjava/io/OutputStream;Ljava/util/concurrent/atomic/AtomicBoolean;)V
    .locals 10

    iget-boolean v0, p0, Lorg/stillseal/app/Payload;->packed:Z

    if-eqz v0, :legacy_write

    invoke-static {p0, p2, p4, p5}, Lorg/stillseal/app/FolderZip;->write(Lorg/stillseal/app/Payload;[BLjava/io/OutputStream;Ljava/util/concurrent/atomic/AtomicBoolean;)V

    return-void

    :legacy_write
    .line 325
    array-length v0, p2""",
)
replace(
    payload,
    """.method wireSize([B)J
    .locals 12

    .line 317
    array-length v0, p1""",
    """.method wireSize([B)J
    .locals 12

    iget-boolean v0, p0, Lorg/stillseal/app/Payload;->packed:Z

    if-eqz v0, :legacy_wire

    invoke-static {p0, p1}, Lorg/stillseal/app/FolderZip;->wireSize(Lorg/stillseal/app/Payload;[B)J

    move-result-wide p0

    return-wide p0

    :legacy_wire
    .line 317
    array-length v0, p1""",
)
replace(
    ops,
    """    invoke-static/range {v1 .. v6}, Lorg/stillseal/app/Payload;->build(Landroid/content/Context;Ljava/lang/String;[BLandroid/net/Uri;Ljava/lang/String;Ljava/util/concurrent/atomic/AtomicBoolean;)Lorg/stillseal/app/Payload;

    move-result-object v0

    move-object v12, v2

    .line 220
    invoke-virtual {v0}, Lorg/stillseal/app/Payload;->manifest()[B""",
    """    invoke-static/range {v1 .. v6}, Lorg/stillseal/app/Payload;->build(Landroid/content/Context;Ljava/lang/String;[BLandroid/net/Uri;Ljava/lang/String;Ljava/util/concurrent/atomic/AtomicBoolean;)Lorg/stillseal/app/Payload;

    move-result-object v0

    move-object v12, v2

    move-object/from16 v7, p10
    invoke-static {v1, v0, v6, v7}, Lorg/stillseal/app/FolderZip;->prepare(Landroid/content/Context;Lorg/stillseal/app/Payload;Ljava/util/concurrent/atomic/AtomicBoolean;Ljava/io/File;)V

    .line 220
    invoke-virtual {v0}, Lorg/stillseal/app/Payload;->manifest()[B"""
)
# After manifest() is patched, insert ensurePack on the following move-result in ArchiveOps.
replace(
    ops,
    """    invoke-virtual {v0}, Lorg/stillseal/app/Payload;->manifest()[B

    move-result-object v4

    .line 221
    invoke-virtual {v0, v4}, Lorg/stillseal/app/Payload;->wireSize([B)J""",
    """    invoke-virtual {v0}, Lorg/stillseal/app/Payload;->manifest()[B

    move-result-object v4

    invoke-static {v0, v4}, Lorg/stillseal/app/FolderZip;->ensurePack(Lorg/stillseal/app/Payload;[B)[B

    move-result-object v4

    .line 221
    invoke-virtual {v0, v4}, Lorg/stillseal/app/Payload;->wireSize([B)J""",
)
replace(
    payload,
    "invoke-static {v3}, Lorg/stillseal/app/Payload;->parse([B)Lorg/stillseal/app/Payload;",
    "invoke-static {v3}, Lorg/stillseal/app/FolderZip;->parseManifest([B)Lorg/stillseal/app/Payload;",
)
# Compressed folder contents can be larger than the ciphertext. Payload.validate bounds the
# sum of the manifest sizes; extraction checks each entry. Legacy records keep the wire bound.
replace(payload, """    .line 392
    iget-wide v9, v3, Lorg/stillseal/app/Payload;->total:J

    cmp-long v6, v9, p1

    if-gtz v6, :cond_8
""", "")
replace(
    target / "smali/org/stillseal/app/FilesAPI.smali",
    'const-string p1, "In the picker, open Internal storage or your SD card, then choose the item inside a folder."',
    'const-string p1, "In the picker, open Internal storage or your SD card, then choose a file."',
)
replace(
    target / "smali/org/stillseal/app/FilesAPI.smali",
    "invoke-static {v1}, Lorg/stillseal/app/Payload;->name(Ljava/lang/String;)Ljava/lang/String;",
    "invoke-static {v1}, Lorg/stillseal/app/PayloadNames;->archiveName(Ljava/lang/String;)Ljava/lang/String;",
)
replace(
    bridge,
    "iget-object p1, p1, Lorg/stillseal/app/AppBridge$Job;->initialDirectory:Landroid/net/Uri;",
    """invoke-static {p1}, Lorg/stillseal/app/FolderPicker;->initialDirectory(Lorg/stillseal/app/AppBridge$Job;)Landroid/net/Uri;
    move-result-object p1""",
)
replace(
    bridge,
    'const-string v2, "Choose folder"',
    """invoke-static {p1, v1}, Lorg/stillseal/app/FolderPicker;->labelDestination(Lorg/stillseal/app/AppBridge$Job;Landroid/app/AlertDialog$Builder;)Ljava/lang/String;
    move-result-object v2""",
)
replace(
    bridge,
    """    invoke-static {v1, p1}, Lorg/stillseal/app/FilesAPI;->metadata(Landroid/content/Context;Landroid/net/Uri;)Lorg/json/JSONObject;""",
    """    invoke-static {p2, p1}, Lorg/stillseal/app/FolderPicker;->validateSource(Lorg/stillseal/app/AppBridge$Job;Landroid/net/Uri;)V
    invoke-static {v1, p1}, Lorg/stillseal/app/FilesAPI;->metadata(Landroid/content/Context;Landroid/net/Uri;)Lorg/json/JSONObject;""",
)
with bridge.open("a", encoding="utf-8") as out:
    out.write("""
.method final chooseDestination(Lorg/stillseal/app/AppBridge$Job;)V
    .locals 1
    const/4 v0, 0x1
    invoke-direct {p0, p1, v0, v0}, Lorg/stillseal/app/AppBridge;->choose(Lorg/stillseal/app/AppBridge$Job;ZZ)V
    return-void
.end method
""")
# Replace ArchiveOps.encrypt's string-only destination check with the provider's
# ancestry check as well. Both documents have already passed FilesAPI.inspect.
ops_text = ops.read_text()
guard_start = ops_text.index("    iget-object v3, v3, Lorg/stillseal/app/FilesAPI$Doc;->id:Ljava/lang/String;\n\n    .line 208")
guard_end = ops_text.index("    :cond_9\n    move-object/from16 v0, p3", guard_start)
replace(
    ops,
    ops_text[guard_start:guard_end],
    """    invoke-static {v1, v3, v11}, Lorg/stillseal/app/FolderPicker;->requireOutside(Landroid/content/Context;Lorg/stillseal/app/FilesAPI$Doc;Lorg/stillseal/app/FilesAPI$Doc;)V

""",
)
replace(
    payload,
    """    .line 389
    const-string v6, "stillseal.json"

    invoke-static {v6, v7, v8}, Lorg/stillseal/app/Payload;->header(Ljava/lang/String;J)[B

    move-result-object v6

    invoke-static {v3, v6}, Ljava/util/Arrays;->equals([B[B)Z

    move-result v3

    if-eqz v3, :cond_9""",
    """    .line 389
    invoke-static {v3}, Lorg/stillseal/app/FolderZip;->jsonRecord([B)Z

    move-result v3

    if-eqz v3, :cond_9""",
)
replace(
    bridge,
    'const-string p4, "Choose the folder using the Android folder picker."',
    'const-string p4, "Choose a destination folder using the Android folder picker."',
)
replace(
    bridge,
    'const-string p4, "Confirm the folder to grant access to its contents."',
    'const-string p4, "Confirm the destination folder to grant access to it."',
)
replace(
    bridge,
    """.method public static synthetic $r8$lambda$bLAL9XA6dJ-aNKBO5FbOu-AU5XY(Lorg/stillseal/app/AppBridge;Lorg/stillseal/app/AppBridge$Job;I)V
    .locals 2

    .line 721
    iget-object v0, p0, Lorg/stillseal/app/AppBridge;->active:Lorg/stillseal/app/AppBridge$Job;

    if-ne v0, p1, :cond_1

    .line 721
    iget-boolean v0, p0, Lorg/stillseal/app/AppBridge;->closed:Z

    if-nez v0, :cond_1

    .line 726
    invoke-static {p2}, Ljava/lang/Integer;->valueOf(I)Ljava/lang/Integer;

    move-result-object p2

    .line 728
    const-string v0, "encrypt"

    iget-object p1, p1, Lorg/stillseal/app/AppBridge$Job;->op:Ljava/lang/String;

    invoke-virtual {v0, p1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result p1

    if-eqz p1, :cond_0

    const-string p1, "Encrypting"

    goto :goto_0

    :cond_0
    const-string p1, "Verifying and decrypting"

    :goto_0
    const-string v0, "percent"

    const-string v1, "message"

    filled-new-array {v0, p2, v1, p1}, [Ljava/lang/Object;

    move-result-object p1

    .line 724
    invoke-static {p1}, Lorg/stillseal/app/AppBridge;->object([Ljava/lang/Object;)Lorg/json/JSONObject;

    move-result-object p1

    .line 722
    const-string p2, "progress"

    invoke-direct {p0, p2, p1}, Lorg/stillseal/app/AppBridge;->event(Ljava/lang/String;Lorg/json/JSONObject;)V

    :cond_1
    return-void
.end method""",
    """.method public static synthetic $r8$lambda$bLAL9XA6dJ-aNKBO5FbOu-AU5XY(Lorg/stillseal/app/AppBridge;Lorg/stillseal/app/AppBridge$Job;I)V
    .locals 2

    const-string v0, "encrypt"

    iget-object v1, p1, Lorg/stillseal/app/AppBridge$Job;->op:Ljava/lang/String;

    invoke-virtual {v0, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v0

    if-eqz v0, :progress_enc

    const-string v0, "Decrypting…"

    goto :progress_msg

    :progress_enc
    const-string v0, "Encrypting…"

    :progress_msg
    invoke-static {p0, p1, p2, v0}, Lorg/stillseal/app/JobKeepAlive;->progress(Lorg/stillseal/app/AppBridge;Lorg/stillseal/app/AppBridge$Job;ILjava/lang/String;)V

    return-void
.end method""",
)
activity = target / "smali/org/stillseal/app/MainActivity.smali"
replace(
    activity,
    """    iput-boolean v4, p0, Lorg/stillseal/app/MainActivity;->receiverRegistered:Z

    .line 230
    iget-object p0, p0, Lorg/stillseal/app/MainActivity;->web:Landroid/webkit/WebView;""",
    """    iput-boolean v4, p0, Lorg/stillseal/app/MainActivity;->receiverRegistered:Z

    invoke-static {p0}, Lorg/stillseal/app/JobKeepAlive;->requestNotificationPermission(Landroid/app/Activity;)V

    invoke-static {p0}, Lorg/stillseal/app/ShareIntake;->capture(Landroid/app/Activity;)V

    .line 230
    iget-object p0, p0, Lorg/stillseal/app/MainActivity;->web:Landroid/webkit/WebView;""",
)
replace(
    activity,
    """.method protected onResume()V
    .locals 0

    .line 305
    invoke-super {p0}, Landroid/app/Activity;->onResume()V

    .line 306
    iget-object p0, p0, Lorg/stillseal/app/MainActivity;->bridge:Lorg/stillseal/app/AppBridge;

    if-eqz p0, :cond_0

    invoke-virtual {p0}, Lorg/stillseal/app/AppBridge;->resumed()V

    :cond_0
    return-void
.end method""",
    """.method protected onResume()V
    .locals 1

    .line 305
    invoke-super {p0}, Landroid/app/Activity;->onResume()V

    .line 306
    iget-object v0, p0, Lorg/stillseal/app/MainActivity;->bridge:Lorg/stillseal/app/AppBridge;

    if-eqz v0, :cond_0

    invoke-virtual {v0}, Lorg/stillseal/app/AppBridge;->resumed()V

    :cond_0
    invoke-static {p0}, Lorg/stillseal/app/ShareIntake;->onForeground(Landroid/app/Activity;)V

    return-void
.end method""",
)
with activity.open("a", encoding="utf-8") as out:
    out.write("""
.method protected onNewIntent(Landroid/content/Intent;)V
    .locals 0

    invoke-super {p0, p1}, Landroid/app/Activity;->onNewIntent(Landroid/content/Intent;)V

    invoke-virtual {p0, p1}, Landroid/app/Activity;->setIntent(Landroid/content/Intent;)V

    invoke-static {p0}, Lorg/stillseal/app/ShareIntake;->capture(Landroid/app/Activity;)V

    return-void
.end method
""")
with bridge.open("a", encoding="utf-8") as out:
    out.write("""
.method public setThemeColors(IIII)V
    .locals 1
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation
    iget-object v0, p0, Lorg/stillseal/app/AppBridge;->activity:Lorg/stillseal/app/MainActivity;
    invoke-static {v0, p1, p2, p3, p4}, Lorg/stillseal/app/ThemeChrome;->apply(Landroid/app/Activity;IIII)V
    return-void
.end method

.method public consumeShare()V
    .locals 1
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation
    iget-object v0, p0, Lorg/stillseal/app/AppBridge;->activity:Lorg/stillseal/app/MainActivity;
    invoke-static {v0}, Lorg/stillseal/app/ShareIntake;->markReady(Landroid/app/Activity;)V
    return-void
.end method

.method public takeShareMark()Z
    .locals 1
    .annotation runtime Landroid/webkit/JavascriptInterface;
    .end annotation
    invoke-static {}, Lorg/stillseal/app/ShareIntake;->takeShareMark()Z
    move-result v0
    return v0
.end method

.method final host()Lorg/stillseal/app/MainActivity;
    .locals 1
    iget-object p0, p0, Lorg/stillseal/app/AppBridge;->activity:Lorg/stillseal/app/MainActivity;
    return-object p0
.end method

.method final vault()Lorg/stillseal/app/Vault;
    .locals 1
    iget-object p0, p0, Lorg/stillseal/app/AppBridge;->vault:Lorg/stillseal/app/Vault;
    return-object p0
.end method

.method final runJob(Lorg/stillseal/app/AppBridge$Job;)V
    .locals 0
    invoke-direct {p0, p1}, Lorg/stillseal/app/AppBridge;->execute(Lorg/stillseal/app/AppBridge$Job;)V
    return-void
.end method

.method final finishJob(Lorg/stillseal/app/AppBridge$Job;ZLjava/lang/Object;Lorg/json/JSONObject;)V
    .locals 0
    invoke-direct {p0, p1, p2, p3, p4}, Lorg/stillseal/app/AppBridge;->done(Lorg/stillseal/app/AppBridge$Job;ZLjava/lang/Object;Lorg/json/JSONObject;)V
    return-void
.end method

.method final emitProgress(Lorg/stillseal/app/AppBridge$Job;ILjava/lang/String;)V
    .locals 3
    iget-boolean v0, p0, Lorg/stillseal/app/AppBridge;->closed:Z
    if-eqz v0, :emit_done
    iget-object v0, p0, Lorg/stillseal/app/AppBridge;->active:Lorg/stillseal/app/AppBridge$Job;
    if-eq v0, p1, :emit_done
    if-ltz p2, :emit_indeterminate
    invoke-static {p2}, Ljava/lang/Integer;->valueOf(I)Ljava/lang/Integer;
    move-result-object v0
    goto :emit_pack
    :emit_indeterminate
    sget-object v0, Lorg/json/JSONObject;->NULL:Ljava/lang/Object;
    :emit_pack
    const-string v1, "percent"
    const-string v2, "message"
    filled-new-array {v1, v0, v2, p3}, [Ljava/lang/Object;
    move-result-object v0
    invoke-static {v0}, Lorg/stillseal/app/AppBridge;->object([Ljava/lang/Object;)Lorg/json/JSONObject;
    move-result-object v0
    const-string v1, "progress"
    invoke-direct {p0, v1, v0}, Lorg/stillseal/app/AppBridge;->event(Ljava/lang/String;Lorg/json/JSONObject;)V
    :emit_done
    return-void
.end method
""")
replace(
    bridge,
    "    invoke-virtual {v1}, Landroid/app/Dialog;->show()V",
    """    invoke-virtual {v1}, Landroid/app/Dialog;->show()V
    iget-object v2, p0, Lorg/stillseal/app/AppBridge;->activity:Lorg/stillseal/app/MainActivity;
    invoke-static {v2, v1}, Lorg/stillseal/app/ThemeChrome;->styleDialog(Landroid/app/Activity;Landroid/app/AlertDialog;)V""",
)
for name in ("app.js", "api.js", "index.html", "app.css", "mobile.css", "qr.js"):
    shutil.copyfile(project / "ui" / name, target / "assets" / name)
vendor_js = project / "ui" / "vendor" / "jsQR.js"
if vendor_js.is_file():
    vendor_dest = target / "assets" / "vendor"
    vendor_dest.mkdir(exist_ok=True)
    shutil.copyfile(vendor_js, vendor_dest / "jsQR.js")
copied_js = (target / "assets" / "app.js").read_text(encoding="utf-8")
copied_html = (target / "assets" / "index.html").read_text(encoding="utf-8")
if "open-passwords" in copied_js or "StillsealPasswords" in copied_js or "Manage passwords" in copied_js:
    raise ValueError("Password manager UI must not ship in Android assets.")
if "passwords.js" in copied_html or "password-generator.js" in copied_html:
    raise ValueError("Password manager scripts must not load in Android assets.")
for leftover in ("passwords.js", "password-generator.js"):
    path = target / "assets" / leftover
    if path.exists():
        path.unlink()
packaged_assets = target / "assets" / "assets"
packaged_assets.mkdir(exist_ok=True)
for name in ("logo.png", "icon.svg"):
    shutil.copyfile(project / "ui" / "assets" / name, packaged_assets / name)
install_launcher_icons(target)
