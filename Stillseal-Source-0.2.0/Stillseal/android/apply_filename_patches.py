"""Retain the V1 layout and add the same extended-name profile as the desktop."""
from pathlib import Path
import sys

smali = Path(sys.argv[1]) / "smali/org/stillseal/app"


def edit(name, old, new):
    path = smali / (name + ".smali")
    source = path.read_text()
    if source.count(old) != 1:
        raise ValueError(f"Unexpected bytes for {name}: {old[:80]}")
    path.write_text(source.replace(old, new))


edit("Payload", ".field signer:Ljava/lang/String;", ".field signer:Ljava/lang/String;\n.field version:I")
edit("Payload", """    .line 166
    :goto_0
    invoke-virtual {p0}, Lorg/stillseal/app/Payload;->validate()V""",
    """    .line 166
    :goto_0
    invoke-static {p0}, Lorg/stillseal/app/PayloadNames;->chooseVersion(Lorg/stillseal/app/Payload;)V
    invoke-virtual {p0}, Lorg/stillseal/app/Payload;->validate()V""")
for register in ("p2", "p3"):
    old = f"invoke-static {{{register}}}, Lorg/stillseal/app/Payload;->name(Ljava/lang/String;)Ljava/lang/String;"
    edit("Payload", old, old.replace("Payload;->name", "PayloadNames;->archiveName"))
for register in ("v1", "v14"):
    edit("Payload", f"invoke-static {{{register}}}, Lorg/stillseal/app/Payload;->name(Ljava/lang/String;)Ljava/lang/String;",
         f"invoke-static {{v0, {register}}}, Lorg/stillseal/app/PayloadNames;->check(Lorg/stillseal/app/Payload;Ljava/lang/String;)V")
edit("Payload", "invoke-static {v6}, Lorg/stillseal/app/Payload;->fold(Ljava/lang/String;)Ljava/lang/String;",
     "invoke-static {v0, v6}, Lorg/stillseal/app/PayloadNames;->comparison(Lorg/stillseal/app/Payload;Ljava/lang/String;)Ljava/lang/String;")
edit("Payload", """:cond_a
    invoke-static {v3}, Lorg/stillseal/app/Payload;->number(Landroid/util/JsonReader;)J

    move-result-wide v4

    const-wide/16 v6, 0x1

    cmp-long v4, v4, v6

    if-nez v4, :cond_b""",
     """:cond_a
    invoke-static {v3}, Lorg/stillseal/app/Payload;->number(Landroid/util/JsonReader;)J

    move-result-wide v4
    invoke-static {v1, v4, v5}, Lorg/stillseal/app/PayloadNames;->receivedVersion(Lorg/stillseal/app/Payload;J)V""")
edit("Payload", """const-string v2, "version"

    const/4 v3, 0x1""",
     """const-string v2, "version"

    iget v3, p0, Lorg/stillseal/app/Payload;->version:I""")
edit("Payload", """.method matches(Lorg/stillseal/app/Payload;)Z
    .locals 8""",
     """.method matches(Lorg/stillseal/app/Payload;)Z
    .locals 8
    iget v0, p0, Lorg/stillseal/app/Payload;->version:I
    iget v2, p1, Lorg/stillseal/app/Payload;->version:I
    if-eq v0, v2, :version_matches
    const/4 v0, 0x0
    return v0
    :version_matches""")

publish = "ArchiveOps$Publish"
edit(publish, ".field root:Landroid/net/Uri;", ".field root:Landroid/net/Uri;\n.field plan:Lorg/stillseal/app/PayloadNames$Plan;")
edit(publish, """    iget-object v2, p1, Lorg/stillseal/app/Payload;->root:Ljava/lang/String;""",
     """    new-instance v2, Lorg/stillseal/app/PayloadNames$Plan;
    invoke-direct {v2, p1}, Lorg/stillseal/app/PayloadNames$Plan;-><init>(Lorg/stillseal/app/Payload;)V
    iput-object v2, p0, Lorg/stillseal/app/ArchiveOps$Publish;->plan:Lorg/stillseal/app/PayloadNames$Plan;
    iget-object v2, v2, Lorg/stillseal/app/PayloadNames$Plan;->root:Ljava/lang/String;""")
edit(publish, """    iget-object p0, p0, Lorg/stillseal/app/ArchiveOps$Publish;->c:Landroid/content/Context;

    iget-object v3, p1, Lorg/stillseal/app/Payload$Row;->path:Ljava/lang/String;

    add-int/lit8 v0, v0, 0x1

    .line 400
    invoke-virtual {v3, v0}, Ljava/lang/String;->substring(I)Ljava/lang/String;

    move-result-object v0""", """    iget-object v0, p0, Lorg/stillseal/app/ArchiveOps$Publish;->plan:Lorg/stillseal/app/PayloadNames$Plan;
    iget-object p0, p0, Lorg/stillseal/app/ArchiveOps$Publish;->c:Landroid/content/Context;
    iget-object v3, p1, Lorg/stillseal/app/Payload$Row;->path:Ljava/lang/String;
    invoke-virtual {v0, v3}, Lorg/stillseal/app/PayloadNames$Plan;->child(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v0""")
edit("ArchiveOps", """    iget-object v3, v10, Lorg/stillseal/app/ArchiveOps$ReadResult;->payload:Lorg/stillseal/app/Payload;

    iget-object v3, v3, Lorg/stillseal/app/Payload;->root:Ljava/lang/String;""",
     """    iget-object v3, v5, Lorg/stillseal/app/ArchiveOps$Publish;->plan:Lorg/stillseal/app/PayloadNames$Plan;
    const-string v4, "renamed"
    iget v3, v3, Lorg/stillseal/app/PayloadNames$Plan;->renamed:I
    invoke-virtual {p1, v4, v3}, Lorg/json/JSONObject;->put(Ljava/lang/String;I)Lorg/json/JSONObject;
    iget-object v3, v5, Lorg/stillseal/app/ArchiveOps$Publish;->plan:Lorg/stillseal/app/PayloadNames$Plan;
    iget-object v3, v3, Lorg/stillseal/app/PayloadNames$Plan;->root:Ljava/lang/String;""")
