package org.stillseal.app;

import android.content.Context;
import android.content.ContextWrapper;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/** Run with app_process and the rebuilt APK on the classpath, passing a disposable cache path. */
public final class AndroidFolderPayloadHost {
  private enum Packing { ZIP, UNMARKED_ZIP, LEGACY }

  public static void main(String[] args) throws Exception {
    File cache = new File(args[0]);
    Context context = new ContextWrapper(null) {
      @Override public File getCacheDir() { return cache; }
    };
    roundTrip(context, false, Packing.ZIP);
    roundTrip(context, false, Packing.UNMARKED_ZIP);
    roundTrip(context, true, Packing.ZIP);
    roundTrip(context, false, Packing.LEGACY);
  }

  private static void roundTrip(Context context, boolean empty, Packing packing) throws Exception {
    byte[] large = new byte[1024 * 1024];
    Arrays.fill(large, (byte) 'a');
    ByteArrayOutputStream zip = new ByteArrayOutputStream();
    try (ZipOutputStream out = new ZipOutputStream(zip)) {
      if (!empty) {
        for (String path : new String[] {"notes", "docs/", "docs/empty/", "docs/content"}) {
          out.putNextEntry(new ZipEntry(path));
          if (path.equals("docs/content")) out.write(large);
          out.closeEntry();
        }
      }
    }
    String rows = empty ? "[]" : "[[\"notes\",\"f\",0],[\"docs\",\"d\",0],"
        + "[\"docs/empty\",\"d\",0],[\"docs/content\",\"f\"," + large.length + "]]";
    byte[] manifest = ("{\"version\":1,\"kind\":\"folder\",\"name\":\"Root\","
        + (packing == Packing.ZIP ? "\"pack\":\"zip\"," : "") + "\"signedBy\":null,\"entries\":" + rows + "}")
        .getBytes(StandardCharsets.UTF_8);
    ByteArrayOutputStream wire = new ByteArrayOutputStream();
    record(wire, "stillseal.json", manifest);
    if (packing == Packing.LEGACY) {
      record(wire, "items/0", new byte[0]);
      record(wire, "items/3", large);
    } else {
      record(wire, "stillseal.folder.zip", zip.toByteArray());
      if (!empty && wire.size() >= large.length) throw new AssertionError("Fixture must compress");
    }
    wire.write(new byte[1024]);

    Path dest = Files.createTempDirectory(context.getCacheDir().toPath(), "restore-");
    Payload.Receiver sink = new Payload.Receiver() {
      public void start(Payload p) {
        if (!p.root.equals("Root")) throw new AssertionError("Different root");
      }
      public void directory(Payload.Row row) {
        if (!dest.resolve(row.path).toFile().mkdir()) throw new AssertionError(row.path);
      }
      public OutputStream file(Payload.Row row) {
        try {
          return Files.newOutputStream(dest.resolve(row.path));
        } catch (Exception e) {
          throw new AssertionError(row.path, e);
        }
      }
    };
    Payload p = Payload.read(new ByteArrayInputStream(wire.toByteArray()), wire.size(), sink,
        new AtomicBoolean(), context);
    if (empty) {
      if (!p.rows.isEmpty() || dest.toFile().list().length != 0) throw new AssertionError("Empty root");
    } else if (!Arrays.equals(large, Files.readAllBytes(dest.resolve("docs/content")))
        || !Files.isDirectory(dest.resolve("docs/empty")) || Files.size(dest.resolve("notes")) != 0) {
      throw new AssertionError("Different folder contents");
    }
    String[] leftovers = new File(context.getCacheDir(), "stillseal-archives").list();
    if (leftovers != null && leftovers.length != 0) throw new AssertionError("Private staging");
  }

  private static void record(ByteArrayOutputStream wire, String name, byte[] data) throws Exception {
    wire.write(Payload.header(name, data.length));
    wire.write(data);
    wire.write(Payload.ZERO, 0, Payload.padding(data.length));
  }
}
