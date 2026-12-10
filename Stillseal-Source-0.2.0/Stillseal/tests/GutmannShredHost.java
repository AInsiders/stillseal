package org.stillseal.app;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

/** JVM host checks for the Android Gutmann overwrite helper. Disposable temps only. */
public final class GutmannShredHost {
  private static void need(boolean value, String detail) {
    if (!value) throw new AssertionError(detail);
  }

  public static void main(String[] args) throws Exception {
    Path root = Path.of(args[0]);
    byte[][] passes = GutmannShred.passes();
    need(passes.length == 35, "pass count");
    need(passes[0] == null && passes[3] == null && passes[31] == null && passes[34] == null, "random ends");
    byte[][] middle = Arrays.copyOfRange(passes, 4, 31);
    need(middle.length == 27, "fixed count");
    need(GutmannShred.GUTMANN_FIXED.length == 27, "pattern table");

    String confirm = GutmannShred.confirmText(root.resolve("a.bin").toString(), "sealed.mla", true);
    need(confirm.contains("irreversible"), confirm);
    need(confirm.toLowerCase().contains("flash"), confirm);

    Path source = root.resolve("disposable.bin");
    byte[] original = new byte[8192];
    for (int i = 0; i < original.length; i++) original[i] = (byte) (i * 13);
    Files.write(source, original);
    byte[] digest = GutmannShred.digestBytes(original);
    GutmannShred.FileId identity = new GutmannShred.FileId(source.toAbsolutePath().toString(), 0, 0,
        Files.size(source), 1, digest);
    GutmannShred.overwrite(source, identity, new AtomicBoolean(), null);
    need(!Files.exists(source), "source removed after shred");

    Files.write(source, original);
    identity = new GutmannShred.FileId(source.toAbsolutePath().toString(), 0, 0, Files.size(source), 1);
    Path replacement = source;
    Files.delete(replacement);
    Files.write(replacement, "this is a different file".getBytes());
    GutmannShred.FileId changed = new GutmannShred.FileId(source.toAbsolutePath().toString(), 0, 0,
        Files.size(source), 1);
    need(!identity.same(changed), "replacement identity");
    try {
      GutmannShred.overwrite(source, identity, new AtomicBoolean(), null);
      throw new AssertionError("replaced file was shredded");
    } catch (GutmannShred.Skip skip) {
      need(skip.getMessage().toLowerCase().contains("replaced"), skip.getMessage());
    }
    need(Files.exists(source), "replaced source kept");
    need(Arrays.equals(Files.readAllBytes(source), "this is a different file".getBytes()), "replacement intact");

    Files.write(source, original);
    identity = new GutmannShred.FileId(source.toAbsolutePath().toString(), 0, 0, Files.size(source), 1, digest);
    byte[] mutated = original.clone();
    mutated[0] ^= (byte) 0xFF;
    Files.write(source, mutated);
    try {
      GutmannShred.overwrite(source, identity, new AtomicBoolean(), null);
      throw new AssertionError("mutated same-size file was shredded");
    } catch (GutmannShred.Skip skip) {
      need(skip.getMessage().toLowerCase().contains("replaced"), skip.getMessage());
    }
    need(Files.exists(source), "mutated source kept");
    need(java.util.Arrays.equals(Files.readAllBytes(source), mutated), "mutated bytes intact");

    Files.write(source, original);
    identity = new GutmannShred.FileId(source.toAbsolutePath().toString(), 0, 0, Files.size(source), 1, digest);
    AtomicBoolean cancel = new AtomicBoolean();
    AtomicInteger seen = new AtomicInteger();
    try {
      GutmannShred.overwrite(source, identity, cancel, (done, total) -> {
        seen.set(done);
        if (total == GutmannShred.PASSES && done >= 1) cancel.set(true);
      });
      throw new AssertionError("interrupt did not stop overwrite");
    } catch (GutmannShred.Interrupted interrupted) {
      need(interrupted.getMessage().contains("partially overwritten"), interrupted.getMessage());
    }
    need(Files.exists(source), "interrupted source kept");
    need(seen.get() >= 1, "at least one pass");
    System.out.println("GutmannShredHost passed.");
  }
}
