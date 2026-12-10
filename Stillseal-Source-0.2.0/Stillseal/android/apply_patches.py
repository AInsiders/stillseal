"""Apply narrow, verifiable hooks to the original Android bytecode and resources."""
from pathlib import Path
import shutil
import sys

from PIL import Image, ImageDraw

project = Path(__file__).resolve().parents[1]
target = Path(sys.argv[1])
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
        '    <color name="window_background">#121816</color>\n'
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

.method public declared-synchronized passwordRecords(Ljava/lang/String;Lorg/json/JSONObject;)Ljava/lang/Object;
    .locals 3
    monitor-enter p0
    :password_begin
    invoke-direct {p0}, Lorg/stillseal/app/Vault;->require()V
    iget-object v0, p0, Lorg/stillseal/app/Vault;->state:Lorg/json/JSONObject;
    invoke-static {p1}, Lorg/stillseal/app/PasswordRecords;->writes(Ljava/lang/String;)Z
    move-result v1
    if-eqz v1, :password_operate
    invoke-static {v0}, Lorg/stillseal/app/Vault;->copy(Lorg/json/JSONObject;)Lorg/json/JSONObject;
    move-result-object v0
    :password_operate
    invoke-static {v0, p1, p2}, Lorg/stillseal/app/PasswordRecords;->operate(Lorg/json/JSONObject;Ljava/lang/String;Lorg/json/JSONObject;)Ljava/lang/Object;
    move-result-object v2
    if-eqz v1, :password_complete
    iget-object v1, p0, Lorg/stillseal/app/Vault;->header:Lorg/json/JSONObject;
    invoke-direct {p0, v0, v1}, Lorg/stillseal/app/Vault;->commit(Lorg/json/JSONObject;Lorg/json/JSONObject;)V
    :password_complete
    :password_end
    .catchall {:password_begin .. :password_end} :password_error
    monitor-exit p0
    return-object v2
    :password_error
    move-exception v0
    monitor-exit p0
    throw v0
.end method
""")
replace(vault, """    invoke-virtual {p0}, Lorg/json/JSONObject;->length()I

    move-result p1

    const/4 v1, 0x2

    if-ne p1, v1, :cond_8

    invoke-static {p0}, Lorg/stillseal/app/Vault;->union""", """    invoke-static {p0}, Lorg/stillseal/app/PasswordRecords;->validateState(Lorg/json/JSONObject;)V

    const/4 v1, 0x2

    invoke-static {p0}, Lorg/stillseal/app/Vault;->union""")
replace(vault, """    invoke-static {p1, p2}, Lorg/stillseal/app/Vault;->openBackup([BLjava/lang/String;)Lorg/json/JSONObject;

    move-result-object p1

    const-string p2, "identities" """.rstrip(),
        """    invoke-static {p1, p2}, Lorg/stillseal/app/Vault;->openBackup([BLjava/lang/String;)Lorg/json/JSONObject;

    move-result-object p1

    const-string v0, "passwordManager"
    invoke-virtual {p1, v0}, Lorg/json/JSONObject;->has(Ljava/lang/String;)Z
    move-result v0
    if-nez v0, :cond_1

    const-string p2, "identities" """.rstrip())
replace(bridge, """    packed-switch v10, :pswitch_data_0

    .line 625""", """    packed-switch v10, :pswitch_data_0

    iget-object v5, p1, Lorg/stillseal/app/AppBridge$Job;->op:Ljava/lang/String;
    invoke-static {v5}, Lorg/stillseal/app/PasswordRecords;->handles(Ljava/lang/String;)Z
    move-result v6
    if-eqz v6, :unsupported_recovered
    iget-object p0, p0, Lorg/stillseal/app/AppBridge;->vault:Lorg/stillseal/app/Vault;
    invoke-virtual {p0, v5, v3}, Lorg/stillseal/app/Vault;->passwordRecords(Ljava/lang/String;Lorg/json/JSONObject;)Ljava/lang/Object;
    move-result-object p0
    return-object p0
    :unsupported_recovered

    .line 625""")
replace(bridge, """    :cond_6
    if-eqz p2, :cond_9

    .line 527""", """    :cond_6
    if-eqz p2, :cond_9

    iget-object v6, p1, Lorg/stillseal/app/AppBridge$Job;->op:Ljava/lang/String;
    invoke-static {v6}, Lorg/stillseal/app/PasswordRecords;->handles(Ljava/lang/String;)Z
    move-result v7
    if-eqz v7, :password_delivered

    :credential_begin
    invoke-direct {p0}, Lorg/stillseal/app/AppBridge;->requireUnlocked()V
    const-string v7, "copyPassword"
    invoke-virtual {v7, v6}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v7
    if-eqz v7, :credential_reply
    iget-object v6, p0, Lorg/stillseal/app/AppBridge;->clipboard:Lorg/stillseal/app/ExpiringClipboard;
    check-cast p3, Ljava/lang/String;
    invoke-virtual {v6, p3}, Lorg/stillseal/app/ExpiringClipboard;->copy(Ljava/lang/String;)V
    sget-object p3, Ljava/lang/Boolean;->TRUE:Ljava/lang/Boolean;

    :credential_reply
    :credential_end
    .catch Ljava/lang/Exception; {:credential_begin .. :credential_end} :credential_rejected
    goto :cond_9

    :credential_rejected
    move-exception v6
    const/4 p2, 0x0
    const-string p3, "Unlock the vault and try again."
    goto :cond_9

    :password_delivered
    .line 527""")
bridge.write_text(bridge.read_text().replace('"0.1.3"', '"0.2.0"'))
manifest = target / "AndroidManifest.xml"
replace(manifest, 'package="org.stillseal.app"', 'package="org.stillseal.rebuilt"')
replace(manifest, 'android:icon="@mipmap/ic_launcher"',
        'android:icon="@mipmap/ic_launcher" android:roundIcon="@mipmap/ic_launcher_round"')
replace(manifest, 'android:name=".MainActivity"', 'android:name="org.stillseal.app.MainActivity"')
replace(manifest, 'android:name=".IsolatedReader"', 'android:name="org.stillseal.app.IsolatedReader"')
replace(target / "apktool.yml", "versionCode: 4\n  versionName: 0.1.3", "versionCode: 1\n  versionName: 0.2.0")
replace(target / "res/values/strings.xml", ">Stillseal</string>", ">StillSeal</string>")
for name in ("app.js", "index.html", "app.css", "mobile.css", "passwords.js", "password-generator.js"):
    shutil.copyfile(project / "ui" / name, target / "assets" / name)
packaged_assets = target / "assets" / "assets"
packaged_assets.mkdir(exist_ok=True)
for name in ("logo.png", "icon.svg"):
    shutil.copyfile(project / "ui" / "assets" / name, packaged_assets / name)
install_launcher_icons(target)
