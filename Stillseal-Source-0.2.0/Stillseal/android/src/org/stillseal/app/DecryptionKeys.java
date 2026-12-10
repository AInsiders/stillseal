package org.stillseal.app;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Iterator;
import java.util.regex.Pattern;
import org.json.JSONObject;

/** Selects recipient keys from the unlocked vault's authenticated identity map. */
final class DecryptionKeys {
  private static final Pattern FINGERPRINT = Pattern.compile("[0-9A-F]{64}");

  private DecryptionKeys() {}

  static byte[][] select(JSONObject identities, Object privateKeyId) throws Exception {
    if (privateKeyId == null || privateKeyId == JSONObject.NULL) {
      byte[][] keys = new byte[identities.length()][];
      int index = 0;
      for (Iterator<?> ids = identities.keys(); ids.hasNext(); ) {
        keys[index++] = privateKey(identities.getJSONObject((String) ids.next()));
      }
      return keys;
    }
    if (!(privateKeyId instanceof String)
        || !FINGERPRINT.matcher((String) privateKeyId).matches()) {
      throw new IOException("Choose a valid private key or use automatic matching.");
    }
    JSONObject identity = identities.optJSONObject((String) privateKeyId);
    if (identity == null) {
      throw new IOException("The selected private key is unavailable. Choose another key.");
    }
    return new byte[][] {privateKey(identity)};
  }

  private static byte[] privateKey(JSONObject identity) throws Exception {
    Object value = identity.get("private");
    if (!(value instanceof String)
        || !StandardCharsets.US_ASCII.newEncoder().canEncode((String) value)) {
      throw new IOException("Invalid private key data.");
    }
    return ((String) value).getBytes(StandardCharsets.US_ASCII);
  }
}
