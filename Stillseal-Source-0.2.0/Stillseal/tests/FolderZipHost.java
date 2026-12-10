package org.stillseal.app;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/** Host checks for Android folder-zip path safety. Uses disposable temp files only. */
public final class FolderZipHost {
  public static void main(String[] args) throws Exception {
    if (args.length != 1) throw new IllegalArgumentException("work directory required");
    Path work = Path.of(args[0]).toAbsolutePath().normalize();
    String text = work.toString().replace('/', '\\').toLowerCase();
    if (text.contains("\\onedrive\\")) throw new IllegalStateException("refusing OneDrive path");
    Path root = work.resolve("out");
    Files.createDirectories(root);

    String[] unsafe = {
        "../escape.txt", "foo/../../etc/passwd", "/etc/passwd", "C:/Windows/notepad.exe",
        "//server/share/secret", "foo\\..\\bar", "foo//bar", "./hidden", "foo/../x", "..", "/",
        "foo/./bar"
    };
    for (String name : unsafe) {
      try {
        ZipSafety.parts(name);
        throw new AssertionError("accepted unsafe name: " + name);
      } catch (IOException ignored) {
      }
    }
    String[] docs = ZipSafety.parts("Docs/readme.txt");
    if (docs.length != 2 || !docs[0].equals("Docs") || !docs[1].equals("readme.txt"))
      throw new AssertionError("relative file");
    if (!ZipSafety.directoryName("empty/") || ZipSafety.directoryName("file.txt"))
      throw new AssertionError("directory marker");

    Path zip = work.resolve("evil.zip");
    try (ZipOutputStream zos = new ZipOutputStream(new FileOutputStream(zip.toFile()))) {
      zos.putNextEntry(new ZipEntry("../escape.txt"));
      zos.write("nope".getBytes());
      zos.closeEntry();
      zos.putNextEntry(new ZipEntry("ok.txt"));
      zos.write("data".getBytes());
      zos.closeEntry();
    }
    List<ZipSafety.Spec> expected = new ArrayList<>();
    expected.add(new ZipSafety.Spec("ok.txt", false, 4));
    FileSink sink = new FileSink(root);
    try {
      ZipSafety.extract(zip.toFile(), expected, sink, null, null);
      throw new AssertionError("zip-slip extract");
    } catch (IOException ignored) {
    }
    if (Files.exists(work.resolve("escape.txt")) || Files.exists(root.resolve("escape.txt")))
      throw new AssertionError("escaped");
    File[] leftover = root.toFile().listFiles();
    if (leftover != null && leftover.length > 0) throw new AssertionError("partial extract");

    Path good = work.resolve("good.zip");
    try (ZipOutputStream zos = new ZipOutputStream(new FileOutputStream(good.toFile()))) {
      zos.putNextEntry(new ZipEntry("empty/"));
      zos.closeEntry();
      zos.putNextEntry(new ZipEntry("notes.txt"));
      zos.write("hi".getBytes());
      zos.closeEntry();
    }
    Path dest = work.resolve("restored");
    Files.createDirectories(dest);
    List<ZipSafety.Spec> rows = new ArrayList<>();
    rows.add(new ZipSafety.Spec("empty", true, 0));
    rows.add(new ZipSafety.Spec("notes.txt", false, 2));
    ZipSafety.extract(good.toFile(), rows, new FileSink(dest), null, null);
    if (!Files.isDirectory(dest.resolve("empty"))) throw new AssertionError("empty dir");
    if (!"hi".equals(Files.readString(dest.resolve("notes.txt")))) throw new AssertionError("file");

    Path nested = work.resolve("nested.zip");
    try (ZipOutputStream zos = new ZipOutputStream(new FileOutputStream(nested.toFile()))) {
      zos.putNextEntry(new ZipEntry("docs/"));
      zos.closeEntry();
      zos.putNextEntry(new ZipEntry("docs/deep/"));
      zos.closeEntry();
      zos.putNextEntry(new ZipEntry("docs/deep/leaf.bin"));
      zos.write("xy".getBytes());
      zos.closeEntry();
    }
    Path nestedOut = work.resolve("nested-out");
    Files.createDirectories(nestedOut);
    List<ZipSafety.Spec> nestedRows = new ArrayList<>();
    nestedRows.add(new ZipSafety.Spec("docs/deep", true, 0));
    nestedRows.add(new ZipSafety.Spec("docs/deep/leaf.bin", false, 2));
    ZipSafety.extract(nested.toFile(), nestedRows, new FileSink(nestedOut), null, null);
    if (!"xy".equals(Files.readString(nestedOut.resolve("docs/deep/leaf.bin"))))
      throw new AssertionError("nested file");
  }

  private static final class FileSink implements ZipSafety.Sink {
    private final Path root;

    FileSink(Path root) { this.root = root; }

    public void directory(String path) throws IOException {
      Files.createDirectories(root.resolve(path));
    }

    public OutputStream file(String path, long size) throws IOException {
      Path target = root.resolve(path);
      Files.createDirectories(target.getParent() == null ? root : target.getParent());
      return Files.newOutputStream(target);
    }
  }
}
