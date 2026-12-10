package org.stillseal.app;

import java.io.IOException;
import java.util.Set;
import org.json.JSONObject;

/** Revoke or delete vault identities. Same keys as stillseal.vault. */
final class IdentityRecords {
  private static final Set<String> OPS = Set.of("revokeKey", "deleteIdentity");

  private IdentityRecords() {}

  static boolean handles(String op) {
    return OPS.contains(op);
  }

  static Object operate(JSONObject state, String op, JSONObject data) throws Exception {
    if (state == null || data == null) throw unavailable();
    Object raw = data.opt("id");
    if (!(raw instanceof String) || ((String) raw).isEmpty()) throw unavailable();
    String id = (String) raw;
    JSONObject identities = state.optJSONObject("identities");
    if (identities == null) throw unavailable();
    JSONObject row = identities.optJSONObject(id);
    if (row == null) throw unavailable();
    if ("revokeKey".equals(op)) {
      if (!row.optBoolean("active", true))
        throw new IOException("This key is already revoked.");
      row.put("active", false);
      return Boolean.TRUE;
    }
    if ("deleteIdentity".equals(op)) {
      identities.remove(id);
      return Boolean.TRUE;
    }
    throw unavailable();
  }

  private static IOException unavailable() {
    return new IOException("The selected key is unavailable.");
  }
}
