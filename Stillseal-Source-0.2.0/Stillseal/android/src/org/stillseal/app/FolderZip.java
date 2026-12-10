package org.stillseal.app;

import android.content.Context;
import android.os.ParcelFileDescriptor;
import java.io.DataInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.zip.Deflater;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;
/** Zip-then-USTAR folder packing matching desktop stillseal.folder.zip. */
final class FolderZip {
  static final String RECORD = "stillseal.folder.zip";
  static final long PART = 0x40000000L;
  static final long MAX = 0x10000000000L;

  private FolderZip() {}

  static void prepare(Context context, Payload payload, AtomicBoolean cancel) throws IOException {
    if (payload == null || !"folder".equals(payload.kind)) return;
    payload.packed = true;
    File cache = context != null ? context.getCacheDir() : null;
    cleanupAbandoned(cache);
    File zip = File.createTempFile("stillseal-folder-", ".zip", privateStaging(cache));
    zip.deleteOnExit();
    payload.zip = zip;
    try {
      pack(context, payload, zip, cancel);
      payload.zipSize = zip.length();
      if (payload.zipSize > MAX) throw new IOException("The archive exceeds 1 TiB.");
    } catch (Exception error) {
      cleanup(payload);
      if (error instanceof IOException) throw (IOException) error;
      throw new IOException(error);
    }
  }

  static long wireSize(Payload payload, byte[] manifest) {
    long zip = payload.zipSize;
    long n = manifest.length + 512L + Payload.padding(manifest.length) + 1024L;
    long remaining = zip;
    while (remaining > 0) {
      long chunk = Math.min(PART, remaining);
      n += 512L + chunk + Payload.padding(chunk);
      remaining -= chunk;
    }
    return n;
  }

  static void write(Payload payload, byte[] manifest, OutputStream out, AtomicBoolean cancel)
      throws IOException {
    File zip = payload.zip;
    if (zip == null || !zip.isFile()) throw new IOException("The folder zip could not be created.");
    try {
      out.write(Payload.header("stillseal.json", manifest.length));
      out.write(manifest);
      out.write(Payload.ZERO, 0, Payload.padding(manifest.length));
      long remaining = payload.zipSize;
      long done = manifest.length;
      long goal = Math.max(1L, payload.zipSize + manifest.length);
      report((int) Math.min(99, done * 100 / goal), "Encrypting…");
      try (InputStream in = new FileInputStream(zip)) {
        int part = 0;
        while (remaining > 0) {
          FilesAPI.check(cancel);
          long chunk = Math.min(PART, remaining);
          out.write(Payload.header(recordName(part), chunk));
          FilesAPI.copy(in, out, chunk, cancel);
          out.write(Payload.ZERO, 0, Payload.padding(chunk));
          remaining -= chunk;
          done += chunk;
          part++;
          report((int) Math.min(99, done * 100 / goal), "Encrypting…");
        }
        if (in.read() != -1) throw new IOException("A selected file changed during encryption.");
      }
      out.write(Payload.ZERO);
      out.write(Payload.ZERO);
    } finally {
      cleanup(payload);
    }
  }

  static void read(DataInputStream in, Payload payload, Payload.Receiver receiver,
      AtomicBoolean cancel) throws IOException {
    File staging = privateStaging(null);
    cleanupAbandoned(staging);
    File zip = File.createTempFile("stillseal-folder-", ".zip", staging);
    zip.deleteOnExit();
    try {
      restore(in, zip, cancel);
      ArrayList<ZipSafety.Spec> specs = new ArrayList<>();
      for (Payload.Row row : payload.rows) specs.add(new ZipSafety.Spec(row.path, row.dir, row.n));
      ZipSafety.extract(zip, specs, new ReceiverSink(payload, receiver), cancel, FolderZip::note);
      if (in.read() != -1) throw Payload.invalid();
    } catch (Exception error) {
      //noinspection ResultOfMethodCallIgnored
      zip.delete();
      if (error instanceof IOException) throw (IOException) error;
      throw new IOException(error);
    } finally {
      //noinspection ResultOfMethodCallIgnored
      zip.delete();
    }
  }

  static void cleanup(Payload payload) {
    if (payload == null) return;
    File zip = payload.zip;
    payload.zip = null;
    if (zip != null) {
      //noinspection ResultOfMethodCallIgnored
      zip.delete();
    }
  }

  static File privateStaging(File preferred) throws IOException {
    File base = preferred != null && preferred.isDirectory() ? preferred
        : new File(System.getProperty("java.io.tmpdir", "."));
    File dir = new File(base, "stillseal-rebuilt-stage");
    if (!dir.isDirectory() && !dir.mkdirs() && !dir.isDirectory()) {
      throw new IOException("StillSeal could not create a private folder zip.");
    }
    return dir;
  }

