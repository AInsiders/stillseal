"""Apply narrow, verifiable hooks to the original Android bytecode and resources."""
from pathlib import Path
import shutil
import sys

project = Path(__file__).resolve().parents[1]
target = Path(sys.argv[1])
source = target / "smali/org/stillseal/app"


def replace(path, old, new):
    prior = path.read_text()
    if prior.count(old) != 1:
        raise ValueError(f"Unexpected original code at {path.name}: {old[:60]}")
    path.write_text(prior.replace(old, new))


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
