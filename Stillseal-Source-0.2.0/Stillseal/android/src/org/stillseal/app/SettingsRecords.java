package org.stillseal.app;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.security.MessageDigest;
import java.util.Set;
import org.json.JSONObject;

/** UI accent stored in the authenticated vault payload. Same keys as stillseal.vault. */
final class SettingsRecords {
  static final String MEMBER = "settings";
  static final String ACCENT = "accent";
  static final String DEFAULT_ACCENT = "blue";
  static final String WIPE_PHRASE = "WIPE ME";
  static final Set<String> ACCENTS = Set.of(
      "blue", "green", "red", "purple", "pink", "orange", "yellow");
  private static final Set<String> OPS = Set.of("setAccent", "wipeVault", "revokeKey", "deleteIdentity");
  private static JSONObject pending;

  private SettingsRecords() {}

  static boolean handles(String op) { return OPS.contains(op); }

  static boolean writes(String op) {
    return "setAccent".equals(op) || IdentityRecords.handles(op);
  }

  private static IOException bad() {
    return new IOException("Invalid vault settings.");
  }

  static void validate(JSONObject state) throws Exception {
    if (!state.has(MEMBER)) return;
    JSONObject row = state.optJSONObject(MEMBER);
    if (row == null || row.length() != 1) throw bad();
    Object accent = row.opt(ACCENT);
    if (!(accent instanceof String) || !ACCENTS.contains(accent)) throw bad();
  }

  /** Drop leftover password-manager payload and keep identities, contacts, and settings. */
  static void validateState(JSONObject state) throws Exception {
    if (state.optJSONObject("identities") == null || state.optJSONObject("contacts") == null)
      throw bad();
    state.remove("passwordManager");
    int expected = 2;
    if (state.has(MEMBER)) expected++;
    if (state.length() != expected) throw bad();
    validate(state);
  }

  static String accentOf(JSONObject state) {
    if (state == null) return DEFAULT_ACCENT;
    JSONObject row = state.optJSONObject(MEMBER);
    if (row == null) return DEFAULT_ACCENT;
    Object accent = row.opt(ACCENT);
    return accent instanceof String && ACCENTS.contains(accent) ? (String) accent : DEFAULT_ACCENT;
  }

  static void attachStatus(JSONObject status, JSONObject state) throws Exception {
    status.put(ACCENT, accentOf(state));
  }

  static void copySettings(JSONObject dest, JSONObject source) throws Exception {
    if (source == null || !source.has(MEMBER)) return;
    JSONObject row = source.optJSONObject(MEMBER);
    if (row != null) dest.put(MEMBER, new JSONObject(row.toString()));
  }

  static synchronized void capture(JSONObject backup) {
    pending = null;
    if (backup == null) return;
    JSONObject row = backup.optJSONObject(MEMBER);
    if (row == null) return;
    try {
      pending = new JSONObject(row.toString());
    } catch (Exception ignored) {
      pending = null;
    }
  }

  static synchronized void applyCaptured(JSONObject dest) throws Exception {
    if (pending != null) dest.put(MEMBER, pending);
    pending = null;
  }

  static void requireWipe(String confirm) throws IOException {
    if (!WIPE_PHRASE.equals(confirm))
      throw new IOException("Type WIPE ME to wipe this vault.");
  }

  static byte[] digestVaultFile(File file) throws IOException {
    if (file == null || !file.isFile()) throw new IOException("Unlock your vault first.");
    MessageDigest sha;
    try {
      sha = MessageDigest.getInstance("SHA-256");
    } catch (Exception error) {
      throw new IOException("StillSeal could not read the local vault file.");
    }
    try (FileInputStream in = new FileInputStream(file)) {
      byte[] buf = new byte[8192];
      int n;
      while ((n = in.read(buf)) > 0) sha.update(buf, 0, n);
    }
    return sha.digest();
  }

  static void removeVaultFile(File file, byte[] expected) throws IOException {
    if (file == null || !file.exists()) return;
    if (expected == null) throw new IOException("Unlock your vault first.");
    byte[] current = digestVaultFile(file);
    if (!MessageDigest.isEqual(expected, current)) {
      throw new IOException("The vault changed in another session. Unlock it again.");
    }
    if (!file.delete() && file.exists()) {
      throw new IOException("StillSeal could not remove the local vault file.");
    }
  }

  static Object operate(JSONObject state, String op, JSONObject data) throws Exception {
    if (IdentityRecords.handles(op)) return IdentityRecords.operate(state, op, data);
    if (!"setAccent".equals(op)) throw bad();
    Object accent = data != null ? data.opt(ACCENT) : null;
    if (!(accent instanceof String) || !ACCENTS.contains(accent))
      throw new IOException("Choose a supported accent color.");
    state.put(MEMBER, new JSONObject().put(ACCENT, accent));
    return Boolean.TRUE;
  }
}
