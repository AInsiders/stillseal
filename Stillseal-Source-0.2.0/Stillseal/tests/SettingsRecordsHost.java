package org.stillseal.app;

import java.nio.file.Files;
import java.nio.file.Path;
import org.json.JSONObject;

/** Exercises SettingsRecords with disposable in-memory vault payloads. */
public final class SettingsRecordsHost {
  private static void need(boolean value, String detail) {
    if (!value) throw new AssertionError(detail);
  }

  public static void main(String[] args) throws Exception {
    JSONObject empty = new JSONObject().put("identities", new JSONObject()).put("contacts", new JSONObject());
    SettingsRecords.validateState(empty);
    need(SettingsRecords.accentOf(empty).equals("blue"), "missing theme is blue");

    JSONObject leftover = new JSONObject(empty.toString()).put("passwordManager", "{}");
    SettingsRecords.validateState(leftover);
    need(!leftover.has("passwordManager"), "password manager leftover dropped");

    JSONObject themed = new JSONObject(empty.toString())
        .put("settings", new JSONObject().put("accent", "green"));
    SettingsRecords.validateState(themed);
    need(SettingsRecords.accentOf(themed).equals("green"), "green persists");

    JSONObject status = new JSONObject();
    SettingsRecords.attachStatus(status, themed);
    need(status.getString("accent").equals("green"), "status accent");

    JSONObject dest = new JSONObject(empty.toString());
    SettingsRecords.copySettings(dest, themed);
    SettingsRecords.validateState(dest);
    need(SettingsRecords.accentOf(dest).equals("green"), "copied into backup payload");

    SettingsRecords.capture(themed);
    JSONObject merged = new JSONObject(empty.toString());
    SettingsRecords.applyCaptured(merged);
    need(SettingsRecords.accentOf(merged).equals("green"), "identity backup restore");

    JSONObject data = new JSONObject().put("accent", "purple");
    SettingsRecords.operate(empty, "setAccent", data);
    SettingsRecords.validateState(empty);
    need(SettingsRecords.accentOf(empty).equals("purple"), "setAccent");

    try {
      SettingsRecords.requireWipe("wipe me");
      throw new AssertionError("lowercase wipe accepted");
    } catch (Exception expected) {
      need(expected.getMessage().contains("WIPE ME"), "wipe phrase message");
    }
    SettingsRecords.requireWipe("WIPE ME");

    Path vaultFile = Files.createTempFile("stillseal-wipe-", ".ssv");
    Files.write(vaultFile, "vault-bytes".getBytes());
    byte[] expected = SettingsRecords.digestVaultFile(vaultFile.toFile());
    Files.write(vaultFile, "other-bytes".getBytes());
    try {
      SettingsRecords.removeVaultFile(vaultFile.toFile(), expected);
      throw new AssertionError("mismatched vault wiped");
    } catch (Exception mismatch) {
      need(mismatch.getMessage().contains("changed"), mismatch.getMessage());
    }
    need(Files.exists(vaultFile), "mismatched vault file kept");
    Files.write(vaultFile, "vault-bytes".getBytes());
    SettingsRecords.removeVaultFile(vaultFile.toFile(), expected);
    need(!Files.exists(vaultFile), "matching vault file removed");

    JSONObject vault = new JSONObject()
        .put("identities", new JSONObject().put(
            "AABBCCDDEEFF00112233445566778899AABBCCDDEEFF00112233445566778899",
            new JSONObject().put("name", "Mine").put("active", true)
                .put("public", "pub").put("private", "priv").put("created", "t")))
        .put("contacts", new JSONObject());
    JSONObject keyData = new JSONObject()
        .put("id", "AABBCCDDEEFF00112233445566778899AABBCCDDEEFF00112233445566778899");
    SettingsRecords.operate(vault, "revokeKey", keyData);
    need(!vault.getJSONObject("identities")
            .getJSONObject(keyData.getString("id")).getBoolean("active"),
        "identity revoked");
    SettingsRecords.operate(vault, "deleteIdentity", keyData);
    need(vault.getJSONObject("identities").length() == 0, "identity deleted");

    System.out.println("SettingsRecords host checks passed.");
  }
}
