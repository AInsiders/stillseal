package org.stillseal.app;

import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.Enumeration;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.zip.ZipEntry;
import java.util.zip.ZipException;
import java.util.zip.ZipFile;

/** Zip-slip checks and manifest-matched extraction shared with host tests. */
final class ZipSafety {
  static final int CHUNK = 256 * 1024;

  static final class Spec {
    final String path;
    final boolean dir;
    final long size;

    Spec(String path, boolean dir, long size) {
      this.path = path;
      this.dir = dir;
      this.size = size;
    }
  }

  interface Sink {
    void directory(String path) throws IOException;
    OutputStream file(String path, long size) throws IOException;
  }

  interface Progress {
    void report(int done, int total, String message);
  }

  private ZipSafety() {}

  static String[] parts(String filename) throws IOException {
    if (filename == null || filename.indexOf('\0') >= 0 || filename.indexOf('\\') >= 0)
      throw unsafe();
    boolean dir = filename.endsWith("/");
    String body = dir ? filename.substring(0, filename.length() - 1) : filename;
    if (body.isEmpty() || body.startsWith("/") || body.contains("//")
        || body.matches("^[A-Za-z]:($|/).*$"))
      throw unsafe();
    String[] pieces = body.split("/", -1);
    if (pieces.length > 100) throw unsafe();
    for (String part : pieces) {
      if (part.isEmpty() || part.equals(".") || part.equals("..")) throw unsafe();
    }
    return pieces;
  }

  static boolean directoryName(String filename) {
    return filename != null && filename.endsWith("/");
  }

  static void extract(File zipFile, List<Spec> expected, Sink sink, AtomicBoolean cancel,
      Progress progress) throws IOException {
    ZipFile zip;
    try {
      zip = new ZipFile(zipFile);
    } catch (ZipException error) {
      throw new IOException("The folder zip is invalid.", error);
    }
    try {
        Map<String, ZipEntry> members = new HashMap<>();
      Enumeration<? extends ZipEntry> entries = zip.entries();
      while (entries.hasMoreElements()) {
        ZipEntry info = entries.nextElement();
        if (forbidden(info)) throw new IOException("The folder zip contains an unsupported entry.");
        String[] pieces = parts(info.getName());
        boolean dir = directoryName(info.getName()) || info.isDirectory();
        String path = String.join("/", pieces);
        if (dir && info.getSize() > 0) throw unsafe();
        ZipEntry prior = members.get(path);
        if (prior != null && !directoryName(prior.getName()) && !prior.isDirectory())
          throw unsafe();
        if (prior != null && dir) continue;
        members.put(path, info);
      }
      Set<String> expectedNames = new HashSet<>();
      Set<String> expectedFiles = new HashSet<>();
      Set<String> expectedDirs = new HashSet<>();
      for (Spec spec : expected) {
        if (!expectedNames.add(spec.path) || !members.containsKey(spec.path)) mismatch();
        if (spec.dir) expectedDirs.add(spec.path);
        else expectedFiles.add(spec.path);
      }
      for (Map.Entry<String, ZipEntry> item : members.entrySet()) {
        String path = item.getKey();
        boolean dir = directoryName(item.getValue().getName()) || item.getValue().isDirectory();
        if (!dir) {
          if (!expectedFiles.contains(path)) mismatch();
          continue;
        }
        if (expectedDirs.contains(path) || prefixOf(path, expectedNames)) continue;
        mismatch();
      }
      int total = Math.max(1, expected.size());
      int done = 0;
      note(progress, 0, total, "Unzipping folder…");
      for (Spec spec : expected) {
        check(cancel);
        ZipEntry info = members.get(spec.path);
        boolean dir = directoryName(info.getName()) || info.isDirectory();
        if (spec.dir != dir) mismatch();
        if (spec.dir) {
          sink.directory(spec.path);
        } else {
          long size = info.getSize();
          if (size >= 0 && size != spec.size) mismatch();
          OutputStream out = sink.file(spec.path, spec.size);
          try (InputStream in = zip.getInputStream(info)) {
            copy(in, out, spec.size, cancel);
            if (in.read() != -1)
              throw new IOException("The folder zip did not match its declared size.");
          } finally {
            if (out != null) out.close();
          }
        }
        done++;
        note(progress, done, total, "Unzipping folder…");
      }
    } finally {
      zip.close();
    }
  }

  static boolean forbidden(ZipEntry info) {
    int method = info.getMethod();
    boolean dir = directoryName(info.getName()) || info.isDirectory();
    if (dir) return false;
    return method != ZipEntry.STORED && method != ZipEntry.DEFLATED;
  }

  static boolean prefixOf(String path, Set<String> names) {
    for (String name : names) {
      if (name.equals(path) || name.startsWith(path + "/")) return true;
    }
    return false;
  }

  static void copy(InputStream in, OutputStream out, long length, AtomicBoolean cancel)
      throws IOException {
    long remaining = length;
    byte[] block = new byte[CHUNK];
    while (remaining > 0) {
      check(cancel);
      int n = in.read(block, 0, (int) Math.min(remaining, block.length));
      if (n <= 0) throw new IOException("The folder zip did not match its declared size.");
      out.write(block, 0, n);
      remaining -= n;
    }
  }

  static void check(AtomicBoolean cancel) throws IOException {
    if (cancel != null && cancel.get()) throw new IOException("Operation cancelled.");
  }

  private static void note(Progress progress, int done, int total, String message) {
    if (progress != null) progress.report(done, total, message);
  }

  private static IOException unsafe() {
    return new IOException("The folder zip contains an unsafe path.");
  }

  private static void mismatch() throws IOException {
    throw new IOException("The folder zip does not match the archive manifest.");
  }
}
