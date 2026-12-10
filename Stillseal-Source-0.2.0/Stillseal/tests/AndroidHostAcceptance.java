package org.stillseal.app;

import java.io.FileDescriptor;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.lang.reflect.Field;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import org.json.JSONArray;
import org.json.JSONObject;

/** Exercises the Android crypto and record classes on the JVM with disposable fixtures. */
public final class AndroidHostAcceptance {
  private static final String PASSWORD = "fixture-only transfer vault";
  private static final String ANDROID_PASSWORD = "fixture-only transferred vault";

  private static int fd(RandomAccessFile file) throws Exception {
    Field field = FileDescriptor.class.getDeclaredField("fd");
    field.setAccessible(true);
    return field.getInt(file.getFD());
  }

  private static void need(boolean value) {
    if (!value) throw new AssertionError("Fixture check failed.");
  }

  private static void recordChecks(Path here) throws Exception {
    JSONObject envelope = VaultEnvelope.unpack(Files.readAllBytes(here.resolve("desktop.ssvault")));
    byte[] master = VaultEnvelope.passwordMaster(envelope, PASSWORD);
    JSONObject state;
    try {
      state = VaultEnvelope.readState(envelope, master);
    } finally {
      VaultEnvelope.erase(master);
    }
    PasswordRecords.validateState(state);
    JSONObject listing = (JSONObject) PasswordRecords.operate(state, "listPasswords", new JSONObject());
    JSONObject summary = listing.getJSONArray("entries").getJSONObject(0);
    need(!summary.has("password") && !summary.has("notes"));
    String id = summary.getString("id");
    JSONObject old = (JSONObject) PasswordRecords.operate(state, "getPassword", new JSONObject().put("id", id));
    need(old.getString("password").equals("initial 🧪 fixture"));
    String group = old.getString("categoryId");
    PasswordRecords.operate(state, "savePasswordCategory", new JSONObject().put("id", group).put("name", "Mobile 🧪"));
    old.put("notes", "Modified on Android 🗝");
    old.put("fields", new JSONArray().put(new JSONObject().put("label", "Number").put("value", "  test  ")));
    PasswordRecords.operate(state, "savePassword", new JSONObject().put("entry", old));
    master = VaultEnvelope.random(32);
    try {
      Files.write(here.resolve("android.ssvault"),
          VaultEnvelope.pack(VaultEnvelope.newHeader(ANDROID_PASSWORD, master), state, master));
    } finally {
      VaultEnvelope.erase(master);
    }

    JSONObject ids = state.getJSONObject("identities");
    String recipient = Files.readString(here.resolve("recipient.id"), StandardCharsets.US_ASCII);
    String signer = Files.readString(here.resolve("signer.id"), StandardCharsets.US_ASCII);
    byte[][] privateKeys = DecryptionKeys.select(ids, recipient);
    byte[][] senderPublic = {ids.getJSONObject(signer).getString("public").getBytes(StandardCharsets.US_ASCII)};
    byte[] signerPrivate = ids.getJSONObject(signer).getString("private").getBytes(StandardCharsets.US_ASCII);
    need(privateKeys.length == 1);
    try (var in = new RandomAccessFile(here.resolve("desktop.mla").toFile(), "r");
         var out = new RandomAccessFile(here.resolve("inner-from-desktop").toFile(), "rw")) {
      need(NativeEngine.decrypt(fd(in), fd(out), privateKeys, senderPublic, null) == 0);
    }
    try (var in = new RandomAccessFile(here.resolve("desktop.mla").toFile(), "r");
         var out = new RandomAccessFile(here.resolve("wrong-key").toFile(), "rw")) {
      try {
        NativeEngine.decrypt(fd(in), fd(out), DecryptionKeys.select(ids, signer), senderPublic, null);
        throw new AssertionError("Unexpected decryption with another identity.");
      } catch (Exception expected) {
        need(out.length() == 0);
      }
    }
    try (var in = new RandomAccessFile(here.resolve("inner-from-desktop").toFile(), "r");
         var out = new RandomAccessFile(here.resolve("android.mla").toFile(), "rw")) {
      byte[][] recipientPublic = {ids.getJSONObject(recipient).getString("public").getBytes(StandardCharsets.US_ASCII)};
      NativeEngine.encrypt(fd(in), in.length(), fd(out), recipientPublic, signerPrivate, null);
    }
  }

  private static void pathChecks() throws Exception {
    Payload p = new Payload();
    p.root = "資料";
    p.rows = new ArrayList<>();
    for (String path : new String[] {"Case.txt", "case.txt", "reserved:sample.pdf", "restored-3.pdf", "trail. "}) {
      Payload.Row row = new Payload.Row();
      row.path = path;
      p.rows.add(row);
    }
    PayloadNames.chooseVersion(p);
    need(p.version == 2);
    PayloadNames.Plan plan = new PayloadNames.Plan(p);
    need(plan.root.equals("資料") && plan.renamed == 3);
    need(plan.child("Case.txt").equals("Case.txt"));
    need(plan.child("case.txt").equals("restored-2.txt"));
    need(plan.child("reserved:sample.pdf").equals("restored-3-1.pdf"));
    try {
      PayloadNames.archiveName("../outside");
      throw new AssertionError("Traversal accepted.");
    } catch (IOException expected) {
      // No provider output attempted.
    }
  }

  public static void main(String[] args) throws Exception {
    recordChecks(Path.of(args[0]));
    pathChecks();
    System.out.println("Android host tested password recovery, decryption selection, and extended names.");
  }
}
