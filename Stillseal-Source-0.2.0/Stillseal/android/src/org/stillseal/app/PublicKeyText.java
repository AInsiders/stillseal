package org.stillseal.app;

import java.nio.charset.StandardCharsets;
import java.util.Set;
import org.json.JSONObject;

/** Copy and paste a public key as text. Same checks as stillseal.service. */
final class PublicKeyText {
  private static final Set<String> OPS = Set.of("publicText", "importPublicText");
  private static final int MAX_TEXT = 20000;
  private static final int MAX_KEY = 16384;

  private PublicKeyText() {}

  static boolean handles(String op) {
    return OPS.contains(op);
  }

  static Object operate(Vault vault, String op, JSONObject data) throws Exception {
    if (vault == null || data == null) throw paste();
    if ("publicText".equals(op)) {
      Object raw = data.opt("id");
      if (!(raw instanceof String) || ((String) raw).isEmpty())
        throw new java.io.IOException("The selected key is unavailable.");
      byte[] key = vault.publicKey((String) raw);
      if (!ascii(key)) throw paste();
      return new JSONObject().put("text", new String(key, StandardCharsets.US_ASCII));
    }
    if ("importPublicText".equals(op)) {
      Object name = data.opt("name");
      Object text = data.opt("text");
      if (!(name instanceof String) || !(text instanceof String) || ((String) text).length() > MAX_TEXT)
        throw paste();
      String trimmed = ((String) text).trim();
      if (trimmed.startsWith("\uFEFF")) trimmed = trimmed.substring(1).trim();
      if (!ascii(trimmed)) throw paste();
      byte[] key = trimmed.getBytes(StandardCharsets.US_ASCII);
      if (key.length == 0 || key.length > MAX_KEY) throw paste();
      return vault.addContact((String) name, key);
    }
    throw paste();
  }

  private static boolean ascii(byte[] value) {
    if (value == null || value.length == 0 || value.length > MAX_KEY) return false;
    for (byte item : value) {
      if (item < 0) return false;
    }
    return true;
  }

  private static boolean ascii(String value) {
    for (int i = 0; i < value.length(); i++) {
      if (value.charAt(i) > 127) return false;
    }
    return true;
  }

  private static java.io.IOException paste() {
    return new java.io.IOException("Paste a StillSeal public key.");
  }
}