  static void cleanupAbandoned(File directory) {
    if (directory == null || !directory.isDirectory()) return;
    File[] files = directory.listFiles();
    if (files == null) return;
    for (File file : files) {
      String name = file.getName();
      if (file.isFile() && name.startsWith("stillseal-folder-") && name.endsWith(".zip")) {
        //noinspection ResultOfMethodCallIgnored
        file.delete();
      } else if (file.isDirectory() && "stillseal-rebuilt-stage".equals(name)) {
        cleanupAbandoned(file);
        //noinspection ResultOfMethodCallIgnored
        file.delete();
      }
    }
  }

  static String recordName(int part) {
    return part == 0 ? RECORD : RECORD + "." + part;
  }

  private static void pack(Context context, Payload payload, File zip, AtomicBoolean cancel)
      throws IOException {
    long goal = 0;
    for (Payload.Row row : payload.rows) if (!row.dir) goal += row.n;
    if (goal <= 0) goal = 1;
    long done = 0;
    report(0, "Zipping folder…");
    try (ZipOutputStream zos = new ZipOutputStream(new FileOutputStream(zip))) {
      zos.setLevel(Deflater.DEFAULT_COMPRESSION);
      for (Payload.Row row : payload.rows) {
        FilesAPI.check(cancel);
        if (row.dir) {
          zos.putNextEntry(new ZipEntry(row.path + "/"));
          zos.closeEntry();
          continue;
        }
        ZipEntry entry = new ZipEntry(row.path);
        entry.setMethod(ZipEntry.DEFLATED);
        zos.putNextEntry(entry);
        if (row.source == null || row.source.uri == null)
          throw new IOException("A selected file changed during encryption.");
        try (InputStream in = new ParcelFileDescriptor.AutoCloseInputStream(
            FilesAPI.open(context, row.source.uri, "r"))) {
          FilesAPI.copy(in, zos, row.n, cancel);
          if (in.read() != -1) throw new IOException("A selected file changed during encryption.");
        }
        zos.closeEntry();
        FilesAPI.Doc now = FilesAPI.inspect(context, row.source.uri);
        if (now.size >= 0 && now.size != row.n)
          throw new IOException("A selected file changed during encryption.");
        if (now.modified != row.source.modified)
          throw new IOException("A selected file changed during encryption.");
        done += row.n;
        report((int) Math.min(99, done * 100 / goal), "Zipping folder…");
      }
      zos.finish();
    }
  }

  private static void restore(DataInputStream in, File zip, AtomicBoolean cancel) throws IOException {
    long total = 0;
    int part = 0;
    try (OutputStream out = new FileOutputStream(zip)) {
      while (true) {
        FilesAPI.check(cancel);
        byte[] head = Payload.bytes(in, 512);
        if (zero(head)) {
          Payload.expect(in, Payload.ZERO, 512);
          if (part == 0) throw Payload.invalid();
          return;
        }
        long size = octal(head);
        if (size < 0 || size > PART) throw Payload.invalid();
        byte[] expected = Payload.header(recordName(part), size);
        if (!Arrays.equals(head, expected)) throw Payload.invalid();
        if (total + size > MAX) throw new IOException("The restored content exceeds the allowed size.");
        FilesAPI.copy(in, out, size, cancel);
        Payload.expect(in, Payload.ZERO, Payload.padding(size));
        total += size;
        part++;
      }
    }
  }

  private static long octal(byte[] head) throws IOException {
    if (head.length < 135) throw Payload.invalid();
    long value = 0;
    for (int i = 124; i < 135; i++) {
      int digit = head[i] - '0';
      if (digit < 0 || digit > 7) throw Payload.invalid();
      value = (value << 3) + digit;
    }
    return value;
  }

  private static boolean zero(byte[] head) {
    for (byte b : head) if (b != 0) return false;
    return true;
  }

  private static void report(int percent, String message) {
    JobKeepAlive.progress(JobKeepAlive.bridge(), JobKeepAlive.job(), percent, message);
  }

  private static void note(int done, int total, String message) {
    int percent = total <= 0 ? -1 : Math.min(99, done * 100 / total);
    report(percent, message);
  }

  private static final class ReceiverSink implements ZipSafety.Sink {
    private final Payload payload;
    private final Payload.Receiver receiver;

    ReceiverSink(Payload payload, Payload.Receiver receiver) {
      this.payload = payload;
      this.receiver = receiver;
    }

    public void directory(String path) throws IOException {
      receiver.directory(row(path));
    }

    public OutputStream file(String path, long size) throws IOException {
      return receiver.file(row(path));
    }

    private Payload.Row row(String path) throws IOException {
      for (Payload.Row row : payload.rows) {
        if (path.equals(row.path)) return row;
      }
      throw new IOException("The folder zip does not match the archive manifest.");
    }
  }
}
