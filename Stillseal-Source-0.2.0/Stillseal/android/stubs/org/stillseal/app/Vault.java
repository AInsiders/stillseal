package org.stillseal.app;

import org.json.JSONObject;

/** Compiler view of Vault. Excluded from the rebuilt DEX. */
final class Vault {
  synchronized byte[][] selectedPrivateKeys(Object privateKeyId) { return new byte[0][]; }
  synchronized JSONObject status() { return new JSONObject(); }
  synchronized byte[][] verificationKeys() { return new byte[0][]; }
  synchronized byte[] publicKey(String id) { return new byte[0]; }
  synchronized String addContact(String name, byte[] key) { return ""; }
}
